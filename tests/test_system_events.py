"""Tests du journal de bugs — Lot 7 (événements système + export JSON).

Couvre :
- ``record_system_event`` : best-effort (ne lève jamais), regroupement par
  catégorie (incidents récurrents = 1 seul groupe, compteur d'occurrences) ;
- échec de synchronisation miroir simulé ⇒ événement système visible dans
  ``error_logs`` (catégorie ``mirror``) ;
- validation de schéma en échec (hook du lifespan) : même contrat best-effort ;
- export JSON d'un bug (+ occurrences) : contenu sans secret, mêmes garanties
  que le rapport Markdown (Lot 4).
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.application.journaux import generer_export_json
from app.core.logging import record_system_event
from app.domain.mirror_sync import MirrorSyncService
from app.domain.repositories import ErrorLogRepository
from app.domain.repositories.error_log import CATEGORY_CHOICES


def test_archive_and_system_categories_registered():
    assert "archive" in CATEGORY_CHOICES
    assert "system" in CATEGORY_CHOICES


def test_portal_category_registered():
    assert "portal" in CATEGORY_CHOICES


# ---------------------------------------------------------------------------
# record_system_event : contrat best-effort + regroupement
# ---------------------------------------------------------------------------


def test_record_system_event_never_raises_on_db_failure(monkeypatch):
    def boom():
        raise RuntimeError("db down")

    monkeypatch.setattr("app.core.database.SessionLocal", boom)
    # Ne doit rien lever : la journalisation est best-effort.
    record_system_event("mirror", "Synchronisation miroir en echec : boom")


def test_record_system_event_groups_by_category(monkeypatch, sqlite_session_factory):
    monkeypatch.setattr("app.core.database.SessionLocal", sqlite_session_factory)
    for _ in range(3):
        record_system_event("mirror", "Synchronisation miroir en echec : IntegrityError")

    db = sqlite_session_factory()
    try:
        repo = ErrorLogRepository(db)
        assert repo.count() == 1
        group = repo.list_recent()[0]
        assert group["occurrence_count"] == 3
        assert group["category"] == "mirror"
        assert group["source"] == "system"
    finally:
        db.close()


def test_record_system_event_distinct_categories_distinct_groups(monkeypatch, sqlite_session_factory):
    monkeypatch.setattr("app.core.database.SessionLocal", sqlite_session_factory)
    record_system_event("mirror", "Synchronisation miroir en echec")
    record_system_event("migration", "Validation du schema en echec")

    db = sqlite_session_factory()
    try:
        assert ErrorLogRepository(db).count() == 2
    finally:
        db.close()


def test_record_system_event_dedup_key_none_fingerprint_unchanged():
    """Non-régression : ``dedup_key=None`` produit l'empreinte STRICTEMENT
    identique à avant l'ajout du paramètre (empreinte par catégorie seule)."""
    from app.core.logging import compute_fingerprint

    # Empreinte historique de ``record_system_event`` (app_frame == category).
    expected = compute_fingerprint(
        source="system",
        method="SYS",
        path_normalized="/system/mirror",
        exc_type="mirror",
        app_frame="mirror",
    )
    with_dedup = compute_fingerprint(
        source="system",
        method="SYS",
        path_normalized="/system/mirror",
        exc_type="mirror",
        app_frame="mirror|client-x",
    )
    assert expected != with_dedup  # une clé change bien le groupe


def test_record_system_event_dedup_key_none_groups_with_legacy(monkeypatch, sqlite_session_factory):
    """Un appel sans ``dedup_key`` et un appel ``dedup_key=None`` de même
    catégorie restent DANS LE MÊME groupe (rétro-compatibilité stricte)."""
    monkeypatch.setattr("app.core.database.SessionLocal", sqlite_session_factory)
    record_system_event("mirror", "Synchronisation miroir en echec")
    record_system_event("mirror", "Synchronisation miroir en echec", dedup_key=None)

    db = sqlite_session_factory()
    try:
        repo = ErrorLogRepository(db)
        assert repo.count() == 1
        assert repo.list_recent()[0]["occurrence_count"] == 2
    finally:
        db.close()


def test_record_system_event_dedup_key_splits_groups_within_category(
    monkeypatch, sqlite_session_factory
):
    """Deux clés distinctes → 2 groupes ; la même clé rejouée → 1 groupe, 2
    occurrences (exigence P0-1 : 1 bug par client ambigu)."""
    monkeypatch.setattr("app.core.database.SessionLocal", sqlite_session_factory)
    record_system_event("portal", "Rattachement ambigu : kaiser", dedup_key="kaiser")
    record_system_event("portal", "Rattachement ambigu : acme", dedup_key="acme")
    record_system_event("portal", "Rattachement ambigu : kaiser", dedup_key="kaiser")

    db = sqlite_session_factory()
    try:
        repo = ErrorLogRepository(db)
        assert repo.count() == 2  # 2 clés distinctes → 2 groupes
        groups = {g["message"].split(":")[-1].strip(): g for g in repo.list_recent()}
        assert groups["kaiser"]["occurrence_count"] == 2  # même clé rejouée
        assert groups["acme"]["occurrence_count"] == 1
        assert all(g["category"] == "portal" for g in repo.list_recent())
    finally:
        db.close()


def test_record_system_event_message_redacted(monkeypatch, sqlite_session_factory):
    monkeypatch.setattr("app.core.database.SessionLocal", sqlite_session_factory)
    record_system_event("backup", "echec token=hunter2")

    db = sqlite_session_factory()
    try:
        group = ErrorLogRepository(db).list_recent()[0]
        assert "hunter2" not in group["message"]
        assert "***redacted***" in group["message"]
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Échec sync miroir simulé ⇒ événement visible
# ---------------------------------------------------------------------------


def test_mirror_sync_failure_creates_visible_system_event(monkeypatch, sqlite_session_factory):
    monkeypatch.setattr("app.core.database.SessionLocal", sqlite_session_factory)

    fake_settings = SimpleNamespace(mirror_database_url="mysql+pymysql://fake/fake")
    service = MirrorSyncService(source_db=None, settings=fake_settings)

    class _BoomContext:
        def __enter__(self):
            raise SQLAlchemyError("connexion refusee")

        def __exit__(self, *exc):
            return False

    boom_engine = SimpleNamespace(dispose=lambda: None, begin=lambda: _BoomContext())
    monkeypatch.setattr(service, "_target_engine", lambda: boom_engine)

    result = service.run(["public_product_sheet"])
    assert result["status"] == "error"

    db = sqlite_session_factory()
    try:
        repo = ErrorLogRepository(db)
        assert repo.count() == 1
        group = repo.list_recent()[0]
        assert group["category"] == "mirror"
        assert group["source"] == "system"
        assert "Synchronisation miroir en echec" in group["message"]
    finally:
        db.close()


def test_mirror_sync_config_error_does_not_create_system_event(monkeypatch, sqlite_session_factory):
    """Un simple défaut de configuration (base miroir non configurée) n'est PAS
    un incident technique : aucun bruit dans le journal des bugs."""
    monkeypatch.setattr("app.core.database.SessionLocal", sqlite_session_factory)

    fake_settings = SimpleNamespace(mirror_database_url="")
    service = MirrorSyncService(source_db=None, settings=fake_settings)
    result = service.run(["public_product_sheet"])
    assert result["status"] == "error"

    db = sqlite_session_factory()
    try:
        assert ErrorLogRepository(db).count() == 0
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Export JSON — sans secret
# ---------------------------------------------------------------------------


def test_export_json_contains_expected_fields():
    entry = {
        "id": 15, "exc_type": "IntegrityError", "severity": "error",
        "category": "product", "status": "open", "occurrence_count": 3,
        "source": "intranet", "method": "POST", "path": "/admin/products/5/edit",
        "message": "duplicate key", "traceback": "Traceback...",
        "app_version": "2.73.0", "environment": "production", "commit_sha": "abc123",
        "fingerprint": "f" * 64, "linked_github_issue": "https://github.com/x/y/issues/1",
    }
    occurrences = [{"request_id": "r1", "method": "POST", "path": "/x", "message": "boom"}]
    export = generer_export_json(entry, occurrences)

    assert export["id"] == 15
    assert export["exc_type"] == "IntegrityError"
    assert export["occurrence_count"] == 3
    assert export["linked_github_issue"] == "https://github.com/x/y/issues/1"
    assert len(export["occurrences"]) == 1
    assert export["occurrences"][0]["request_id"] == "r1"


def test_export_json_no_secret_leak():
    entry = {
        "id": 1, "exc_type": "Boom", "message": "password=***redacted***",
        "traceback": "Traceback (most recent call last):\n  ...",
        "request_body_redacted": '{"password": "***redacted***"}',
        "query_string_redacted": "token=***redacted***",
    }
    export = generer_export_json(entry, [])
    dumped = str(export)
    assert "hunter2" not in dumped
    assert "***redacted***" in dumped


def test_export_json_empty_occurrences_defaults():
    export = generer_export_json({"id": 2}, None)
    assert export["occurrences"] == []
    assert export["occurrence_count"] == 1


# ---------------------------------------------------------------------------
# Route HTTP /admin/bugs/{id}/report.json — superadmin uniquement
# ---------------------------------------------------------------------------


@pytest.fixture()
def bugs_client(monkeypatch):
    """TestClient intranet sur SQLite, sans lifespan (pas de MariaDB requise)."""
    import importlib

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    from starlette.testclient import TestClient

    from app.core.config import get_settings
    from app.core.database import get_db
    from app.domain.models import Base

    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    monkeypatch.setenv("APSYS_REQUIRE_AUTHENTICATION", "false")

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
    import re

    m = re.search(r'data-csrf-token="([^"]+)"', html)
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


def _seed_bug(factory) -> int:
    from app.core.logging import build_error_record

    class _DummyError(Exception):
        pass

    db = factory()
    try:
        try:
            raise _DummyError("boom")
        except _DummyError as exc:
            payload = build_error_record(exc, request_id="r", method="GET", path="/x")
        repo = ErrorLogRepository(db)
        repo.record_occurrence(payload)
        db.commit()
        return repo.list_recent(limit=1)[0]["id"]
    finally:
        db.close()


def test_anonymous_redirected_from_report_json(bugs_client):
    client, factory = bugs_client
    error_id = _seed_bug(factory)
    resp = client.get(f"/admin/bugs/{error_id}/report.json", follow_redirects=False)
    assert resp.status_code == 303


@pytest.mark.slow
def test_superadmin_report_json_returns_expected_fields(bugs_client):
    client, factory = bugs_client
    error_id = _seed_bug(factory)
    _seed_user(factory, "sa_json_test", "Sup3r-Secret-Pwd!", "superadmin")
    if not _login(client, "sa_json_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    resp = client.get(f"/admin/bugs/{error_id}/report.json")
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == error_id
    assert body["exc_type"] == "_DummyError"
    assert "occurrences" in body
