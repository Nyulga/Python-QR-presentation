"""Durcissement P1-2 (observabilite synchro miroir, audit externe 2026-07-22).

Constat confirmé : ``_run_mirror_sync_once`` avalait toute exception (log
``warning`` avec seulement le nom de classe), sans rien persister — un miroir
en échec silencieux depuis des jours était invisible. Ce module verrouille :

- l'échec persiste un résultat ``error`` dans ``app_settings`` (session NEUVE,
  la session courante ayant échoué) SANS secret dans le message ;
- un événement système catégorie ``mirror`` (pas ``system`` — déjà utilisé
  pour le refus de démarrage sur config invalide, cf. brief) est émis ;
- le succès pose ``last_success_at`` (distinct de ``last_run_at``) ;
- ``/health/ready`` reflète la fraîcheur de la synchro, sans changer
  ``/health`` (sonde Docker/compose existante).

MariaDB (testcontainers) requis : ``AppSettingRepository.set()`` utilise un
UPSERT MySQL (``ON DUPLICATE KEY UPDATE``), incompatible SQLite. Auto-skip si
Docker est absent (cf. conftest_mariadb.py).
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

pytest_plugins = ["conftest_mariadb"]

_CLEAN_TABLES = ("app_settings", "error_logs")


def _clean(engine) -> None:
    with engine.begin() as conn:
        for table in _CLEAN_TABLES:
            conn.execute(text(f"DELETE FROM {table}"))


@pytest.fixture()
def observability_env(mariadb_engine, monkeypatch):
    """Branche ``app.main`` sur MariaDB (session factory + moteur) et nettoie
    ``app_settings``/``error_logs`` avant/après — état partagé du conteneur
    session-scoped, sinon les tests se polluent entre eux."""

    import app.core.database as database_module
    import app.main as main_module

    _clean(mariadb_engine)
    factory = sessionmaker(bind=mariadb_engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(main_module, "SessionLocal", factory)
    monkeypatch.setattr(main_module, "engine", mariadb_engine)
    # record_system_event fait `from app.core.database import SessionLocal`
    # en LOCAL (import différé) : c'est CET attribut qu'il faut patcher.
    monkeypatch.setattr(database_module, "SessionLocal", factory)
    monkeypatch.setattr(
        main_module,
        "settings",
        SimpleNamespace(mirror_sync_interval_hours=24.0),
    )
    monkeypatch.setattr(main_module, "apply_auto_grant_after_mirror_sync", lambda result: None)
    yield main_module, factory
    _clean(mariadb_engine)


class _FakeSyncService:
    def __init__(self, db, settings, *, result=None, raises=None):
        self._result = result
        self._raises = raises

    def run_configured(self):
        if self._raises is not None:
            raise self._raises
        return self._result


def _read_state(factory):
    """Lit l'état courant dans une session DÉDIÉE, fermée immédiatement — ne
    jamais laisser une session ouverte, sous peine de verrou (constaté :
    ``Lock wait timeout`` sur le nettoyage entre tests)."""
    from app.domain.repositories import AppSettingRepository

    session = factory()
    try:
        return AppSettingRepository(session).mirror_sync_settings()
    finally:
        session.close()


def _seed(factory, *, enabled=None, status=None, message="", counts=None, last_success_at=None):
    from app.domain.repositories import AppSettingRepository

    session = factory()
    try:
        repo = AppSettingRepository(session)
        if enabled is not None:
            repo.set_mirror_sync_settings(enabled, ["public_product_sheet"], None)
        if status is not None:
            repo.set_mirror_sync_result(status, message, counts or {}, None)
        if last_success_at is not None:
            import json as _json

            current = repo.mirror_sync_settings()
            current["last_success_at"] = last_success_at
            repo.set(repo.MIRROR_SYNC_SETTINGS, _json.dumps(current, ensure_ascii=False), None)
        session.commit()
    finally:
        session.close()


def _read_events(factory):
    from app.domain.repositories import ErrorLogRepository

    session = factory()
    try:
        repo = ErrorLogRepository(session)
        return repo.count(), repo.list_recent()
    finally:
        session.close()


# ---------------------------------------------------------------------------
# _run_mirror_sync_once — succès : last_success_at posé
# ---------------------------------------------------------------------------


def test_success_records_last_success_at(observability_env, monkeypatch):
    main_module, factory = observability_env
    monkeypatch.setattr(
        main_module,
        "MirrorSyncService",
        lambda db, settings: _FakeSyncService(
            db, settings, result={"status": "ok", "message": "Synchronisation miroir terminee.", "counts": {}}
        ),
    )

    main_module._run_mirror_sync_once()

    state = _read_state(factory)
    assert state["last_status"] == "ok"
    assert state["last_success_at"]
    assert state["last_run_at"]


# ---------------------------------------------------------------------------
# _run_mirror_sync_once — échec : persistance + événement + message expurgé
# ---------------------------------------------------------------------------


def test_failure_persists_error_result_in_fresh_session(observability_env, monkeypatch):
    main_module, factory = observability_env
    monkeypatch.setattr(
        main_module,
        "MirrorSyncService",
        lambda db, settings: _FakeSyncService(db, settings, raises=RuntimeError("boom")),
    )

    main_module._run_mirror_sync_once()  # ne doit jamais lever

    state = _read_state(factory)
    assert state["last_status"] == "error"
    assert not state["last_success_at"]  # jamais réussi : pas d'horodatage de succès


def test_failure_message_never_leaks_dsn_credentials(observability_env, monkeypatch):
    main_module, factory = observability_env
    dsn = "mysql+pymysql://apsys_qr_app:S3cr3t-Pass@10.0.0.5:3306/apsys_qr"
    monkeypatch.setattr(
        main_module,
        "MirrorSyncService",
        lambda db, settings: _FakeSyncService(
            db, settings, raises=RuntimeError(f"connexion refusee: {dsn}")
        ),
    )

    main_module._run_mirror_sync_once()

    state = _read_state(factory)
    assert "S3cr3t-Pass" not in state["last_message"]
    assert "***redacted***" in state["last_message"]


def test_failure_emits_mirror_category_system_event(observability_env, monkeypatch):
    main_module, factory = observability_env
    dsn = "mysql+pymysql://apsys_qr_app:S3cr3t-Pass@10.0.0.5:3306/apsys_qr"
    monkeypatch.setattr(
        main_module,
        "MirrorSyncService",
        lambda db, settings: _FakeSyncService(
            db, settings, raises=RuntimeError(f"connexion refusee: {dsn}")
        ),
    )

    main_module._run_mirror_sync_once()

    count, recent = _read_events(factory)
    assert count == 1
    group = recent[0]
    assert group["category"] == "mirror"
    assert group["severity"] == "warning"
    assert "S3cr3t-Pass" not in group["message"]


def test_persistence_failure_itself_never_crashes_the_loop(observability_env, monkeypatch):
    """Un échec de LA PERSISTANCE d'échec (session neuve KO) ne doit jamais
    remonter — best-effort jusqu'au bout."""
    main_module, factory = observability_env
    monkeypatch.setattr(
        main_module,
        "MirrorSyncService",
        lambda db, settings: _FakeSyncService(db, settings, raises=RuntimeError("boom")),
    )

    def _boom_session_local():
        raise RuntimeError("session neuve indisponible")

    calls = {"n": 0}
    real_factory = factory

    def _flaky_session_local():
        calls["n"] += 1
        if calls["n"] == 1:
            return real_factory()
        raise RuntimeError("session neuve indisponible")

    monkeypatch.setattr(main_module, "SessionLocal", _flaky_session_local)

    main_module._run_mirror_sync_once()  # ne doit jamais lever malgre l'echec de la 2e session


# ---------------------------------------------------------------------------
# /health/ready
# ---------------------------------------------------------------------------


def _client(main_module):
    from starlette.testclient import TestClient

    return TestClient(main_module.app, client=("127.0.0.1", 50000))


def test_health_ready_mirror_not_configured(observability_env, test_env):
    main_module, factory = observability_env
    client = _client(main_module)
    resp = client.get("/health/ready")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["mirror"] == "not_configured"


def test_health_ready_mirror_fresh_is_ok(observability_env, test_env):
    main_module, factory = observability_env
    _seed(factory, enabled=True, status="ok", message="Synchronisation miroir terminee.")

    resp = _client(main_module).get("/health/ready")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["mirror"] == "ok"
    assert body["mirror_age_seconds"] is not None


def test_health_ready_mirror_stale_is_degraded(observability_env, test_env):
    from datetime import timedelta

    from app.domain.models import utc_now

    main_module, factory = observability_env
    _seed(factory, enabled=True, status="ok", message="Synchronisation miroir terminee.")
    # Recule artificiellement le dernier succès de 3 jours (>> 2x 24h).
    stale_at = (utc_now() - timedelta(days=3)).isoformat()
    _seed(factory, last_success_at=stale_at)

    resp = _client(main_module).get("/health/ready")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "degraded"
    assert body["mirror"] == "stale"


def test_health_ready_mirror_never_succeeded_is_degraded(observability_env, test_env):
    main_module, factory = observability_env
    # Activé mais jamais réussi (ni échec ni succès) : fraîcheur inconnue = stale.
    _seed(factory, enabled=True)

    resp = _client(main_module).get("/health/ready")
    assert resp.status_code == 503
    assert resp.json()["mirror"] == "stale"


def test_health_unchanged_by_p1_2(observability_env, test_env):
    """Non-régression explicite du brief : `/health` (sonde Docker/compose)
    reste inchangé — mêmes clés, pas de nouveau champ mirror."""
    main_module, factory = observability_env
    resp = _client(main_module).get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "ok"}
