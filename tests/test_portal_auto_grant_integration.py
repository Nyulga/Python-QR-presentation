"""Auto-grant portail — intégration de bout en bout sur MariaDB réelle.

Un conteneur MariaDB migré à head (chaîne ``alembic/portal``, donc 0002 incluse)
sert la base portail ; chaque test repart de tables VIDES. On câble le SERVICE
RÉEL (``PortalAutoGrantService``) sur les REPOSITORIES SQL RÉELS et on lui donne
directement les couples ``(client, série)`` publiés — l'équivalent exact de ce
que ``MirrorSyncService.run`` expose et que la composition intranet lui passe.

Prouve les critères d'acceptation de la mission (§7) côté données : parcours
synchro → grants posés, idempotence, révocation manuelle respectée, ré-expédition
additive, multi-tenant, audit ``asset_access.auto_granted`` (série masquée).
Auto-skip sans Docker.
"""

from __future__ import annotations

import os
import pathlib
from datetime import datetime
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, make_url, text

from app.core.config import get_settings
from app.core.security import normalize_serial
from app.domain.repositories.client import ClientRepository

MySqlContainer = pytest.importorskip(
    "testcontainers.mysql", reason="testcontainers[mysql] absent — pip install .[dev]"
).MySqlContainer
from conftest_mariadb import start_mariadb_container  # noqa: E402

_ROOT = pathlib.Path(__file__).resolve().parent.parent
_ENV_KEYS = (
    "APSYS_PORTAL_DB_HOST",
    "APSYS_PORTAL_DB_PORT",
    "APSYS_PORTAL_DB_NAME",
    "APSYS_PORTAL_DB_USER",
    "APSYS_PORTAL_DB_PASS",
)
NOW = datetime(2026, 7, 21, 9, 0, 0)


@pytest.fixture(scope="module")
def portal_engine():
    """Conteneur MariaDB migré à head (chaîne portail, 0002 comprise)."""
    try:
        container = start_mariadb_container()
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
        get_settings.cache_clear()
        container.stop()


@pytest.fixture
def env(portal_engine):
    """Service RÉEL sur repos SQL RÉELS, tables vidées avant chaque test."""
    from app.application.portal.audit import PortalAuditService
    from app.application.portal.auto_grant import PortalAutoGrantService
    from app.domain.portal_repositories.portal_asset_access import SqlPortalAssetAccessRepository
    from app.domain.portal_repositories.portal_audit import SqlPortalAuditRepository
    from app.domain.portal_repositories.portal_organization_clients import (
        SqlPortalOrganizationClientRepository,
    )
    from app.domain.portal_repositories.portal_organizations import (
        SqlPortalOrganizationRepository,
    )

    with portal_engine.begin() as conn:
        for table in (
            "portal_audit_logs",
            "portal_asset_access",
            "portal_organization_clients",
            "portal_organizations",
        ):
            conn.execute(text(f"DELETE FROM {table}"))  # noqa: S608 — nom constant

    organizations = SqlPortalOrganizationRepository(portal_engine)
    mappings = SqlPortalOrganizationClientRepository(portal_engine)
    access = SqlPortalAssetAccessRepository(portal_engine)
    service = PortalAutoGrantService(
        mappings,
        access,
        PortalAuditService(SqlPortalAuditRepository(portal_engine), clock=lambda: NOW),
        normalize_client=ClientRepository.normalize,
        normalize_serial=normalize_serial,
        clock=lambda: NOW,
    )
    return SimpleNamespace(
        engine=portal_engine,
        organizations=organizations,
        mappings=mappings,
        access=access,
        service=service,
    )


def _org(env, name, key):
    return env.organizations.create(public_key=key, display_name=name, created_by_user_id=1)


def _map(env, org_id, name):
    return env.mappings.add(
        organization_id=org_id,
        client_name=name,
        client_name_normalized=ClientRepository.normalize(name),
    )


def test_parcours_synchro_pose_le_droit_et_audite(env):
    org = _org(env, "Kaiser SA", "11111111-1111-4111-8111-111111111111")
    _map(env, org.id, "Kaiser")

    summary = env.service.grant_for_published(
        [("Kaiser", "MUZA-000189"), ("Bosch", "BB-2")], sync_reference="run-1"
    )

    assert summary.granted == 1 and summary.per_organization == {org.id: 1}
    posed = env.access.find_active_for_org_by_serial(org.id, "MUZA-000189")
    assert posed is not None and posed.is_active
    assert posed.source_sync_reference == "run-1"
    # URL opaque (jamais la série) portée par portal_asset_id.
    assert posed.portal_asset_id and "MUZA" not in posed.portal_asset_id

    with env.engine.connect() as conn:
        audit = conn.execute(
            text(
                "SELECT event_type, organization_id, metadata_json "
                "FROM portal_audit_logs WHERE event_type = 'asset_access.auto_granted'"
            )
        ).mappings().all()
    assert len(audit) == 1
    assert audit[0]["organization_id"] == org.id
    assert '"serial_masked":"MU***89"' in audit[0]["metadata_json"]
    assert "MUZA-000189" not in audit[0]["metadata_json"]


def test_idempotence_deux_synchros_zero_doublon(env):
    org = _org(env, "Kaiser", "11111111-1111-4111-8111-111111111111")
    _map(env, org.id, "Kaiser")

    first = env.service.grant_for_published([("Kaiser", "S1")], sync_reference="run-1")
    second = env.service.grant_for_published([("Kaiser", "S1")], sync_reference="run-2")

    assert first.granted == 1 and second.granted == 0
    assert env.access.count_active_for_organization(org.id) == 1
    with env.engine.connect() as conn:
        count = conn.execute(
            text("SELECT COUNT(*) FROM portal_asset_access WHERE normalized_serial = 'S1'")
        ).scalar()
    assert count == 1


def test_revocation_manuelle_respectee_au_run_suivant(env):
    org = _org(env, "Kaiser", "11111111-1111-4111-8111-111111111111")
    _map(env, org.id, "Kaiser")
    env.service.grant_for_published([("Kaiser", "S1")], sync_reference="run-1")
    posed = env.access.find_active_for_org_by_serial(org.id, "S1")
    assert env.access.revoke(posed.id, organization_id=org.id, at=NOW) is True

    again = env.service.grant_for_published([("Kaiser", "S1")], sync_reference="run-2")

    assert again.granted == 0
    assert env.access.find_active_for_org_by_serial(org.id, "S1") is None


def test_reexpedition_additive_et_multi_tenant(env):
    org_a = _org(env, "Client A", "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
    org_b = _org(env, "Client B", "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
    org_c = _org(env, "Client C (non rattaché)", "cccccccc-cccc-4ccc-8ccc-cccccccccccc")
    _map(env, org_a.id, "Alpha")
    _map(env, org_b.id, "Beta")

    # Produit d'abord expédié au client Alpha.
    env.service.grant_for_published([("Alpha", "S1")], sync_reference="run-1")
    # Ré-expédié au client Beta : le produit publié porte désormais client=Beta.
    env.service.grant_for_published([("Beta", "S1")], sync_reference="run-2")

    # Additif : A garde son droit, B l'obtient (retrait = décision manuelle).
    assert env.access.find_active_for_org_by_serial(org_a.id, "S1") is not None
    assert env.access.find_active_for_org_by_serial(org_b.id, "S1") is not None
    # Multi-tenant strict : une entreprise non rattachée ne voit rien.
    assert env.access.find_active_for_org_by_serial(org_c.id, "S1") is None


def test_client_ambigu_aucun_droit_pose_et_audite(env):
    """P0-1 côté données : un nom rattaché à 2 entreprises actives ne pose AUCUN
    droit en base ; l'audit ``asset_access.auto_grant_ambiguous`` est présent
    (série jamais en clair). La visibilité dans /admin/bugs est portée par la
    composition (``record_system_event`` catégorie ``portal``), couverte par les
    tests unitaires — la base intranet principale n'est pas montée ici."""
    org_a = _org(env, "Client A", "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
    org_b = _org(env, "Client B", "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
    _map(env, org_a.id, "Kaiser")
    _map(env, org_b.id, "Kaiser")

    summary = env.service.grant_for_published(
        [("Kaiser", "MUZA-000189"), ("Kaiser", "S2")], sync_reference="run-1"
    )

    # Aucun droit posé : ni pour A, ni pour B, aucune série.
    assert summary.granted == 0
    assert env.access.count_active_for_organization(org_a.id) == 0
    assert env.access.count_active_for_organization(org_b.id) == 0
    key = ClientRepository.normalize("Kaiser")
    assert summary.ambiguous == {key: (org_a.id, org_b.id)}
    with env.engine.connect() as conn:
        rows = conn.execute(text("SELECT COUNT(*) FROM portal_asset_access")).scalar()
        audit = conn.execute(
            text(
                "SELECT metadata_json FROM portal_audit_logs "
                "WHERE event_type = 'asset_access.auto_grant_ambiguous'"
            )
        ).mappings().all()
    assert rows == 0
    # UNE entrée d'audit (par client, pas par série), sans série en clair.
    assert len(audit) == 1
    assert "MUZA-000189" not in audit[0]["metadata_json"]
    assert '"serials_skipped":2' in audit[0]["metadata_json"]


def test_entreprise_et_rattachement_inactifs_ignores(env):
    org_off = _org(env, "Désactivée", "dddddddd-dddd-4ddd-8ddd-dddddddddddd")
    _map(env, org_off.id, "Kaiser")
    env.organizations.set_status(org_off.id, "disabled")

    org_on = _org(env, "Active", "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee")
    row = _map(env, org_on.id, "Bosch")
    env.mappings.deactivate(row.id, organization_id=org_on.id)

    summary = env.service.grant_for_published(
        [("Kaiser", "S1"), ("Bosch", "S2")], sync_reference="run-1"
    )

    assert summary.granted == 0
    assert env.access.count_active_for_organization(org_off.id) == 0
    assert env.access.count_active_for_organization(org_on.id) == 0
