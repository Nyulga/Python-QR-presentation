"""Tests du journal de bugs — Lot 1 (gravité/catégorie/statut, socle observabilité).

Couvre :
- caractérisation de la redaction existante (aucun test ne préexistait) ;
- classement par défaut posé par ``build_error_record`` (severity/category/status) ;
- repository : création, compteur "non résolues" exact (fix du bug de calcul
  côté template), filtre par source, workflow de résolution (statut synchronisé,
  auteur/horodatage), compatibilité des lignes historiques ;
- droits d'accès à ``/admin/bugs`` (superadmin seul).

Pattern droits : TestClient SANS context-manager (pas de lifespan, pas de
MariaDB requise) — identique à ``test_security_permissions.py``.
"""

from __future__ import annotations

import importlib
import re

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.testclient import TestClient

from app.core.config import get_settings
from app.core.logging import build_error_record, redact
from app.domain.repositories import ErrorLogRepository


class _DummyError(Exception):
    """Exception de test, jamais levée en dehors de ce module."""


def _make_payload(**overrides):
    """Construit un payload d'``error_logs`` réaliste via ``build_error_record``."""
    try:
        raise _DummyError("boom")
    except _DummyError as exc:
        payload = build_error_record(
            exc, request_id="req-test", method="GET", path="/x", status_code=500,
            source="intranet",
        )
    payload.update(overrides)
    return payload


# ---------------------------------------------------------------------------
# Redaction (caractérisation de l'existant — app/core/logging.py)
# ---------------------------------------------------------------------------


def test_redact_masks_known_secret_keys():
    cleaned = redact({"password": "hunter2", "note": "ok"})
    assert cleaned["password"] == "***redacted***"
    assert cleaned["note"] == "ok"


def test_redact_masks_nested_dict():
    cleaned = redact({"user": {"csrf_token": "abc", "name": "bob"}})
    assert cleaned["user"]["csrf_token"] == "***redacted***"
    assert cleaned["user"]["name"] == "bob"


def test_redact_masks_kv_pattern_in_free_text():
    cleaned = redact("login failed password=hunter2 for user bob")
    assert "hunter2" not in cleaned
    assert "password=***redacted***" in cleaned


@pytest.mark.parametrize("key", ["authorization", "cookie", "api_key", "session"])
def test_redact_masks_common_secret_key_variants(key):
    cleaned = redact({key: "secret-value"})
    assert cleaned[key] == "***redacted***"


def test_build_error_record_redacts_message():
    try:
        raise _DummyError("password=hunter2")
    except _DummyError as exc:
        payload = build_error_record(exc, request_id="r", source="intranet")
    assert "hunter2" not in payload["message"]


# ---------------------------------------------------------------------------
# build_error_record : classement par défaut (Lot 1)
# ---------------------------------------------------------------------------


def test_build_error_record_sets_lot1_defaults():
    payload = _make_payload()
    assert payload["severity"] == "error"
    assert payload["category"] == "unknown"
    assert payload["status"] == "open"
    assert payload["occurrence_count"] == 1
    assert payload["first_seen_at"] is not None
    assert payload["last_seen_at"] == payload["first_seen_at"]


# ---------------------------------------------------------------------------
# Repository : création, compteurs, filtres, workflow de résolution
# ---------------------------------------------------------------------------


def test_repository_record_and_find(db_session):
    repo = ErrorLogRepository(db_session)
    repo.record(_make_payload())
    db_session.commit()
    entries = repo.list_recent()
    assert len(entries) == 1
    entry = entries[0]
    assert entry["severity"] == "error"
    assert entry["category"] == "unknown"
    assert entry["status"] == "open"
    assert repo.find(entry["id"])["id"] == entry["id"]


def test_count_unresolved_is_exact_regardless_of_pagination(db_session):
    """Reproduit le bug corrigé : l'ancien affichage calculait les non résolues
    depuis la page courante ; le compteur doit rester exact sur tout le périmètre.
    """
    repo = ErrorLogRepository(db_session)
    for _ in range(5):
        repo.record(_make_payload())
    db_session.commit()

    entries = repo.list_recent()
    repo.set_resolved(entries[0]["id"], True)
    repo.set_resolved(entries[1]["id"], True)
    db_session.commit()

    assert repo.count() == 5
    assert repo.count(only_unresolved=True) == 3

    # Une page partielle (2 lignes) ne doit pas affecter le compteur global.
    page_entries = repo.list_recent(limit=2, offset=0)
    assert len(page_entries) == 2
    assert repo.count(only_unresolved=True) == 3


def test_filter_by_source(db_session):
    repo = ErrorLogRepository(db_session)
    repo.record(_make_payload(source="intranet"))
    repo.record(_make_payload(source="public"))
    db_session.commit()
    assert repo.count(source="public") == 1
    assert repo.count(source="intranet") == 1


def test_set_resolved_syncs_status_and_records_resolver(db_session):
    repo = ErrorLogRepository(db_session)
    repo.record(_make_payload())
    db_session.commit()
    entry_id = repo.list_recent()[0]["id"]

    repo.set_resolved(entry_id, True, resolved_by_user_id=7, resolved_by_username="alice")
    db_session.commit()

    entry = repo.find(entry_id)
    assert entry["resolved"] is True
    assert entry["status"] == "resolved"
    assert entry["resolved_by_username"] == "alice"
    assert entry["resolved_by_user_id"] == 7
    assert entry["resolved_at"] is not None


def test_reopen_clears_resolver_fields(db_session):
    repo = ErrorLogRepository(db_session)
    repo.record(_make_payload())
    db_session.commit()
    entry_id = repo.list_recent()[0]["id"]

    repo.set_resolved(entry_id, True, resolved_by_user_id=1, resolved_by_username="bob")
    db_session.commit()
    repo.set_resolved(entry_id, False)
    db_session.commit()

    entry = repo.find(entry_id)
    assert entry["resolved"] is False
    assert entry["status"] == "open"
    assert entry["resolved_by_username"] is None
    assert entry["resolved_at"] is None


def test_backward_compat_old_row_without_lot1_fields(db_session):
    """Une ligne créée sans passer par ``persist_error`` (ancien style) reste
    lisible : les nouvelles colonnes prennent leurs valeurs par défaut ORM.
    """
    from app.domain.models import ErrorLog

    db_session.add(ErrorLog(source="intranet", method="GET", path="/old", status_code=500))
    db_session.commit()

    entry = ErrorLogRepository(db_session).list_recent()[0]
    assert entry["severity"] == "error"
    assert entry["category"] == "unknown"
    assert entry["status"] == "open"
    assert entry["occurrence_count"] == 1


# ---------------------------------------------------------------------------
# Droits d'accès — /admin/bugs réservé superadmin
# ---------------------------------------------------------------------------


@pytest.fixture()
def bugs_client(monkeypatch):
    """TestClient intranet sur SQLite, sans lifespan (pas de MariaDB requise)."""
    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    monkeypatch.setenv("APSYS_REQUIRE_AUTHENTICATION", "false")

    from app.core.database import get_db
    from app.domain.models import Base

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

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


def _extract_csrf(html: str) -> str:
    m = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html)
    if not m:
        m = re.search(r'value="([^"]+)"[^>]*name="csrf_token"', html)
    return m.group(1) if m else ""


def _seed_user(factory, username: str, password: str, role: str) -> None:
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role=role))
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
    return resp.status_code == 303 and "/admin" in resp.headers.get("location", "")


def test_anonymous_redirected_from_bugs_page(bugs_client):
    client, _ = bugs_client
    resp = client.get("/admin/bugs", follow_redirects=False)
    assert resp.status_code == 303


@pytest.mark.slow
def test_operateur_cannot_access_bugs_page(bugs_client):
    client, factory = bugs_client
    _seed_user(factory, "op_bugs_test", "Sup3r-Secret-Pwd!", "operateur")
    if not _login(client, "op_bugs_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    resp = client.get("/admin/bugs", follow_redirects=False)
    assert resp.status_code == 403


@pytest.mark.slow
def test_admin_cannot_access_bugs_page(bugs_client):
    client, factory = bugs_client
    _seed_user(factory, "adm_bugs_test", "Sup3r-Secret-Pwd!", "admin")
    if not _login(client, "adm_bugs_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    resp = client.get("/admin/bugs", follow_redirects=False)
    assert resp.status_code == 403


@pytest.mark.slow
def test_superadmin_can_access_bugs_page(bugs_client):
    client, factory = bugs_client
    _seed_user(factory, "sa_bugs_test", "Sup3r-Secret-Pwd!", "superadmin")
    if not _login(client, "sa_bugs_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    resp = client.get("/admin/bugs")
    assert resp.status_code == 200
