"""Corbeille à permissions granulaires (1.42.0) : matrice action × permission.

Avant ce lot, les SEPT actions de ``POST /serials/action`` — y compris la
suppression DÉFINITIVE — étaient gardées par ``series.generer`` : le droit de
*générer* des numéros commandait le droit de les *détruire*. La permission
``produits.corbeille`` existait mais ne gardait rien.

Trois niveaux désormais :
  - ``produits.corbeille``       : ciblé (numéro, plage) + restauration ;
  - ``produits.corbeille_masse`` : préfixe / catégorie — les deux seules actions
    capables de vider un catalogue entier sur une faute de frappe ;
  - ``produits.purger``          : vidage définitif, seule action IRRÉVERSIBLE.

⚠️ Piège méthodologique (il a coûté deux passes de tests sur le lot 1.39.0) :
**ne jamais conclure d'un code de retour seul**. Une garde qui refuse renvoie ici
la MÊME redirection 303 qu'un succès (``require_web_user`` lève un 403, mais un
refus applicatif redirige). Chaque cas vérifie donc l'ÉTAT DE LA BASE dans les
deux sens : l'action autorisée produit son effet, l'action refusée n'en produit
AUCUN.
"""

from __future__ import annotations

import importlib
import re

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.domain.permissions import SYSTEM_ROLE_DEFAULT_PERMISSIONS
from app.web.routes.serial import SERIAL_ACTION_PERMISSIONS

CORBEILLE = "produits.corbeille"
MASSE = "produits.corbeille_masse"
PURGER = "produits.purger"

# Les 7 actions et la permission attendue — table de référence du brief §3.3,
# doublée ici EN DUR pour que le test échoue si quelqu'un modifie la carte de la
# route sans décision (un test qui importe la carte et la compare à elle-même ne
# prouve rien).
EXPECTED_ACTION_PERMISSIONS: dict[str, str] = {
    "delete_serial": CORBEILLE,
    "delete_plage": CORBEILLE,
    "restore_serial": CORBEILLE,
    "restore_all": CORBEILLE,
    "delete_prefixe": MASSE,
    "delete_categorie": MASSE,
    "empty_trash": PURGER,
}


@pytest.fixture()
def trash_client(monkeypatch):
    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    monkeypatch.setenv("APSYS_REQUIRE_AUTHENTICATION", "false")

    from starlette.testclient import TestClient

    from app.core.database import get_db
    from app.domain.models import Base

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr("app.core.database.SessionLocal", factory)

    main = importlib.import_module("app.main")

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(main.app, client=("127.0.0.1", 50000)) as test_client:
            yield test_client, factory
    finally:
        main.app.dependency_overrides.pop(get_db, None)


# --- Helpers -----------------------------------------------------------------


def _seed_role(factory, name: str, permissions: tuple[str, ...]) -> None:
    from app.domain.models import Role, RolePermission

    db = factory()
    try:
        role = Role(name=name, is_system=False)
        db.add(role)
        db.flush()
        for permission in permissions:
            db.add(RolePermission(role_id=role.id, permission=permission))
        db.commit()
    finally:
        db.close()


def _seed_user(factory, username: str, role: str, password: str = "Sup3r-Secret-Pwd!") -> None:
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role=role))
        db.commit()
    finally:
        db.close()


def _extract_csrf(html: str) -> str:
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    return match.group(1) if match else ""


def _login(client, username: str, password: str = "Sup3r-Secret-Pwd!") -> bool:
    csrf = _extract_csrf(client.get("/").text)
    if not csrf:
        return False
    resp = client.post(
        "/login",
        data={"username": username, "password": password, "csrf_token": csrf},
        follow_redirects=False,
    )
    return resp.status_code == 303


def _logout(client) -> None:
    client.post("/logout", data={"csrf_token": _extract_csrf(client.get("/admin").text)})


def _seed_product(factory, serial: str, produit: str = "Tete T4", trashed: bool = False) -> None:
    from datetime import datetime, timezone

    from app.domain.models import Product

    db = factory()
    try:
        db.add(
            Product(
                serial=serial,
                produit=produit,
                statut="Contrôle qualité en cours",
                deleted_at=datetime.now(timezone.utc) if trashed else None,
            )
        )
        db.commit()
    finally:
        db.close()


def _is_trashed(factory, serial: str) -> bool:
    """État RÉEL en base — la seule preuve acceptable ici (cf. docstring)."""
    from app.domain.models import Product

    db = factory()
    try:
        product = db.query(Product).filter(Product.serial == serial).one_or_none()
        assert product is not None, f"{serial} a disparu de la base (suppression dure ?)."
        return product.deleted_at is not None
    finally:
        db.close()


def _exists(factory, serial: str) -> bool:
    from app.domain.models import Product

    db = factory()
    try:
        return db.query(Product).filter(Product.serial == serial).one_or_none() is not None
    finally:
        db.close()


def _post_action(client, payload: dict[str, str]):
    csrf = _extract_csrf(client.get("/admin").text)
    return client.post(
        "/serials/action", data={"csrf_token": csrf, **payload}, follow_redirects=False
    )


# --- La carte de la route est bien celle décidée -----------------------------


def test_route_permission_map_matches_the_decision():
    assert SERIAL_ACTION_PERMISSIONS == EXPECTED_ACTION_PERMISSIONS


def test_all_seven_actions_are_covered():
    """Une action non listée retomberait sur la garde par défaut : on veut que les
    sept soient explicitement décidées."""
    assert len(SERIAL_ACTION_PERMISSIONS) == 7


# --- Défauts au seed : personne n'a les deux nouvelles permissions -----------


def test_new_permissions_granted_to_no_role_at_seed():
    """Décision PO : ni ``admin`` ni ``operateur`` ne les reçoivent. Le superadmin
    les détient par code. C'est un CHANGEMENT DE COMPORTEMENT assumé : admin perd
    la suppression de masse et le vidage définitif."""
    for role in ("admin", "operateur"):
        held = SYSTEM_ROLE_DEFAULT_PERMISSIONS[role]
        assert MASSE not in held, f"{role} ne doit PAS recevoir {MASSE} au seed."
        assert PURGER not in held, f"{role} ne doit PAS recevoir {PURGER} au seed."


def test_admin_keeps_targeted_trash_and_gains_nothing_else():
    """``admin`` conserve ``produits.corbeille`` (ciblé + restauration) et ne gagne
    aucun droit par ce lot."""
    admin = SYSTEM_ROLE_DEFAULT_PERMISSIONS["admin"]
    assert CORBEILLE in admin
    assert {MASSE, PURGER}.isdisjoint(admin)


# --- Matrice : 7 actions × (permission détenue / absente) -------------------
# Chaque cas nomme l'effet attendu EN BASE, dans les deux sens.


@pytest.mark.parametrize(
    "action,permission,payload",
    [
        ("delete_serial", CORBEILLE, {"action": "delete_serial", "serial": "CB0001"}),
        (
            "delete_plage",
            CORBEILLE,
            {
                "action": "delete_plage",
                "plage_prefixe": "CP",
                "plage_debut": "1",
                "plage_fin": "2",
            },
        ),
        (
            "delete_prefixe",
            MASSE,
            {"action": "delete_prefixe", "delete_prefixe": "CM"},
        ),
        (
            "delete_categorie",
            MASSE,
            {"action": "delete_categorie", "delete_categorie": "Categorie CC"},
        ),
    ],
    ids=["delete_serial", "delete_plage", "delete_prefixe", "delete_categorie"],
)
def test_trash_action_requires_its_permission(trash_client, action, permission, payload):
    """Avec la permission : le produit part EN CORBEILLE. Sans : il reste ACTIF."""
    client, factory = trash_client
    serials = {
        "delete_serial": ["CB0001"],
        "delete_plage": ["CP1", "CP2"],
        "delete_prefixe": ["CM0001"],
        "delete_categorie": ["CC0001"],
    }[action]
    produit = "Categorie CC" if action == "delete_categorie" else "Tete T4"

    # --- Sans la permission : la page reste accessible (produits.corbeille), mais
    # l'action est refusée et la base est INTACTE.
    for serial in serials:
        _seed_product(factory, f"KO{serial}", produit=produit)
    # Le rôle « sans » détient tout SAUF la permission testée : on prouve que c'est
    # bien CELLE-CI qui bloque, pas un manque d'accès général à l'écran.
    without = tuple(p for p in (CORBEILLE, MASSE, PURGER) if p != permission)
    _seed_role(factory, f"sans_{action}", ("scan.utiliser", *without))
    _seed_user(factory, f"u_sans_{action}", f"sans_{action}")
    assert _login(client, f"u_sans_{action}")
    resp = _post_action(client, _denied_payload(action, payload))
    assert resp.status_code == 403, (
        f"{action} sans {permission!r} doit être refusé (403), obtenu {resp.status_code}."
    )
    for serial in serials:
        assert not _is_trashed(factory, f"KO{serial}"), (
            f"{action} refusé a QUAND MÊME mis KO{serial} à la corbeille."
        )
    _logout(client)

    # --- Avec la permission : l'action produit son effet en base.
    for serial in serials:
        _seed_product(factory, serial, produit=produit)
    _seed_role(factory, f"avec_{action}", tuple({"scan.utiliser", CORBEILLE, permission}))
    _seed_user(factory, f"u_avec_{action}", f"avec_{action}")
    assert _login(client, f"u_avec_{action}")
    resp = _post_action(client, payload)
    assert resp.status_code == 303
    for serial in serials:
        assert _is_trashed(factory, serial), (
            f"{action} autorisé n'a PAS mis {serial} à la corbeille."
        )


def _denied_payload(action: str, payload: dict[str, str]) -> dict[str, str]:
    """Même action, mais visant les numéros « KO » semés pour le cas refusé."""
    mapping = {
        "delete_serial": {"action": "delete_serial", "serial": "KOCB0001"},
        "delete_plage": {
            "action": "delete_plage",
            "plage_prefixe": "KOCP",
            "plage_debut": "1",
            "plage_fin": "2",
        },
        "delete_prefixe": {"action": "delete_prefixe", "delete_prefixe": "KOCM"},
        "delete_categorie": {
            "action": "delete_categorie",
            "delete_categorie": "Categorie CC",
        },
    }
    return mapping[action]


def test_restore_serial_requires_produits_corbeille(trash_client):
    client, factory = trash_client
    _seed_product(factory, "RS0001", trashed=True)
    _seed_product(factory, "RS0002", trashed=True)

    # Sans produits.corbeille : la PAGE elle-même est refusée (elle est gardée par
    # cette permission) — donc l'action l'est aussi, et la corbeille est intacte.
    _seed_role(factory, "sans_restore", ("scan.utiliser", MASSE, PURGER))
    _seed_user(factory, "u_sans_restore", "sans_restore")
    assert _login(client, "u_sans_restore")
    assert _post_action(client, {"action": "restore_serial", "serial": "RS0001"}).status_code == 403
    assert _is_trashed(factory, "RS0001"), "restore_serial refusé a quand même restauré."
    _logout(client)

    _seed_role(factory, "avec_restore", ("scan.utiliser", CORBEILLE))
    _seed_user(factory, "u_avec_restore", "avec_restore")
    assert _login(client, "u_avec_restore")
    assert _post_action(client, {"action": "restore_serial", "serial": "RS0001"}).status_code == 303
    assert not _is_trashed(factory, "RS0001"), "restore_serial autorisé n'a rien restauré."
    assert _is_trashed(factory, "RS0002"), "restore_serial a restauré au-delà de sa cible."


def test_restore_all_requires_produits_corbeille(trash_client):
    client, factory = trash_client
    _seed_product(factory, "RA0001", trashed=True)
    _seed_product(factory, "RA0002", trashed=True)

    _seed_role(factory, "sans_restore_all", ("scan.utiliser", MASSE, PURGER))
    _seed_user(factory, "u_sans_ra", "sans_restore_all")
    assert _login(client, "u_sans_ra")
    assert _post_action(client, {"action": "restore_all"}).status_code == 403
    assert _is_trashed(factory, "RA0001")
    assert _is_trashed(factory, "RA0002")
    _logout(client)

    _seed_role(factory, "avec_restore_all", ("scan.utiliser", CORBEILLE))
    _seed_user(factory, "u_avec_ra", "avec_restore_all")
    assert _login(client, "u_avec_ra")
    assert _post_action(client, {"action": "restore_all"}).status_code == 303
    assert not _is_trashed(factory, "RA0001")
    assert not _is_trashed(factory, "RA0002")


# --- empty_trash : la seule action irréversible ------------------------------


def test_empty_trash_without_purger_leaves_the_trash_intact(trash_client):
    """L'action est IRRÉVERSIBLE : un refus qui laisserait passer la suppression
    serait sans recours. On vérifie que les lignes existent TOUJOURS en base."""
    client, factory = trash_client
    _seed_product(factory, "ET0001", trashed=True)
    _seed_product(factory, "ET0002", trashed=True)

    # Rôle doté de TOUT le reste de l'écran (corbeille + masse) mais SANS purger :
    # c'est bien ``produits.purger`` qui protège, pas un manque d'accès général.
    _seed_role(factory, "sans_purger", ("scan.utiliser", CORBEILLE, MASSE))
    _seed_user(factory, "u_sans_purger", "sans_purger")
    assert _login(client, "u_sans_purger")

    assert _post_action(client, {"action": "empty_trash"}).status_code == 403
    assert _exists(factory, "ET0001"), "empty_trash refusé a SUPPRIMÉ définitivement ET0001."
    assert _exists(factory, "ET0002"), "empty_trash refusé a SUPPRIMÉ définitivement ET0002."
    assert _is_trashed(factory, "ET0001")


def test_empty_trash_with_purger_empties_the_trash(trash_client):
    client, factory = trash_client
    _seed_product(factory, "EP0001", trashed=True)
    _seed_product(factory, "EP0002", trashed=False)  # actif : ne doit PAS partir

    _seed_role(factory, "avec_purger", ("scan.utiliser", CORBEILLE, PURGER))
    _seed_user(factory, "u_avec_purger", "avec_purger")
    assert _login(client, "u_avec_purger")

    assert _post_action(client, {"action": "empty_trash"}).status_code == 303
    assert not _exists(factory, "EP0001"), "empty_trash autorisé n'a rien supprimé."
    assert _exists(factory, "EP0002"), "empty_trash a touché un produit ACTIF."


def test_admin_can_no_longer_purge_nor_mass_delete(trash_client):
    """Changement de comportement assumé (§3.3) : ``admin`` perd la suppression de
    masse et le vidage définitif — vérifié de bout en bout, base à l'appui."""
    client, factory = trash_client
    _seed_product(factory, "AD0001", trashed=True)
    _seed_product(factory, "AD0002")
    _seed_user(factory, "adm_trash", "admin")
    assert _login(client, "adm_trash")

    assert _post_action(client, {"action": "empty_trash"}).status_code == 403
    assert _exists(factory, "AD0001"), "admin a purgé la corbeille."

    assert _post_action(
        client, {"action": "delete_prefixe", "delete_prefixe": "AD"}
    ).status_code == 403
    assert not _is_trashed(factory, "AD0002"), "admin a supprimé en masse par préfixe."

    # ...mais conserve le ciblé et la restauration.
    assert _post_action(
        client, {"action": "delete_serial", "serial": "AD0002"}
    ).status_code == 303
    assert _is_trashed(factory, "AD0002"), "admin a perdu la suppression CIBLÉE (régression)."


def test_operateur_has_no_access_to_the_trash_screen_at_all(trash_client):
    """Non-régression : l'opérateur n'avait pas ``series.generer``, il n'a pas
    ``produits.corbeille`` — l'écran lui reste fermé."""
    client, factory = trash_client
    _seed_user(factory, "ope_trash", "operateur")
    assert _login(client, "ope_trash")
    assert client.get("/serials/manage", follow_redirects=False).status_code == 403
    assert _post_action(client, {"action": "restore_all"}).status_code == 403


def test_unknown_action_still_requires_the_screen_permission(trash_client):
    """Une action inconnue ne doit pas être un trou : elle exige au minimum
    ``produits.corbeille`` avant de répondre « Action inconnue »."""
    client, factory = trash_client
    _seed_user(factory, "ope_unknown", "operateur")
    assert _login(client, "ope_unknown")
    assert _post_action(client, {"action": "n_importe_quoi"}).status_code == 403
    _logout(client)

    _seed_user(factory, "adm_unknown", "admin")
    assert _login(client, "adm_unknown")
    assert _post_action(client, {"action": "n_importe_quoi"}).status_code == 303


# --- L'écran dit la vérité : blocs présents/absents selon les permissions ----


def test_screen_shows_only_the_blocks_the_role_may_use(trash_client):
    """Un rôle qui n'a QUE ``produits.corbeille`` voit le ciblé et la restauration,
    mais ni les suppressions de masse ni le vidage définitif."""
    client, factory = trash_client
    _seed_product(factory, "SC0001", trashed=True)
    _seed_role(factory, "corbeille_seule", ("scan.utiliser", CORBEILLE))
    _seed_user(factory, "u_corb", "corbeille_seule")
    assert _login(client, "u_corb")

    html = client.get("/serials/manage").text
    assert 'value="delete_serial"' in html
    assert 'value="delete_plage"' in html
    assert 'value="restore_all"' in html
    assert 'value="restore_serial"' in html
    assert 'value="delete_prefixe"' not in html, "Bloc de masse affiché sans la permission."
    assert 'value="delete_categorie"' not in html, "Bloc de masse affiché sans la permission."
    assert 'value="empty_trash"' not in html, "Vidage définitif affiché sans produits.purger."


def test_screen_shows_mass_and_purge_blocks_when_granted(trash_client):
    client, factory = trash_client
    _seed_product(factory, "SP0001", trashed=True)
    _seed_role(factory, "corbeille_totale", ("scan.utiliser", CORBEILLE, MASSE, PURGER))
    _seed_user(factory, "u_total", "corbeille_totale")
    assert _login(client, "u_total")

    html = client.get("/serials/manage").text
    for action in EXPECTED_ACTION_PERMISSIONS:
        assert f'value="{action}"' in html, f"Bloc {action} absent malgré la permission."
    # Le libellé doit dire que c'est irréversible (contrairement à la mise en corbeille).
    assert "irréversible" in html.lower()


def test_screen_hides_export_buttons_without_series_generer(trash_client):
    """Les exports pointent sur ``/serials/export``, gardée par ``series.generer``
    (inchangé) : sans elle, pas de bouton qui échouerait en 403."""
    client, factory = trash_client
    _seed_role(factory, "corb_sans_export", ("scan.utiliser", CORBEILLE))
    _seed_user(factory, "u_no_export", "corb_sans_export")
    assert _login(client, "u_no_export")
    html = client.get("/serials/manage").text
    assert 'href="/serials/export"' not in html
    _logout(client)

    _seed_role(factory, "corb_avec_export", ("scan.utiliser", CORBEILLE, "series.generer"))
    _seed_user(factory, "u_export", "corb_avec_export")
    assert _login(client, "u_export")
    assert 'href="/serials/export"' in client.get("/serials/manage").text


def test_nav_trash_link_follows_produits_corbeille(trash_client):
    """Le lien « Corbeille » de la barre latérale suit la permission de la page —
    sinon on retombe sur le défaut du PO : un accès sans lien pour y aller."""
    client, factory = trash_client
    _seed_role(factory, "nav_corbeille", ("scan.utiliser", CORBEILLE))
    _seed_user(factory, "u_nav_corb", "nav_corbeille")
    assert _login(client, "u_nav_corb")
    assert 'href="/serials/manage"' in client.get("/admin").text
    _logout(client)

    # ``series.generer`` seule ne donne plus le lien (ni la page).
    _seed_role(factory, "nav_generer", ("scan.utiliser", "series.generer"))
    _seed_user(factory, "u_nav_gen", "nav_generer")
    assert _login(client, "u_nav_gen")
    html = client.get("/admin").text
    assert 'href="/serials/manage"' not in html
    assert client.get("/serials/manage", follow_redirects=False).status_code == 403
