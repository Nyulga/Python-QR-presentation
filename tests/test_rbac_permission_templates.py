"""RBAC (Lot R4) : affichage par permission — menus, helper ``user_can``, payload mobile.

Vérifie, sur un client HTTP réel (SQLite en mémoire, sans lifespan) :
- le helper de template ``user_can`` reflète les permissions réelles du rôle
  (superadmin court-circuité, rôle personnalisé = exactement ses permissions) ;
- rendu IDENTIQUE des 3 rôles système sur 3 pages représentatives (``/admin``
  tableau de bord, liste produits, nav ``base.html``) : ce qui était visible
  avant (comparaisons ``is_admin``/``user.role``) reste visible, ce qui était
  caché reste caché ;
- séparation FINE désormais possible pour un rôle personnalisé (ex. seulement
  ``qc.administrer`` → voit le panneau QC mais pas les autres blocs admin,
  impossible avant ce lot où ``is_admin`` était tout-ou-rien) ;
- édition inline des libellés conditionnée à ``libelles.editer`` (pas au nom de
  rôle) ; badge bugs conditionné à ``journal.consulter`` ;
- payload de session mobile (login + /me) : ``is_superadmin`` conservé,
  ``permissions``/``api_capabilities`` additifs.
"""

from __future__ import annotations

import importlib
import re

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings


@pytest.fixture()
def templates_client(monkeypatch):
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


def _seed_user(factory, username: str, password: str, role: str) -> None:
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


def _login_web(client, username: str, password: str) -> bool:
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


def _seed_product(factory, serial: str, produit: str = "Tete T4") -> None:
    from app.domain.models import Product

    db = factory()
    try:
        db.add(Product(serial=serial, produit=produit, statut="Contrôle qualité en cours"))
        db.commit()
    finally:
        db.close()


# --- Non-régression rôles système : dashboard /admin ------------------------


def test_operateur_dashboard_hides_all_admin_blocks(templates_client):
    client, factory = templates_client
    _seed_user(factory, "ope_dash", "Sup3r-Secret-Pwd!", "operateur")
    assert _login_web(client, "ope_dash", "Sup3r-Secret-Pwd!")
    html = client.get("/admin").text
    assert "Nettoyage historique QC de test" not in html
    assert "Modifier le focus du jour" not in html


def test_admin_and_superadmin_dashboard_show_qc_cleanup_panel(templates_client):
    client, factory = templates_client
    _seed_user(factory, "adm_dash", "Sup3r-Secret-Pwd!", "admin")
    assert _login_web(client, "adm_dash", "Sup3r-Secret-Pwd!")
    assert "Nettoyage historique QC de test" in client.get("/admin").text
    _logout(client)

    _seed_user(factory, "sup_dash", "Sup3r-Secret-Pwd!", "superadmin")
    assert _login_web(client, "sup_dash", "Sup3r-Secret-Pwd!")
    assert "Nettoyage historique QC de test" in client.get("/admin").text


def test_admin_and_superadmin_dashboard_show_focus_settings(templates_client):
    client, factory = templates_client
    _seed_user(factory, "adm_focus", "Sup3r-Secret-Pwd!", "admin")
    assert _login_web(client, "adm_focus", "Sup3r-Secret-Pwd!")
    assert "Modifier le focus du jour" in client.get("/admin").text


def test_operateur_search_shows_fill_sheet_not_modify(templates_client):
    """Non-régression : sans produits.modifier, le bouton dit « Renseigner »."""
    client, factory = templates_client
    _seed_product(factory, "AA0099")
    _seed_user(factory, "ope_search", "Sup3r-Secret-Pwd!", "operateur")
    assert _login_web(client, "ope_search", "Sup3r-Secret-Pwd!")

    html = client.get("/admin", params={"sn": "AA0099"}).text
    assert "Renseigner fiche" in html
    assert "Modifier fiche" not in html


def test_admin_search_shows_modify_not_fill(templates_client):
    """Non-régression : avec produits.modifier, le bouton dit « Modifier »."""
    client, factory = templates_client
    _seed_product(factory, "AA0098")
    _seed_user(factory, "adm_search", "Sup3r-Secret-Pwd!", "admin")
    assert _login_web(client, "adm_search", "Sup3r-Secret-Pwd!")

    html = client.get("/admin", params={"sn": "AA0098"}).text
    assert "Modifier fiche" in html
    assert "Renseigner fiche" not in html


# --- Nav ADMINISTRATION / REGLES / DONNEES : non-régression 3 rôles système -


def test_nav_administration_group_only_for_superadmin(templates_client):
    client, factory = templates_client
    _seed_user(factory, "adm_nav", "Sup3r-Secret-Pwd!", "admin")
    assert _login_web(client, "adm_nav", "Sup3r-Secret-Pwd!")
    html = client.get("/admin").text
    # admin (aucune permission Administration seedée) : groupe entier absent.
    assert 'href="/users"' not in html
    assert 'href="/admin/roles"' not in html
    assert 'href="/admin/bugs"' not in html
    assert 'href="/admin/portal"' not in html
    _logout(client)

    _seed_user(factory, "sup_nav", "Sup3r-Secret-Pwd!", "superadmin")
    assert _login_web(client, "sup_nav", "Sup3r-Secret-Pwd!")
    html = client.get("/admin").text
    assert 'href="/users"' in html
    assert 'href="/admin/roles"' in html
    assert 'href="/admin/bugs"' in html
    assert 'href="/admin/portal"' in html


def test_nav_regles_donnees_groups_non_regression(templates_client):
    client, factory = templates_client
    _seed_user(factory, "ope_regles", "Sup3r-Secret-Pwd!", "operateur")
    assert _login_web(client, "ope_regles", "Sup3r-Secret-Pwd!")
    html = client.get("/admin").text
    assert 'href="/products/create"' not in html
    assert 'href="/serials/manage" class="nav-item' not in html
    _logout(client)

    _seed_user(factory, "adm_regles", "Sup3r-Secret-Pwd!", "admin")
    assert _login_web(client, "adm_regles", "Sup3r-Secret-Pwd!")
    html = client.get("/admin").text
    assert 'href="/products/create"' in html
    assert 'href="/serials/manage" class="nav-item' in html
    # admin n'a pas reglages.systeme / legacy.administrer : sous-liens absents.
    assert 'href="/settings/mirror-sync"' not in html
    assert 'href="/legacy/imports"' not in html
    _logout(client)

    _seed_user(factory, "sup_regles", "Sup3r-Secret-Pwd!", "superadmin")
    assert _login_web(client, "sup_regles", "Sup3r-Secret-Pwd!")
    html = client.get("/admin").text
    assert 'href="/settings/mirror-sync"' in html
    assert 'href="/legacy/imports"' in html


# --- Séparation fine désormais possible (rôle personnalisé) -----------------


def test_custom_role_with_only_qc_administrer_sees_only_qc_panel(templates_client):
    """Avant ce lot, ``is_admin`` était tout-ou-rien : impossible d'obtenir SEULEMENT
    le panneau QC sans aussi voir Focus du jour / Créer un sous-ensemble."""
    client, factory = templates_client
    _seed_role(factory, "qc_only", ("scan.utiliser", "qc.administrer"))
    _seed_user(factory, "qc_user", "Sup3r-Secret-Pwd!", "qc_only")
    assert _login_web(client, "qc_user", "Sup3r-Secret-Pwd!")

    html = client.get("/admin").text
    assert "Nettoyage historique QC de test" in html
    assert "Modifier le focus du jour" not in html


def test_custom_role_with_journal_consulter_sees_bugs_nav_link(templates_client):
    client, factory = templates_client
    _seed_role(factory, "journal_only", ("scan.utiliser", "journal.consulter"))
    _seed_user(factory, "journal_user", "Sup3r-Secret-Pwd!", "journal_only")
    assert _login_web(client, "journal_user", "Sup3r-Secret-Pwd!")

    html = client.get("/admin").text
    assert 'href="/admin/bugs"' in html
    # Pas roles.gerer -> pas de lien Rôles.
    assert 'href="/admin/roles"' not in html


# --- Édition inline des libellés : libelles.editer, pas le nom de rôle ------


def test_inline_edit_enabled_for_admin_disabled_for_operateur(templates_client):
    client, factory = templates_client
    _seed_user(factory, "adm_edit", "Sup3r-Secret-Pwd!", "admin")
    assert _login_web(client, "adm_edit", "Sup3r-Secret-Pwd!")
    assert 'data-can-edit-text="1"' in client.get("/admin").text
    _logout(client)

    _seed_user(factory, "ope_edit", "Sup3r-Secret-Pwd!", "operateur")
    assert _login_web(client, "ope_edit", "Sup3r-Secret-Pwd!")
    assert 'data-can-edit-text="0"' in client.get("/admin").text


def test_custom_role_with_libelles_editer_gets_inline_edit(templates_client):
    client, factory = templates_client
    _seed_role(factory, "editeur", ("scan.utiliser", "libelles.editer"))
    _seed_user(factory, "editeur_user", "Sup3r-Secret-Pwd!", "editeur")
    assert _login_web(client, "editeur_user", "Sup3r-Secret-Pwd!")
    assert 'data-can-edit-text="1"' in client.get("/admin").text


# --- Payload mobile additif (Lot R4) ----------------------------------------


def test_mobile_login_payload_has_additive_rbac_fields(templates_client):
    client, factory = templates_client
    _seed_user(factory, "mob_r4", "Sup3r-Secret-Pwd!", "operateur")

    resp = client.post(
        "/api/mobile/login", json={"username": "mob_r4", "password": "Sup3r-Secret-Pwd!"}
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["is_superadmin"] is False
    # `api_capabilities` est ADDITIF (R4) : la capacité historique reste annoncée ;
    # le Lot C4 en ajoute (pagination, batchs, idempotence, retour SAV — décisions
    # figées avec Codex). On vérifie donc la présence, pas une égalité figée.
    assert "rbac.permissions" in payload["api_capabilities"]
    assert {
        "products.cursor_pagination",
        "batch.status_transition",
        "idempotency.v1",
        "scan.ship",
    } <= set(payload["api_capabilities"])
    # Jeu de permissions par DÉFAUT de l'opérateur. Il s'enrichit à chaque
    # migration qui sème un nouveau domaine — ici le SAV / RMA (0024, lot S1) :
    # le payload mobile gagne 4 clés, de façon purement ADDITIVE (l'APK ignore
    # les permissions qu'elle ne connaît pas, et aucune surface serveur ne les
    # garde encore).
    assert set(payload["permissions"]) == {
        "scan.utiliser",
        "produits.consulter",
        "qc.effectuer",
        "logistique.expedier",
        "mobile.acces",
        "legacy.consulter",
        "rma.view",
        "rma.receive",
        "rma.diagnose",
        "rma.add_comments",
    }


def test_mobile_login_payload_superadmin_flag_and_all_permissions(templates_client):
    client, factory = templates_client
    _seed_user(factory, "mob_super_r4", "Sup3r-Secret-Pwd!", "superadmin")

    resp = client.post(
        "/api/mobile/login", json={"username": "mob_super_r4", "password": "Sup3r-Secret-Pwd!"}
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["is_superadmin"] is True

    from app.domain.permissions import ALL_PERMISSIONS

    assert set(payload["permissions"]) == ALL_PERMISSIONS


def test_mobile_me_payload_also_has_additive_fields(templates_client):
    client, factory = templates_client
    _seed_user(factory, "mob_me_r4", "Sup3r-Secret-Pwd!", "admin")
    login = client.post(
        "/api/mobile/login", json={"username": "mob_me_r4", "password": "Sup3r-Secret-Pwd!"}
    )
    assert login.status_code == 200

    me = client.get("/api/mobile/me")
    assert me.status_code == 200
    payload = me.json()
    assert payload["is_superadmin"] is False
    # Champ additif (cf. test login) : présence de la capacité historique + celles
    # ajoutées par C4, jamais une égalité figée.
    assert "rbac.permissions" in payload["api_capabilities"]
    assert "scan.return_sav" in payload["api_capabilities"]
    assert "scan.ship" in payload["api_capabilities"]  # C4bis
    assert "produits.creer" in payload["permissions"]
    assert "utilisateurs.gerer" not in payload["permissions"]


def test_mobile_login_custom_role_permissions_reflect_seed(templates_client):
    client, factory = templates_client
    _seed_role(factory, "mob_custom", ("mobile.acces", "scan.utiliser", "produits.exporter"))
    _seed_user(factory, "mob_custom_user", "Sup3r-Secret-Pwd!", "mob_custom")

    resp = client.post(
        "/api/mobile/login",
        json={"username": "mob_custom_user", "password": "Sup3r-Secret-Pwd!"},
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert set(payload["permissions"]) == {"mobile.acces", "scan.utiliser", "produits.exporter"}
    assert payload["is_superadmin"] is False
