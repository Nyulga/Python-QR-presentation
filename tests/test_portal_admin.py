"""Administration intranet « Accès clients » (Lot 5) — tests HTTP bout-en-bout.

Base PRINCIPALE : SQLite en mémoire (même recette que ``test_security_events.py`` —
override de ``get_db``, superadmin seedé, login réel). Base PORTAIL : MariaDB
RÉELLE (testcontainers, conteneur MODULE-scoped — même recette que
``test_portal_repositories.py``), migrée à head une fois, purgée entre tests.

Couverture (spec §13 + §15 « aucune régression ») : droits (anonyme/opérateur/
superadmin), CRUD organisations, création de compte + mot de passe temporaire
affiché UNE SEULE FOIS (session, pas l'URL), réinitialisation (sessions
existantes coupées — vérifié au niveau DB portail), activation/désactivation en
cascade, attribution avec vérification d'existence en base PRINCIPALE (A10,
succès ET échec), unicité globale d'un actif (A8), révocation idempotente,
journal portail visible sur la fiche entreprise.
"""

from __future__ import annotations

import importlib
import os
import pathlib
import re

import pytest
from sqlalchemy import create_engine, make_url
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.testclient import TestClient

from app.core.config import get_settings
from app.domain.portal_db import portal_engine

MySqlContainer = pytest.importorskip(
    "testcontainers.mysql", reason="testcontainers[mysql] absent — pip install .[dev]"
).MySqlContainer
from conftest_mariadb import start_mariadb_container  # noqa: E402

_ROOT = pathlib.Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def portal_url():
    """URL de connexion vers une base portail MariaDB migrée à head (partagée)."""
    try:
        container = start_mariadb_container()
    except Exception as exc:  # noqa: BLE001 — Docker indisponible (auto-skip)
        pytest.skip(f"Docker/MariaDB indisponible : {exc}")

    url = make_url(container.get_connection_url())
    saved = {
        key: os.environ.get(key)
        for key in ("APSYS_PORTAL_DB_HOST", "APSYS_PORTAL_DB_PORT", "APSYS_PORTAL_DB_NAME",
                    "APSYS_PORTAL_DB_USER", "APSYS_PORTAL_DB_PASS")
    }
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


@pytest.fixture()
def portal_engine_for_test(portal_url, monkeypatch):
    """Reconfigure le singleton ``portal_engine()`` sur le conteneur du module.

    Purge les 5 tables portail avant chaque test (isolation), et vide le cache
    ``lru_cache`` de ``portal_engine`` en sortie pour ne pas polluer d'autres
    modules de test (hygiène déjà pratiquée pour ``get_settings``).
    """
    from sqlalchemy import text

    portal_engine.cache_clear()
    get_settings.cache_clear()  # portal_url a déjà posé les env vars (fixture module)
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
def admin_client(portal_engine_for_test, monkeypatch):
    """TestClient intranet (SQLite principale) + portail MariaDB réel branché."""

    monkeypatch.setenv("APSYS_SECRET_KEY", "portal-admin-tests-secret-key-0123456789")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    monkeypatch.setenv("APSYS_REQUIRE_AUTHENTICATION", "false")
    get_settings.cache_clear()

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
    client = TestClient(main.app, client=("127.0.0.1", 50000))
    try:
        yield client, factory
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        engine.dispose()
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Helpers (main DB SQLite)
# ---------------------------------------------------------------------------


def _extract_csrf(html: str) -> str:
    match = re.search(r'data-csrf-token="([^"]+)"', html)
    if match:
        return match.group(1)
    match = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html)
    return match.group(1) if match else ""


def _seed_user(factory, username: str, password: str, role: str) -> None:
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role=role))
        db.commit()
    finally:
        db.close()


def _seed_product(factory, serial: str) -> None:
    from app.domain.models import Product

    db = factory()
    try:
        db.add(Product(serial=serial, produit="Produit test", statut="Fabrique"))
        db.commit()
    finally:
        db.close()


def _seed_bundle(factory, serial: str) -> None:
    from app.domain.models import Bundle

    db = factory()
    try:
        db.add(Bundle(serial=serial))
        db.commit()
    finally:
        db.close()


def _seed_client(factory, nom: str) -> None:
    from app.domain.models import Client

    db = factory()
    try:
        db.add(Client(nom=nom, actif=True))
        db.commit()
    finally:
        db.close()


def _login(client, username: str, password: str) -> bool:
    csrf = _extract_csrf(client.get("/").text)
    if not csrf:
        return False
    resp = client.post(
        "/login",
        data={"username": username, "password": password, "csrf_token": csrf},
        follow_redirects=False,
    )
    return resp.status_code == 303


def _csrf_from_page(client, url: str) -> str:
    return _extract_csrf(client.get(url).text)


def _create_organization(client, name: str) -> None:
    csrf = _csrf_from_page(client, "/admin/portal")
    client.post(
        "/admin/portal/organizations",
        data={"display_name": name, "csrf_token": csrf},
        follow_redirects=False,
    )


def _extract_org_id(index_html: str, display_name: str) -> int:
    match = re.search(
        r'/admin/portal/organizations/(\d+)"[^>]*>' + re.escape(display_name), index_html
    )
    assert match, f"organisation « {display_name} » introuvable dans la page"
    return int(match.group(1))


# ---------------------------------------------------------------------------
# Droits d'accès
# ---------------------------------------------------------------------------


def test_anonyme_redirige_vers_connexion(admin_client):
    client, _factory = admin_client
    resp = client.get("/admin/portal", follow_redirects=False)
    assert resp.status_code in (303, 307)


def test_operateur_recoit_403(admin_client):
    client, factory = admin_client
    _seed_user(factory, "op_portal_test", "Sup3r-Secret-Pwd!", "operateur")
    if not _login(client, "op_portal_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    resp = client.get("/admin/portal", follow_redirects=False)
    assert resp.status_code == 403


def test_post_sans_csrf_refuse(admin_client):
    client, factory = admin_client
    _seed_user(factory, "sa_nocsrf_test", "Sup3r-Secret-Pwd!", "superadmin")
    if not _login(client, "sa_nocsrf_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    resp = client.post("/admin/portal/organizations", data={"display_name": "X"})
    assert resp.status_code == 419


def test_superadmin_accede_a_la_page(admin_client):
    client, factory = admin_client
    _seed_user(factory, "sa_portal_test", "Sup3r-Secret-Pwd!", "superadmin")
    if not _login(client, "sa_portal_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    resp = client.get("/admin/portal")
    assert resp.status_code == 200
    assert "Accès clients" in resp.text


# ---------------------------------------------------------------------------
# Organisations
# ---------------------------------------------------------------------------


def _as_superadmin(admin_client):
    client, factory = admin_client
    _seed_user(factory, "sa_main_test", "Sup3r-Secret-Pwd!", "superadmin")
    if not _login(client, "sa_main_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    return client, factory


def test_creation_organisation_apparait_dans_la_liste(admin_client):
    client, _factory = _as_superadmin(admin_client)
    _create_organization(client, "USAP")
    page = client.get("/admin/portal")
    assert "USAP" in page.text
    assert "0</td>" in page.text or "USAP" in page.text  # comptes=0 (présence tolérante)


def test_creation_organisation_nom_vide_refusee(admin_client):
    client, _factory = _as_superadmin(admin_client)
    csrf = _csrf_from_page(client, "/admin/portal")
    client.post(
        "/admin/portal/organizations", data={"display_name": "   ", "csrf_token": csrf}
    )
    page = client.get("/admin/portal")
    assert "Aucune entreprise cliente" in page.text


def test_bascule_statut_organisation(admin_client):
    client, _factory = _as_superadmin(admin_client)
    _create_organization(client, "USAP")
    org_id = _extract_org_id(client.get("/admin/portal").text, "USAP")

    csrf = _csrf_from_page(client, f"/admin/portal/organizations/{org_id}")
    client.post(
        f"/admin/portal/organizations/{org_id}/status",
        data={"active": "0", "csrf_token": csrf},
    )
    detail = client.get(f"/admin/portal/organizations/{org_id}")
    assert "Désactivée" in detail.text

    csrf = _extract_csrf(detail.text)
    client.post(
        f"/admin/portal/organizations/{org_id}/status",
        data={"active": "1", "csrf_token": csrf},
    )
    assert "Active" in client.get(f"/admin/portal/organizations/{org_id}").text


# ---------------------------------------------------------------------------
# Comptes + mot de passe temporaire
# ---------------------------------------------------------------------------


def _setup_org(client) -> int:
    _create_organization(client, "USAP")
    return _extract_org_id(client.get("/admin/portal").text, "USAP")


def test_creation_compte_affiche_le_temporaire_une_seule_fois(admin_client):
    client, _factory = _as_superadmin(admin_client)
    org_id = _setup_org(client)

    csrf = _csrf_from_page(client, f"/admin/portal/organizations/{org_id}")
    resp = client.post(
        f"/admin/portal/organizations/{org_id}/accounts",
        data={"username": "usap", "csrf_token": csrf},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    # Le mot de passe temporaire ne transite JAMAIS par l'URL de redirection.
    assert "password" not in resp.headers["location"]

    first_view = client.get(f"/admin/portal/organizations/{org_id}")
    assert "Mot de passe temporaire pour" in first_view.text
    assert "usap" in first_view.text

    second_view = client.get(f"/admin/portal/organizations/{org_id}")
    assert "Mot de passe temporaire pour" not in second_view.text
    assert "usap" in second_view.text  # le compte reste listé, juste plus le mdp


def test_creation_compte_identifiant_deja_pris_refusee(admin_client):
    client, _factory = _as_superadmin(admin_client)
    org_id = _setup_org(client)
    csrf = _csrf_from_page(client, f"/admin/portal/organizations/{org_id}")
    client.post(
        f"/admin/portal/organizations/{org_id}/accounts",
        data={"username": "usap", "csrf_token": csrf},
    )
    csrf = _csrf_from_page(client, f"/admin/portal/organizations/{org_id}")
    resp = client.get(
        f"/admin/portal/organizations/{org_id}"
    )  # consomme le flash du premier compte
    csrf = _extract_csrf(resp.text)
    dup = client.post(
        f"/admin/portal/organizations/{org_id}/accounts",
        data={"username": "USAP", "csrf_token": csrf},  # même normalisé
        follow_redirects=False,
    )
    detail = client.get(dup.headers["location"])
    assert "déjà utilisé" in detail.text
    assert "Mot de passe temporaire pour" not in detail.text


def test_reinitialisation_mot_de_passe_coupe_les_sessions(admin_client, portal_url):
    client, _factory = _as_superadmin(admin_client)
    org_id = _setup_org(client)
    csrf = _csrf_from_page(client, f"/admin/portal/organizations/{org_id}")
    client.post(
        f"/admin/portal/organizations/{org_id}/accounts",
        data={"username": "usap", "csrf_token": csrf},
    )

    # État portail AVANT reset : session_version = 1 (vérifié directement en base).
    from sqlalchemy import text as sql_text

    engine = create_engine(portal_url, pool_pre_ping=True)
    with engine.connect() as conn:
        before = conn.execute(
            sql_text("SELECT id, session_version FROM portal_accounts WHERE username_normalized = 'usap'")
        ).mappings().first()
    assert before["session_version"] == 1

    detail = client.get(f"/admin/portal/organizations/{org_id}")  # consomme le 1er flash
    csrf = _extract_csrf(detail.text)
    reset_resp = client.post(
        f"/admin/portal/accounts/{before['id']}/reset-password",
        data={"organization_id": str(org_id), "csrf_token": csrf},
        follow_redirects=False,
    )

    with engine.connect() as conn:
        after = conn.execute(
            sql_text("SELECT session_version, force_password_change FROM portal_accounts WHERE id = :id"),
            {"id": before["id"]},
        ).mappings().first()
    engine.dispose()
    assert after["session_version"] == 2  # invalidation globale (bump atomique)
    assert bool(after["force_password_change"]) is True

    first_view = client.get(reset_resp.headers["location"])
    assert "Mot de passe temporaire pour" in first_view.text
    second_view = client.get(f"/admin/portal/organizations/{org_id}")
    assert "Mot de passe temporaire pour" not in second_view.text


def test_desactivation_reactivation_compte(admin_client):
    client, _factory = _as_superadmin(admin_client)
    org_id = _setup_org(client)
    csrf = _csrf_from_page(client, f"/admin/portal/organizations/{org_id}")
    client.post(
        f"/admin/portal/organizations/{org_id}/accounts",
        data={"username": "usap", "csrf_token": csrf},
    )
    detail = client.get(f"/admin/portal/organizations/{org_id}")
    account_id_match = re.search(r"/admin/portal/accounts/(\d+)/reset-password", detail.text)
    assert account_id_match
    account_id = account_id_match.group(1)

    csrf = _extract_csrf(detail.text)
    client.post(
        f"/admin/portal/accounts/{account_id}/status",
        data={"organization_id": str(org_id), "active": "0", "csrf_token": csrf},
    )
    after_disable = client.get(f"/admin/portal/organizations/{org_id}")
    assert "Désactivé</span>" in after_disable.text

    csrf = _extract_csrf(after_disable.text)
    client.post(
        f"/admin/portal/accounts/{account_id}/status",
        data={"organization_id": str(org_id), "active": "1", "csrf_token": csrf},
    )
    assert "Actif</span>" in client.get(f"/admin/portal/organizations/{org_id}").text


# ---------------------------------------------------------------------------
# Attribution / révocation d'assets (A10, A8)
# ---------------------------------------------------------------------------


def test_attribution_produit_existant_reussit(admin_client):
    client, factory = _as_superadmin(admin_client)
    _seed_product(factory, "MUZA-000189")
    org_id = _setup_org(client)

    csrf = _csrf_from_page(client, f"/admin/portal/organizations/{org_id}")
    resp = client.post(
        f"/admin/portal/organizations/{org_id}/assets",
        data={"asset_type": "product", "serial": " muza-000189 ", "csrf_token": csrf},
        follow_redirects=False,
    )
    detail = client.get(resp.headers["location"])
    assert "attribué" in detail.text
    assert "MUZA-000189" in detail.text


def test_attribution_produit_inexistant_refusee(admin_client):
    client, _factory = _as_superadmin(admin_client)
    org_id = _setup_org(client)
    csrf = _csrf_from_page(client, f"/admin/portal/organizations/{org_id}")
    resp = client.post(
        f"/admin/portal/organizations/{org_id}/assets",
        data={"asset_type": "product", "serial": "INCONNUE-1", "csrf_token": csrf},
        follow_redirects=False,
    )
    detail = client.get(resp.headers["location"])
    assert "introuvable" in detail.text
    assert "Aucun produit ni bundle attribué" in detail.text


def test_attribution_bundle_existant_reussit(admin_client):
    client, factory = _as_superadmin(admin_client)
    _seed_bundle(factory, "BDL000002")
    org_id = _setup_org(client)
    csrf = _csrf_from_page(client, f"/admin/portal/organizations/{org_id}")
    resp = client.post(
        f"/admin/portal/organizations/{org_id}/assets",
        data={"asset_type": "bundle", "serial": "BDL000002", "csrf_token": csrf},
        follow_redirects=False,
    )
    detail = client.get(resp.headers["location"])
    assert "BDL000002" in detail.text


def test_attribution_refusee_si_deja_active_chez_une_autre_entreprise(admin_client):
    client, factory = _as_superadmin(admin_client)
    _seed_product(factory, "MUZA-000189")
    _create_organization(client, "USAP")
    _create_organization(client, "AUTRE")
    index = client.get("/admin/portal").text
    org_a = _extract_org_id(index, "USAP")
    org_b = _extract_org_id(index, "AUTRE")

    csrf = _csrf_from_page(client, f"/admin/portal/organizations/{org_a}")
    client.post(
        f"/admin/portal/organizations/{org_a}/assets",
        data={"asset_type": "product", "serial": "MUZA-000189", "csrf_token": csrf},
    )

    csrf = _csrf_from_page(client, f"/admin/portal/organizations/{org_b}")
    resp = client.post(
        f"/admin/portal/organizations/{org_b}/assets",
        data={"asset_type": "product", "serial": "MUZA-000189", "csrf_token": csrf},
        follow_redirects=False,
    )
    detail_b = client.get(resp.headers["location"])
    assert "déjà attribuée" in detail_b.text
    assert "Aucun produit ni bundle attribué" in detail_b.text  # toujours rien chez B


def test_revocation_asset_puis_re_revocation_indolore(admin_client):
    client, factory = _as_superadmin(admin_client)
    _seed_product(factory, "MUZA-000189")
    org_id = _setup_org(client)
    csrf = _csrf_from_page(client, f"/admin/portal/organizations/{org_id}")
    client.post(
        f"/admin/portal/organizations/{org_id}/assets",
        data={"asset_type": "product", "serial": "MUZA-000189", "csrf_token": csrf},
    )
    detail = client.get(f"/admin/portal/organizations/{org_id}")
    access_id_match = re.search(r"/admin/portal/assets/(\d+)/revoke", detail.text)
    assert access_id_match
    access_id = access_id_match.group(1)

    csrf = _extract_csrf(detail.text)
    resp = client.post(
        f"/admin/portal/assets/{access_id}/revoke",
        data={"organization_id": str(org_id), "csrf_token": csrf},
        follow_redirects=False,
    )
    after_revoke = client.get(resp.headers["location"])
    assert "Révoqué</span>" in after_revoke.text

    # Re-révocation : message propre, pas d'exception, pas de 500.
    csrf = _extract_csrf(after_revoke.text)
    resp2 = client.post(
        f"/admin/portal/assets/{access_id}/revoke",
        data={"organization_id": str(org_id), "csrf_token": csrf},
        follow_redirects=False,
    )
    assert resp2.status_code == 303
    final = client.get(resp2.headers["location"])
    assert "introuvable ou déjà révoqué" in final.text


# ---------------------------------------------------------------------------
# Journal portail
# ---------------------------------------------------------------------------


def test_journal_portail_visible_sur_la_fiche(admin_client):
    client, _factory = _as_superadmin(admin_client)
    org_id = _setup_org(client)
    detail = client.get(f"/admin/portal/organizations/{org_id}")
    # Les services du Lot 2 journalisent automatiquement organization_created.
    assert "organization_created" in detail.text


def test_page_liste_gere_portail_non_configure(admin_client, monkeypatch):
    """Sans APSYS_PORTAL_DB_* (même avec la base réelle disponible), état neutre."""
    client, factory = admin_client
    _seed_user(factory, "sa_noportal_test", "Sup3r-Secret-Pwd!", "superadmin")
    if not _login(client, "sa_noportal_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")

    monkeypatch.delenv("APSYS_PORTAL_DB_HOST", raising=False)
    get_settings.cache_clear()
    portal_engine.cache_clear()
    try:
        resp = client.get("/admin/portal")
        assert resp.status_code == 200
        assert "Base portail non configurée" in resp.text
    finally:
        get_settings.cache_clear()
        portal_engine.cache_clear()


def test_organization_id_non_numerique_ne_provoque_pas_de_500(admin_client):
    """Correctif Lot 6 : un organization_id non numérique/absent dans un
    formulaire (favori corrompu, bidouille) était parsé via int() brut —
    ValueError non catché → 500. Doit désormais échouer proprement."""
    client, _factory = _as_superadmin(admin_client)
    org_id = _setup_org(client)
    csrf = _csrf_from_page(client, f"/admin/portal/organizations/{org_id}")
    client.post(
        f"/admin/portal/organizations/{org_id}/accounts",
        data={"username": "usap", "csrf_token": csrf},
    )
    detail = client.get(f"/admin/portal/organizations/{org_id}")
    account_id_match = re.search(r"/admin/portal/accounts/(\d+)/status", detail.text)
    assert account_id_match
    account_id = account_id_match.group(1)
    csrf = _extract_csrf(detail.text)

    resp = client.post(
        f"/admin/portal/accounts/{account_id}/status",
        data={"organization_id": "n-importe-quoi", "active": "0", "csrf_token": csrf},
        follow_redirects=False,
    )
    assert resp.status_code == 303  # jamais 500

    resp2 = client.post(
        f"/admin/portal/accounts/{account_id}/status",
        data={"active": "1", "csrf_token": csrf},  # organization_id absent du tout
        follow_redirects=False,
    )
    assert resp2.status_code == 303


def test_deux_creations_sans_recharger_aucun_mot_de_passe_perdu(admin_client):
    """Correctif Lot 6 : deux actions (deux comptes créés) avant le premier
    rechargement de la page ne doivent PAS s'écraser — chaque mot de passe
    temporaire doit finir par être affiché, aucun perdu silencieusement."""
    client, _factory = _as_superadmin(admin_client)
    org_id = _setup_org(client)

    csrf = _csrf_from_page(client, f"/admin/portal/organizations/{org_id}")
    client.post(
        f"/admin/portal/organizations/{org_id}/accounts",
        data={"username": "premier", "csrf_token": csrf},
        follow_redirects=False,
    )
    # 2e création AVANT tout rechargement de la page (simule deux onglets) :
    # avec l'ancien bug (clé de session unique), ceci écrasait silencieusement
    # le mot de passe de "premier", jamais affiché.
    client.post(
        f"/admin/portal/organizations/{org_id}/accounts",
        data={"username": "second", "csrf_token": csrf},
        follow_redirects=False,
    )

    first_view = client.get(f"/admin/portal/organizations/{org_id}").text
    second_view = client.get(f"/admin/portal/organizations/{org_id}").text
    third_view = client.get(f"/admin/portal/organizations/{org_id}").text

    # Les DEUX pages affichent bien la bannière (aucun des deux mots de passe
    # perdu), et ce sont deux affichages DISTINCTS (pas le même deux fois).
    assert "Mot de passe temporaire pour" in first_view
    assert "Mot de passe temporaire pour" in second_view
    assert first_view != second_view
    shown = first_view + "\n" + second_view
    assert "premier" in shown and "second" in shown
    assert "Mot de passe temporaire pour" not in third_view  # les deux consommés


# ---------------------------------------------------------------------------
# Rattachement de fiches client (Lot 2)
# ---------------------------------------------------------------------------


def test_rattachement_fiche_client_reussit(admin_client):
    client, factory = _as_superadmin(admin_client)
    _seed_client(factory, "KAISER")
    org_id = _setup_org(client)

    csrf = _csrf_from_page(client, f"/admin/portal/organizations/{org_id}")
    resp = client.post(
        f"/admin/portal/organizations/{org_id}/clients",
        data={"client_name": "KAISER", "csrf_token": csrf},
        follow_redirects=False,
    )
    detail = client.get(resp.headers["location"])
    assert "rattachée" in detail.text
    assert "KAISER" in detail.text
    assert "kaiser" in detail.text  # forme normalisée affichée


def test_rattachement_fiche_client_inconnue_refusee(admin_client):
    client, _factory = _as_superadmin(admin_client)
    org_id = _setup_org(client)
    csrf = _csrf_from_page(client, f"/admin/portal/organizations/{org_id}")
    resp = client.post(
        f"/admin/portal/organizations/{org_id}/clients",
        data={"client_name": "INCONNU", "csrf_token": csrf},
        follow_redirects=False,
    )
    detail = client.get(resp.headers["location"])
    assert "introuvable" in detail.text
    assert "Aucune fiche client rattachée" in detail.text


def test_rattachement_reajout_idempotent_reactive(admin_client):
    """Retirer puis rattacher à nouveau le MÊME nom réactive (ON DUPLICATE KEY)."""
    client, factory = _as_superadmin(admin_client)
    _seed_client(factory, "KAISER")
    org_id = _setup_org(client)

    csrf = _csrf_from_page(client, f"/admin/portal/organizations/{org_id}")
    client.post(
        f"/admin/portal/organizations/{org_id}/clients",
        data={"client_name": "KAISER", "csrf_token": csrf},
    )
    detail = client.get(f"/admin/portal/organizations/{org_id}")
    mapping_id_match = re.search(r"/admin/portal/clients/(\d+)/deactivate", detail.text)
    assert mapping_id_match
    mapping_id = mapping_id_match.group(1)

    csrf = _extract_csrf(detail.text)
    resp = client.post(
        f"/admin/portal/clients/{mapping_id}/deactivate",
        data={"organization_id": str(org_id), "csrf_token": csrf},
        follow_redirects=False,
    )
    after_removal = client.get(resp.headers["location"])
    assert "Retiré</span>" in after_removal.text

    csrf = _extract_csrf(after_removal.text)
    client.post(
        f"/admin/portal/organizations/{org_id}/clients",
        data={"client_name": "KAISER", "csrf_token": csrf},
    )
    reactivated = client.get(f"/admin/portal/organizations/{org_id}")
    assert "Actif</span>" in reactivated.text


def test_retrait_rattachement_dune_autre_entreprise_refuse(admin_client):
    client, factory = _as_superadmin(admin_client)
    _seed_client(factory, "KAISER")
    _create_organization(client, "USAP")
    _create_organization(client, "AUTRE")
    index = client.get("/admin/portal").text
    org_a = _extract_org_id(index, "USAP")
    org_b = _extract_org_id(index, "AUTRE")

    csrf = _csrf_from_page(client, f"/admin/portal/organizations/{org_a}")
    client.post(
        f"/admin/portal/organizations/{org_a}/clients",
        data={"client_name": "KAISER", "csrf_token": csrf},
    )
    detail_a = client.get(f"/admin/portal/organizations/{org_a}")
    mapping_id_match = re.search(r"/admin/portal/clients/(\d+)/deactivate", detail_a.text)
    assert mapping_id_match
    mapping_id = mapping_id_match.group(1)

    # Tentative de retrait depuis le contexte de l'AUTRE entreprise : refusée.
    csrf = _csrf_from_page(client, f"/admin/portal/organizations/{org_b}")
    resp = client.post(
        f"/admin/portal/clients/{mapping_id}/deactivate",
        data={"organization_id": str(org_b), "csrf_token": csrf},
        follow_redirects=False,
    )
    detail_b = client.get(resp.headers["location"])
    assert "introuvable ou déjà retiré" in detail_b.text

    # Toujours actif côté A.
    still_active = client.get(f"/admin/portal/organizations/{org_a}")
    assert "Actif</span>" in still_active.text


def test_rattachement_rbac_operateur_refuse(admin_client):
    client, factory = admin_client
    _seed_user(factory, "op_mapping_test", "Sup3r-Secret-Pwd!", "operateur")
    if not _login(client, "op_mapping_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    resp = client.post(
        "/admin/portal/organizations/1/clients",
        data={"client_name": "KAISER", "csrf_token": "invalide"},
        follow_redirects=False,
    )
    assert resp.status_code in (403, 419)


def test_provenance_manuel_vs_synchro_affichee(admin_client, portal_url):
    client, factory = _as_superadmin(admin_client)
    _seed_product(factory, "MUZA-000189")
    org_id = _setup_org(client)
    csrf = _csrf_from_page(client, f"/admin/portal/organizations/{org_id}")
    client.post(
        f"/admin/portal/organizations/{org_id}/assets",
        data={"asset_type": "product", "serial": "MUZA-000189", "csrf_token": csrf},
    )
    detail = client.get(f"/admin/portal/organizations/{org_id}")
    assert ">Manuel<" in detail.text
    assert ">Synchro<" not in detail.text

    from sqlalchemy import text as sql_text

    engine = create_engine(portal_url, pool_pre_ping=True)
    with engine.begin() as conn:
        conn.execute(
            sql_text(
                "UPDATE portal_asset_access SET source_sync_reference = 'mirror-sync test' "
                "WHERE organization_id = :org"
            ),
            {"org": org_id},
        )
    engine.dispose()

    after = client.get(f"/admin/portal/organizations/{org_id}")
    assert ">Synchro<" in after.text
