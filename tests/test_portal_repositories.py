"""Repositories SQL du portail — intégration sur MariaDB réelle (testcontainers).

Un conteneur UNIQUE pour le module (démarrage ~30 s) : la base portail est
migrée à head par la chaîne ``alembic/portal``, puis chaque test repart de
tables VIDES (fixture ``repos`` — purge en ordre inverse des FK).

Vérifie les sémantiques que les fakes des tests de services imitent :
JOIN du statut d'entreprise, bump atomique de ``session_version``, CASE du
verrou, réactivation d'un droit révoqué (identifiant conservé), purge de
sessions, contraintes d'unicité, aller-retour d'audit. Auto-skip sans Docker.
"""

from __future__ import annotations

import os
import pathlib
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.domain.portal.entities import PortalAuditEvent

MySqlContainer = pytest.importorskip(
    "testcontainers.mysql", reason="testcontainers[mysql] absent — pip install .[dev]"
).MySqlContainer

_ROOT = pathlib.Path(__file__).resolve().parent.parent
_ENV_KEYS = (
    "APSYS_PORTAL_DB_HOST",
    "APSYS_PORTAL_DB_PORT",
    "APSYS_PORTAL_DB_NAME",
    "APSYS_PORTAL_DB_USER",
    "APSYS_PORTAL_DB_PASS",
)
NOW = datetime(2026, 7, 10, 12, 0, 0)  # secondes rondes : DATETIME MariaDB


@pytest.fixture(scope="module")
def portal_engine():
    """Conteneur MariaDB migré à head (chaîne portail) — partagé par le module."""
    try:
        container = MySqlContainer("mariadb:11.4.12")
        container.start()
    except Exception as exc:  # noqa: BLE001 — Docker indisponible (auto-skip)
        pytest.skip(f"Docker/MariaDB indisponible : {exc}")

    saved = {key: os.environ.get(key) for key in _ENV_KEYS}
    try:
        url = make_url(container.get_connection_url())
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

        engine = create_engine(get_settings().portal_database_url, pool_pre_ping=True)
        yield engine
        engine.dispose()
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        get_settings.cache_clear()  # ne pas polluer la config des autres tests
        container.stop()


@pytest.fixture
def repos(portal_engine):
    """Repositories neufs sur tables VIDES (purge en ordre inverse des FK)."""
    from app.domain.portal_repositories.portal_accounts import SqlPortalAccountRepository
    from app.domain.portal_repositories.portal_asset_access import SqlPortalAssetAccessRepository
    from app.domain.portal_repositories.portal_audit import SqlPortalAuditRepository
    from app.domain.portal_repositories.portal_organizations import SqlPortalOrganizationRepository
    from app.domain.portal_repositories.portal_sessions import SqlPortalSessionRepository

    with portal_engine.begin() as conn:
        for table in (
            "portal_audit_logs",
            "portal_sessions",
            "portal_asset_access",
            "portal_accounts",
            "portal_organizations",
        ):
            conn.execute(text(f"DELETE FROM {table}"))  # noqa: S608 — nom de table constant
    return SimpleNamespace(
        organizations=SqlPortalOrganizationRepository(portal_engine),
        accounts=SqlPortalAccountRepository(portal_engine),
        sessions=SqlPortalSessionRepository(portal_engine),
        access=SqlPortalAssetAccessRepository(portal_engine),
        audit=SqlPortalAuditRepository(portal_engine),
    )


def _org(repos, name="USAP", key="11111111-1111-4111-8111-111111111111"):
    return repos.organizations.create(
        public_key=key, display_name=name, created_by_user_id=7
    )


def _account(repos, organization_id, username="usap"):
    return repos.accounts.create(
        organization_id=organization_id,
        username_normalized=username,
        password_hash="h:secret",
        force_password_change=True,
    )


def test_organizations_roundtrip_et_statut(repos):
    organization = _org(repos)
    assert organization.status == "active" and organization.created_by_user_id == 7

    assert repos.organizations.get_by_id(organization.id).display_name == "USAP"
    assert repos.organizations.get_by_public_key(organization.public_key).id == organization.id
    assert repos.organizations.get_by_id(9999) is None

    assert repos.organizations.set_status(organization.id, "disabled") is True
    assert repos.organizations.get_by_id(organization.id).status == "disabled"
    assert repos.organizations.set_status(9999, "disabled") is False
    assert [o.id for o in repos.organizations.list_all()] == [organization.id]


def test_accounts_creation_et_statut_entreprise_joint(repos):
    organization = _org(repos)
    account = _account(repos, organization.id)

    assert account.session_version == 1
    assert account.force_password_change is True
    assert account.status == "active"
    assert account.organization_status == "active"

    # Le JOIN reflète IMMÉDIATEMENT la désactivation de l'entreprise.
    repos.organizations.set_status(organization.id, "disabled")
    assert repos.accounts.get_by_id(account.id).organization_status == "disabled"
    assert repos.accounts.get_by_username("usap").organization_status == "disabled"
    assert repos.accounts.get_by_username("fantome") is None


def test_accounts_username_unique_en_base(repos):
    organization = _org(repos)
    _account(repos, organization.id)
    with pytest.raises(IntegrityError):
        _account(repos, organization.id)  # même username_normalized


def test_accounts_compteurs_verrou_et_case_du_lock(repos):
    organization = _org(repos)
    account = _account(repos, organization.id)
    lock = NOW + timedelta(minutes=15)

    repos.accounts.record_login_failure(account.id, lock_until=None)
    repos.accounts.record_login_failure(account.id, lock_until=lock)
    state = repos.accounts.get_by_id(account.id)
    assert state.failed_login_count == 2 and state.locked_until == lock

    # lock_until=None n'EFFACE PAS un verrou déjà posé (branche CASE du SQL).
    repos.accounts.record_login_failure(account.id, lock_until=None)
    state = repos.accounts.get_by_id(account.id)
    assert state.failed_login_count == 3 and state.locked_until == lock

    repos.accounts.record_login_success(account.id, at=NOW)
    state = repos.accounts.get_by_id(account.id)
    assert state.failed_login_count == 0
    assert state.locked_until is None
    assert state.last_login_at == NOW


def test_accounts_set_password_bump_atomique(repos):
    organization = _org(repos)
    account = _account(repos, organization.id)
    repos.accounts.record_login_failure(account.id, lock_until=NOW)

    repos.accounts.set_password(
        account.id, password_hash="h:nouveau", force_password_change=False, changed_at=NOW
    )

    state = repos.accounts.get_by_id(account.id)
    assert state.password_hash == "h:nouveau"
    assert state.session_version == 2  # invalidation globale, même UPDATE
    assert state.force_password_change is False
    assert state.failed_login_count == 0 and state.locked_until is None
    assert state.password_changed_at == NOW


def test_accounts_set_status_et_bump_optionnel(repos):
    organization = _org(repos)
    account = _account(repos, organization.id)

    assert repos.accounts.set_status(account.id, "disabled", bump_session_version=True)
    state = repos.accounts.get_by_id(account.id)
    assert state.status == "disabled" and state.session_version == 2

    assert repos.accounts.set_status(account.id, "active", bump_session_version=False)
    state = repos.accounts.get_by_id(account.id)
    assert state.status == "active" and state.session_version == 2  # pas de bump

    assert repos.accounts.set_status(9999, "disabled", bump_session_version=True) is False
    assert [a.id for a in repos.accounts.list_for_organization(organization.id)] == [account.id]


def test_sessions_cycle_complet_et_purge(repos):
    organization = _org(repos)
    account = _account(repos, organization.id)

    live = repos.sessions.create(
        account_id=account.id,
        token_hash="a" * 64,
        session_version=1,
        created_at=NOW,
        expires_at=NOW + timedelta(hours=8),
        user_agent_hash=None,
        ip_hash="b" * 64,
    )
    assert live.last_seen_at == NOW and live.revoked_at is None
    assert repos.sessions.get_by_token_hash("a" * 64).id == live.id
    assert repos.sessions.get_by_token_hash("z" * 64) is None

    repos.sessions.touch(live.id, last_seen_at=NOW + timedelta(minutes=5))
    assert repos.sessions.get_by_token_hash("a" * 64).last_seen_at == NOW + timedelta(minutes=5)

    expired = repos.sessions.create(
        account_id=account.id,
        token_hash="c" * 64,
        session_version=1,
        created_at=NOW - timedelta(hours=9),
        expires_at=NOW - timedelta(hours=1),
        user_agent_hash=None,
        ip_hash=None,
    )
    revoked = repos.sessions.create(
        account_id=account.id,
        token_hash="d" * 64,
        session_version=1,
        created_at=NOW,
        expires_at=NOW + timedelta(hours=8),
        user_agent_hash=None,
        ip_hash=None,
    )
    repos.sessions.revoke(revoked.id, at=NOW)
    assert repos.sessions.get_by_token_hash("d" * 64).revoked_at == NOW

    # revoke_all ne touche que les VIVANTES (la révoquée ne compte pas).
    assert repos.sessions.revoke_all_for_account(account.id, at=NOW) == 2
    # Purge : expirée + révoquées (toutes le sont désormais).
    assert repos.sessions.delete_expired(now=NOW) == 3
    assert repos.sessions.get_by_token_hash("a" * 64) is None
    assert expired.id != live.id  # lisibilité : trois lignes distinctes créées


def test_asset_access_attribution_recherche_revocation_reactivation(repos):
    org_a = _org(repos)
    org_b = _org(repos, name="AUTRE", key="22222222-2222-4222-8222-222222222222")

    granted = repos.access.grant(
        organization_id=org_a.id,
        asset_type="product",
        normalized_serial="MUZA-000189",
        portal_asset_id="33333333-3333-4333-8333-333333333333",
        source_asset_reference="product:42",
        granted_at=NOW,
    )
    assert granted.is_active and granted.source_asset_reference == "product:42"

    found = repos.access.find_active_for_org_by_serial(org_a.id, "MUZA-000189")
    assert found is not None and found.id == granted.id
    assert repos.access.find_active_for_org_by_serial(org_b.id, "MUZA-000189") is None
    assert repos.access.find_any_active_by_serial("product", "MUZA-000189").id == granted.id
    assert repos.access.find_any_active_by_serial("bundle", "MUZA-000189") is None
    assert repos.access.get_by_portal_asset_id(granted.portal_asset_id).id == granted.id

    # Révocation : inaccessible en recherche, mais la ligne reste lisible par id.
    assert repos.access.revoke(granted.id, at=NOW) is True
    assert repos.access.revoke(granted.id, at=NOW) is False  # déjà inactive
    assert repos.access.find_active_for_org_by_serial(org_a.id, "MUZA-000189") is None
    dormant = repos.access.get_by_portal_asset_id(granted.portal_asset_id)
    assert dormant is not None and dormant.is_active is False

    # Ré-attribution même entreprise : RÉACTIVATION, identifiant conservé.
    regranted = repos.access.grant(
        organization_id=org_a.id,
        asset_type="product",
        normalized_serial="MUZA-000189",
        portal_asset_id="44444444-4444-4444-8444-444444444444",  # ignoré (réactivation)
        source_asset_reference=None,
        granted_at=NOW + timedelta(minutes=1),
    )
    assert regranted.id == granted.id
    assert regranted.portal_asset_id == granted.portal_asset_id
    assert regranted.is_active and regranted.revoked_at is None

    # Même série dans l'AUTRE type : ligne indépendante autorisée.
    repos.access.grant(
        organization_id=org_a.id,
        asset_type="bundle",
        normalized_serial="MUZA-000189",
        portal_asset_id="55555555-5555-4555-8555-555555555555",
        source_asset_reference=None,
        granted_at=NOW,
    )
    assert repos.access.count_active_for_organization(org_a.id) == 2
    assert len(repos.access.list_for_organization(org_a.id, active_only=True)) == 2
    assert len(repos.access.list_for_organization(org_a.id, active_only=False)) == 2


def test_audit_roundtrip_filtres_et_metadata(repos):
    org_a = _org(repos)
    org_b = _org(repos, name="AUTRE", key="66666666-6666-4666-8666-666666666666")
    account = _account(repos, org_a.id)

    for index, (org_id, acc_id) in enumerate(
        [(org_a.id, account.id), (org_a.id, None), (org_b.id, None)]
    ):
        repos.audit.record(
            PortalAuditEvent(
                event_type="search",
                outcome="denied",
                account_id=acc_id,
                organization_id=org_id,
                request_id=f"req-{index}",
                metadata={"serial_masked": "MU***89", "essai": index},
            ),
            created_at=NOW + timedelta(seconds=index),
        )

    everything = repos.audit.list_recent(organization_id=None, account_id=None, limit=10)
    assert len(everything) == 3
    assert everything[0]["request_id"] == "req-2"  # tri antéchronologique

    org_only = repos.audit.list_recent(organization_id=org_a.id, account_id=None, limit=10)
    assert len(org_only) == 2

    account_only = repos.audit.list_recent(
        organization_id=None, account_id=account.id, limit=10
    )
    assert len(account_only) == 1
    assert '"serial_masked":"MU***89"' in account_only[0]["metadata_json"]

    assert len(repos.audit.list_recent(organization_id=None, account_id=None, limit=1)) == 1
