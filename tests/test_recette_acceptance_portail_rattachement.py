"""Recette d'acceptation — mission « rattachement portail ↔ fiches client »,
Lot 5 (fiche mère `docs/ai/missions/MISSION_PORTAIL_RATTACHEMENT_CLIENTS.md`
§7). AUCUNE nouvelle fonctionnalité : ce module PROUVE le parcours complet des
critères d'acceptation PAR ROUTES HTTP RÉELLES, pas seulement par les tests
unitaires/HTTP-avec-fakes déjà verts des Lots 1-4.

Trois bases MariaDB réelles (testcontainers), comme en production :
- Base PRINCIPALE : conteneur partagé ``conftest_mariadb.mariadb_engine``,
  purgé avant le test (``AppSettingRepository.set`` utilise ``INSERT ... ON
  DUPLICATE KEY UPDATE``, incompatible SQLite — contrairement à
  ``test_portal_admin``, ce module DOIT driver la persistance réelle des
  réglages via ``POST /settings/mirror-sync``).
- Base PORTAIL : conteneur dédié, migré à head (``alembic/portal`` — 0002
  comprise).
- Base MIROIR : conteneur dédié, migré à head (``alembic/mirror`` — 0004
  comprise, BL Lot 3).

Deux ``TestClient`` réels : ``app.main`` (intranet, admin — création
entreprise, rattachement fiche client, compte, synchro) et
``app.public_main`` (portail client — connexion, listes, détail BL, fiche).
AUCUN service ni lecteur miroir injecté côté portail client : on repart des
constructeurs RÉELS (``composition.set_portal_web_services_for_tests(None)``)
pour que ``/client/products``/``/client/delivery-notes`` lisent vraiment la
base miroir synchronisée par la vraie ``MirrorSyncService`` déclenchée via
``POST /settings/mirror-sync``.

Réutilise les harnais existants (``test_portal_admin`` pour les helpers HTTP
intranet + le conteneur portail). Auto-skip sans Docker.
"""

from __future__ import annotations

import importlib
import os
import pathlib
import re
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.orm import sessionmaker
from starlette.testclient import TestClient

from app.core.config import get_settings
from app.domain import public_mirror
from app.domain.portal_db import portal_engine
from app.portal_web import composition

MySqlContainer = pytest.importorskip(
    "testcontainers.mysql", reason="testcontainers[mysql] absent — pip install .[dev]"
).MySqlContainer
from conftest_mariadb import start_mariadb_container  # noqa: E402

from test_portal_admin import (  # noqa: E402 — réutilise le harnais existant
    _create_organization,
    _csrf_from_page,
    _extract_csrf,
    _extract_org_id,
    _login,
    _seed_client,
)

pytest_plugins = ["conftest_mariadb"]

_ROOT = pathlib.Path(__file__).resolve().parent.parent

# Base PRINCIPALE : la persistance des réglages (``AppSettingRepository.set``)
# utilise ``INSERT ... ON DUPLICATE KEY UPDATE`` (dialecte MySQL) — SQLite ne
# sait pas le compiler. Contrairement à ``test_portal_admin`` (qui n'exerce
# jamais ``POST /settings/mirror-sync``), ce module DOIT driver une synchro
# miroir réelle : la base principale est donc, elle aussi, une MariaDB réelle
# (fixture partagée ``mariadb_engine``/``conftest_mariadb`` — même conteneur
# que le reste de la suite d'intégration, purgé avant le test).
_MAIN_TABLES_CLEANUP_ORDER = (
    "bundle_items",
    "bundles",
    "controles_qualite",
    "delivery_notes",
    "product_custom_fields",
    "Serial_Number",
    "sous_ensemble_produit",
    "product_families",
    "product_references",
    "clients",
    "app_settings",
    "document_counters",
)

_PORTAL_ENV_KEYS = (
    "APSYS_PORTAL_DB_HOST",
    "APSYS_PORTAL_DB_PORT",
    "APSYS_PORTAL_DB_NAME",
    "APSYS_PORTAL_DB_USER",
    "APSYS_PORTAL_DB_PASS",
)
_MIRROR_ENV_KEYS = (
    "APSYS_MIRROR_DB_HOST",
    "APSYS_MIRROR_DB_PORT",
    "APSYS_MIRROR_DB_NAME",
    "APSYS_MIRROR_DB_USER",
    "APSYS_MIRROR_DB_PASS",
)


# ---------------------------------------------------------------------------
# Conteneurs réels : portail (module) + miroir (module)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def portal_url():
    """Base PORTAIL MariaDB migrée à head (chaîne ``alembic/portal``, 0002 incluse)."""
    try:
        container = start_mariadb_container()
    except Exception as exc:  # noqa: BLE001 — Docker indisponible (auto-skip)
        pytest.skip(f"Docker/MariaDB indisponible : {exc}")

    url = make_url(container.get_connection_url())
    saved = {key: os.environ.get(key) for key in _PORTAL_ENV_KEYS}
    os.environ.update(
        {
            "APSYS_PORTAL_DB_HOST": url.host or "127.0.0.1",
            "APSYS_PORTAL_DB_PORT": str(url.port or 3306),
            "APSYS_PORTAL_DB_NAME": url.database or "test",
            "APSYS_PORTAL_DB_USER": url.username or "test",
            "APSYS_PORTAL_DB_PASS": url.password or "test",
        }
    )
    get_settings.cache_clear()

    from alembic import command
    from alembic.config import Config

    cfg = Config(str(_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_ROOT / "alembic" / "portal"))
    command.upgrade(cfg, "head")

    try:
        yield get_settings().portal_database_url
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        get_settings.cache_clear()
        container.stop()


@pytest.fixture(scope="module")
def mirror_url():
    """Base MIROIR MariaDB migrée à head (chaîne ``alembic/mirror``, 0004 incluse)."""
    try:
        container = start_mariadb_container()
    except Exception as exc:  # noqa: BLE001 — Docker indisponible (auto-skip)
        pytest.skip(f"Docker/MariaDB indisponible : {exc}")

    url = make_url(container.get_connection_url())
    saved = {key: os.environ.get(key) for key in _MIRROR_ENV_KEYS}
    os.environ.update(
        {
            "APSYS_MIRROR_DB_HOST": url.host or "127.0.0.1",
            "APSYS_MIRROR_DB_PORT": str(url.port or 3306),
            "APSYS_MIRROR_DB_NAME": url.database or "test",
            "APSYS_MIRROR_DB_USER": url.username or "test",
            "APSYS_MIRROR_DB_PASS": url.password or "test",
        }
    )
    get_settings.cache_clear()

    from alembic import command
    from alembic.config import Config

    cfg = Config(str(_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_ROOT / "alembic" / "mirror"))
    command.upgrade(cfg, "head")

    try:
        yield get_settings().mirror_database_url
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        get_settings.cache_clear()
        container.stop()


@pytest.fixture()
def portal_engine_for_test(portal_url, monkeypatch):
    """Purge les tables portail avant chaque test ; reconfigure le singleton."""
    portal_engine.cache_clear()
    get_settings.cache_clear()
    engine = create_engine(portal_url, pool_pre_ping=True)
    with engine.begin() as conn:
        for table in (
            "portal_audit_logs",
            "portal_sessions",
            "portal_asset_access",
            "portal_accounts",
            "portal_organization_clients",
            "portal_organizations",
        ):
            conn.execute(text(f"DELETE FROM {table}"))  # noqa: S608 — nom de table constant
    engine.dispose()
    try:
        yield
    finally:
        portal_engine.cache_clear()


@pytest.fixture()
def mirror_engine_for_test(mirror_url, monkeypatch):
    """Purge les tables miroir avant chaque test ; vide le cache lecteur public."""
    public_mirror.mirror_public_engine.cache_clear()
    get_settings.cache_clear()
    engine = create_engine(mirror_url, pool_pre_ping=True)
    with engine.begin() as conn:
        for table in (
            "mirror_public_delivery_note_lines",
            "mirror_public_delivery_notes",
            "mirror_public_family_assets",
            "mirror_public_bundles",
            "mirror_public_product_sheets",
        ):
            conn.execute(text(f"DELETE FROM {table}"))  # noqa: S608 — nom de table constant
    engine.dispose()
    try:
        yield
    finally:
        public_mirror.mirror_public_engine.cache_clear()


@pytest.fixture()
def admin_client(mariadb_engine, portal_engine_for_test, mirror_engine_for_test, monkeypatch):
    """TestClient intranet — base PRINCIPALE MariaDB réelle (purgée) + portail/miroir
    MariaDB réels branchés (permet de driver ``POST /settings/mirror-sync`` réellement)."""
    monkeypatch.setenv("APSYS_SECRET_KEY", "recette-lot5-admin-secret-key-0123456789")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    monkeypatch.setenv("APSYS_REQUIRE_AUTHENTICATION", "false")
    get_settings.cache_clear()

    from app.core.database import get_db

    with mariadb_engine.begin() as conn:
        for table in _MAIN_TABLES_CLEANUP_ORDER:
            conn.execute(text(f"DELETE FROM {table}"))  # noqa: S608 — nom de table constant
        conn.execute(text("DELETE FROM users WHERE username = 'sa_recette_lot5'"))

    factory = sessionmaker(bind=mariadb_engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr("app.core.database.SessionLocal", factory)

    main = importlib.import_module("app.main")

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    client = TestClient(main.app, client=("127.0.0.1", 50000))
    try:
        yield client, factory
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        get_settings.cache_clear()


@pytest.fixture()
def public_client_factory(portal_engine_for_test, mirror_engine_for_test, monkeypatch):
    """Fabrique de ``TestClient`` sur la VRAIE app publique, services RÉELS (pas
    de fakes) : ``composition.set_portal_web_services_for_tests(None)`` force
    la reconstruction depuis ``portal_engine()``/lecteurs miroir réels — donc
    les routes ``/client/*`` lisent effectivement ce que la synchro intranet a
    publié."""
    monkeypatch.setenv("APSYS_SECRET_KEY", "recette-lot5-public-secret-key-0123456789")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    get_settings.cache_clear()
    portal_engine.cache_clear()
    public_mirror.mirror_public_engine.cache_clear()
    composition.set_portal_web_services_for_tests(None)

    def _make() -> TestClient:
        from app.public_main import app

        return TestClient(app, base_url="http://localhost", follow_redirects=False)

    try:
        yield _make
    finally:
        composition.set_portal_web_services_for_tests(None)
        portal_engine.cache_clear()
        public_mirror.mirror_public_engine.cache_clear()
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Seeds base principale (SQLite) — données GÉNÉRÉES, aucune donnée réelle.
# ---------------------------------------------------------------------------


def _seed_product_full(factory, *, serial: str, family: str, client: str, commentaire: str) -> None:
    from app.domain.models import Product, ProductFamily

    db = factory()
    try:
        fam = db.query(ProductFamily).filter_by(name=family).one_or_none()
        if fam is None:
            fam = ProductFamily(name=family)
            db.add(fam)
            db.flush()
        db.add(
            Product(
                serial=serial,
                produit=family,
                statut="Expedie",
                client=client,
                product_family_id=fam.id,
                commentaire=commentaire,
            )
        )
        db.commit()
    finally:
        db.close()


def _seed_delivery_note(
    factory,
    *,
    product_serial: str,
    order_number: str,
    created_by_user_id: int,
    created_by_username: str,
) -> str:
    """Crée un BL réaliste (snapshot Lot 3) pour ``product_serial`` ; renvoie son n°.

    ``created_by_user_id`` DOIT référencer une ligne ``users`` existante (FK
    réelle ``delivery_notes.created_by_user_id``) — jamais un id fixe supposé."""
    from app.domain.repositories.delivery_note import DeliveryNoteRepository

    db = factory()
    try:
        user = SimpleNamespace(id=created_by_user_id, username=created_by_username)
        note = DeliveryNoteRepository(db).create_from_entries(
            fields=[{"id": 1, "label": "Ref logistique"}],
            entries=[
                {
                    "serial": product_serial,
                    "product_family": "Muza",
                    "sous_ensemble": "SECRET-SOUSENSEMBLE-LEAK",
                    "reference_code": "REF-42",
                    "reference_designation": "SECRET-DESIGNATION-LEAK",
                    "bundle_serial": "",
                    "values": {},
                }
            ],
            bundles=[],
            user=user,
            order_number=order_number,
        )
        db.commit()
        assert note is not None
        return note.serial
    finally:
        db.close()


def _run_real_mirror_sync(client) -> str:
    """Configure les BL publics puis lance la synchro RÉELLE — par les DEUX
    écrans du lot P5 : la liste blanche BL se règle sur Réglages Logistique,
    l'écran Sync SQL (purement technique) ne porte plus que activation +
    « Synchroniser maintenant ». La fiche produit, elle, suit la politique PAR
    RÉFÉRENCE (lots P1/P2) — plus aucune sélection globale à soumettre ; la
    colonne sensible « commentaire » reste infranchissable côté serveur (F7,
    deny-list du repository des politiques), preuve plus bas."""
    logi_csrf = _extract_csrf(client.get("/settings/logistique").text)
    resp = client.post(
        "/settings/logistique",
        data={
            "csrf_token": logi_csrf,
            # ``bundle_show_order_number`` volontairement ABSENT (= décoché),
            # comme dans l'ancien POST fourre-tout : aucun bundle dans ce
            # parcours, l'état reproduit est celui d'avant le lot P5.
            "public_delivery_note_fields[]": [
                "order_number",
                "product_count",
                "product_family",
                "reference_code",
            ],
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303
    sync_csrf = _extract_csrf(client.get("/settings/mirror-sync").text)
    resp = client.post(
        "/settings/mirror-sync",
        data={"csrf_token": sync_csrf, "enabled": "1", "run_now": "1"},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    return client.get("/settings/mirror-sync").text


# ---------------------------------------------------------------------------
# Le parcours d'acceptation (§7 fiche mission) — routes réelles bout en bout.
# ---------------------------------------------------------------------------


def test_parcours_acceptation_complet_par_routes_reelles(admin_client, public_client_factory):
    client, factory = admin_client

    # ── 1) Registre intranet : fiche client "Kaiser", produit expédié (avec une
    #    donnée SENSIBLE piégée dans le commentaire), un second produit d'un
    #    AUTRE client jamais rattaché (preuve multi-tenant), un BL du produit
    #    Kaiser (contenu portant deux colonnes volontairement NON publiées).
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        superadmin = User(
            username="sa_recette_lot5",
            password_hash=hash_password("Sup3r-Secret-Pwd!"),
            role="superadmin",
        )
        db.add(superadmin)
        db.commit()
        superadmin_id = superadmin.id
    finally:
        db.close()

    _seed_client(factory, "Kaiser")
    _seed_product_full(
        factory,
        serial="MUZA-000900",
        family="Muza",
        client="Kaiser",
        commentaire="SECRET-COMMENT-LEAK",
    )
    _seed_product_full(
        factory,
        serial="BOSCH-000700",
        family="Zenith",
        client="Bosch (non rattaché)",
        commentaire="SECRET-BOSCH-COMMENT",
    )
    # FK réelle ``delivery_notes.created_by_user_id -> users.id`` : sur le
    # conteneur MariaDB PARTAGÉ de la suite complète (``mariadb_engine``,
    # session-scoped), l'id auto-incrémenté du superadmin fraîchement créé
    # n'est PAS forcément 1 (d'autres tests l'ont déjà utilisé avant) — capturé
    # ci-dessus plutôt que codé en dur (bug attrapé par la suite complète Docker,
    # invisible en exécutant ce module seul sur un conteneur vierge).
    bl_serial = _seed_delivery_note(
        factory,
        product_serial="MUZA-000900",
        order_number="CMD-777",
        created_by_user_id=superadmin_id,
        created_by_username="sa_recette_lot5",
    )

    assert _login(client, "sa_recette_lot5", "Sup3r-Secret-Pwd!")

    # ── 2) Écran admin (Lot 2) : entreprise + rattachement fiche client par POST réel.
    _create_organization(client, "Kaiser SA")
    index_html = client.get("/admin/portal").text
    org_id = _extract_org_id(index_html, "Kaiser SA")
    detail_url = f"/admin/portal/organizations/{org_id}"

    csrf = _csrf_from_page(client, detail_url)
    resp = client.post(
        f"{detail_url}/clients",
        data={"client_name": "Kaiser", "csrf_token": csrf},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    detail_html = client.get(detail_url).text
    assert "Kaiser" in detail_html  # rattachement affiché

    # ── 3) Compte client — mot de passe temporaire affiché UNE seule fois.
    csrf = _csrf_from_page(client, detail_url)
    resp = client.post(
        f"{detail_url}/accounts",
        data={"username": "kaiser_client", "csrf_token": csrf},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    account_page = client.get(detail_url).text
    match = re.search(r'user-select:all">([^<]+)</code>', account_page)
    assert match, "mot de passe temporaire introuvable dans le rendu de la page entreprise"
    temp_password = match.group(1)
    # Le mot de passe temporaire ne réapparaît plus au rafraîchissement (affichage unique).
    assert temp_password not in client.get(detail_url).text

    # ── 4) Synchro miroir RÉELLE (liste blanche produits + BL, opt-in) — pose
    #    aussi les droits portail (auto-grant Lot 1) sur la synchro RÉUSSIE.
    sync_result_html = _run_real_mirror_sync(client)
    assert "erreur" not in sync_result_html.lower() or "Synchronisation" in sync_result_html

    # ── 5) Connexion espace client (mot de passe temporaire → changement forcé).
    public = public_client_factory()
    public.get("/client/login")
    login_resp = public.post(
        "/client/login",
        data={
            "username": "kaiser_client",
            "password": temp_password,
            "csrf_token": public.cookies.get("apsys-portal-csrf", ""),
        },
    )
    assert login_resp.status_code == 303
    assert login_resp.headers["location"] == "/client/password"

    pwd_page = public.get("/client/password")
    csrf_match = re.search(r'name="csrf_token" value="([^"]+)"', pwd_page.text)
    assert csrf_match
    new_password = "Nouveau-Recette-9!"
    change_resp = public.post(
        "/client/password",
        data={
            "current_password": temp_password,
            "new_password": new_password,
            "new_password_confirm": new_password,
            "csrf_token": csrf_match.group(1),
        },
        follow_redirects=False,
    )
    assert change_resp.status_code == 303

    # ── 6) Accueil : les deux onglets sont bien présents (Lot 4).
    home = public.get("/client")
    assert home.status_code == 200
    assert 'href="/client/products"' in home.text
    assert 'href="/client/delivery-notes"' in home.text
    # Vue imprimable câblée : la feuille de style @media print du catalogue est référencée.
    assert "portal-catalog.css" in home.text
    print_css = (_ROOT / "app" / "static" / "css" / "pages" / "portal-catalog.css").read_text(
        encoding="utf-8"
    )
    assert "@media print" in print_css

    # ── 7) Onglet Produits : produit Kaiser visible avec ses colonnes publiées ;
    #    commentaire sensible ABSENT (F7, même soumis) ; produit d'un AUTRE
    #    client (jamais rattaché) invisible (critère §7.2 multi-tenant).
    products_page = public.get("/client/products")
    assert products_page.status_code == 200
    assert "MUZA-000900" in products_page.text
    assert "Muza" in products_page.text
    assert "SECRET-COMMENT-LEAK" not in products_page.text
    assert "BOSCH-000700" not in products_page.text
    assert "SECRET-BOSCH-COMMENT" not in products_page.text

    link_match = re.search(r'/client/assets/([^"\s]+)"', products_page.text)
    assert link_match, "lien fiche produit (id opaque) introuvable"
    portal_asset_id = link_match.group(1)
    assert "MUZA-000900" not in portal_asset_id  # id opaque, pas la série

    # Tri + filtre + pagination (query params réels, mêmes règles que Lot 4).
    sorted_page = public.get("/client/products", params={"sort": "serial", "dir": "asc"})
    assert sorted_page.status_code == 200
    filtered_page = public.get("/client/products", params={"q": "Muza"})
    assert "MUZA-000900" in filtered_page.text
    empty_filter = public.get("/client/products", params={"q": "Zzz-Introuvable"})
    assert "MUZA-000900" not in empty_filter.text
    paged_page = public.get("/client/products", params={"page": "1"})
    assert paged_page.status_code == 200

    # ── 8) Clic produit → fiche publique par id opaque (le second onglet §7.1).
    fiche = public.get(f"/client/assets/{portal_asset_id}")
    assert fiche.status_code == 200
    assert "Muza" in fiche.text

    # ── 9) Onglet Bons de livraison : le BL de l'expédition Kaiser apparaît
    #    (§7.5), colonnes NON cochées (sous_ensemble/reference_designation)
    #    absentes (§7.6).
    bl_list = public.get("/client/delivery-notes")
    assert bl_list.status_code == 200
    assert bl_serial in bl_list.text
    assert "CMD-777" in bl_list.text
    assert "SECRET-SOUSENSEMBLE-LEAK" not in bl_list.text
    assert "SECRET-DESIGNATION-LEAK" not in bl_list.text
    assert f"/client/delivery-notes/{bl_serial}" in bl_list.text

    # ── 10) Détail BL : lignes accessibles, lien produit par id opaque, série
    #    produit JAMAIS rendue, colonnes non publiées toujours absentes.
    bl_detail = public.get(f"/client/delivery-notes/{bl_serial}")
    assert bl_detail.status_code == 200
    assert "REF-42" in bl_detail.text
    assert "Muza" in bl_detail.text
    assert f"/client/assets/{portal_asset_id}" in bl_detail.text
    assert "MUZA-000900" not in bl_detail.text
    assert "SECRET-SOUSENSEMBLE-LEAK" not in bl_detail.text
    assert "SECRET-DESIGNATION-LEAK" not in bl_detail.text

    # ── 11) Anti-énumération : BL inexistant → redirection générique (§7.2).
    unknown_bl = public.get("/client/delivery-notes/BL-INCONNU")
    assert unknown_bl.status_code == 303
    assert unknown_bl.headers["location"] == "/client?result=notfound"

    # ── 12) Révocation manuelle (route réelle) → la synchro suivante ne
    #    réactive PAS le droit (§7.3), revérifié par le client à chaque affichage.
    access_match = re.search(
        r'/admin/portal/assets/(\d+)/revoke"[^>]*data-confirm="[^"]*MUZA-000900',
        detail_html := client.get(detail_url).text,
    )
    assert access_match, "ligne d'accès MUZA-000900 introuvable sur la fiche entreprise"
    access_id = access_match.group(1)
    revoke_csrf = _csrf_from_page(client, detail_url)
    revoke_resp = client.post(
        f"/admin/portal/assets/{access_id}/revoke",
        data={"csrf_token": revoke_csrf, "organization_id": str(org_id)},
        follow_redirects=False,
    )
    assert revoke_resp.status_code == 303

    _run_real_mirror_sync(client)  # ré-expédition simulée par une 2e synchro

    products_after_revoke = public.get("/client/products")
    assert "MUZA-000900" not in products_after_revoke.text
    bl_after_revoke = public.get("/client/delivery-notes")
    assert bl_serial not in bl_after_revoke.text
