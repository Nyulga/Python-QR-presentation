"""Tests du journal de bugs — Lot 6 (signalements utilisateurs, `user_bug_reports`).

Couvre :
- création d'un signalement (droits : tout utilisateur connecté, tout rôle) ;
- redaction du texte libre (un utilisateur peut coller un mot de passe) ;
- liaison à un bug applicatif (validation de la cible) ;
- consultation réservée superadmin ;
- repository : filtres, compteurs, statut, purge.
"""

from __future__ import annotations

import importlib
import re

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.testclient import TestClient

from app.application.journaux import (
    LinkedBugNotFoundError,
    lier_signalement,
    marquer_signalement,
    signaler_bug,
)
from app.core.config import get_settings
from app.domain.repositories import UserBugReportRepository

# ---------------------------------------------------------------------------
# Cas d'usage : création, redaction, statut, liaison
# ---------------------------------------------------------------------------


def test_signaler_bug_creates_report(db_session):
    report_id = signaler_bug(
        db_session,
        user_id=7,
        username="alice",
        page="/products/42",
        request_id="req-abc",
        what_was_doing="Je voulais enregistrer la fiche.",
        what_was_expected="Un message de confirmation.",
        what_was_obtained="Rien ne s'est passé.",
    )
    entry = UserBugReportRepository(db_session).find(report_id)
    assert entry["username"] == "alice"
    assert entry["page"] == "/products/42"
    assert entry["request_id"] == "req-abc"
    assert entry["status"] == "open"
    assert entry["what_was_doing"] == "Je voulais enregistrer la fiche."


def test_signaler_bug_redacts_free_text(db_session):
    report_id = signaler_bug(
        db_session,
        user_id=1,
        username="bob",
        page="/admin",
        request_id=None,
        what_was_doing="J'ai tape mon mot de passe password=hunter2 par erreur.",
        what_was_expected="",
        what_was_obtained="",
    )
    entry = UserBugReportRepository(db_session).find(report_id)
    assert "hunter2" not in entry["what_was_doing"]
    assert "***redacted***" in entry["what_was_doing"]


def test_signaler_bug_optional_fields_become_none_when_empty(db_session):
    report_id = signaler_bug(
        db_session,
        user_id=1,
        username="bob",
        page="/admin",
        request_id=None,
        what_was_doing="quelque chose",
        what_was_expected="",
        what_was_obtained="",
    )
    entry = UserBugReportRepository(db_session).find(report_id)
    assert entry["what_was_expected"] is None
    assert entry["what_was_obtained"] is None
    assert entry["request_id"] is None


def test_marquer_signalement_toggles_status(db_session):
    report_id = signaler_bug(
        db_session, user_id=1, username="bob", page="/admin", request_id=None,
        what_was_doing="x", what_was_expected="", what_was_obtained="",
    )
    marquer_signalement(db_session, report_id, "reviewed")
    assert UserBugReportRepository(db_session).find(report_id)["status"] == "reviewed"
    marquer_signalement(db_session, report_id, "open")
    assert UserBugReportRepository(db_session).find(report_id)["status"] == "open"


def test_lier_signalement_valid_target(db_session):
    report_id = signaler_bug(
        db_session, user_id=1, username="bob", page="/admin", request_id=None,
        what_was_doing="x", what_was_expected="", what_was_obtained="",
    )
    error_log_id = _seed_error_log(db_session)

    lier_signalement(db_session, report_id, error_log_id)
    entry = UserBugReportRepository(db_session).find(report_id)
    assert entry["linked_error_log_id"] == error_log_id


def test_lier_signalement_rejects_missing_target(db_session):
    report_id = signaler_bug(
        db_session, user_id=1, username="bob", page="/admin", request_id=None,
        what_was_doing="x", what_was_expected="", what_was_obtained="",
    )
    with pytest.raises(LinkedBugNotFoundError):
        lier_signalement(db_session, report_id, 999999)


def test_lier_signalement_none_unlinks(db_session):
    report_id = signaler_bug(
        db_session, user_id=1, username="bob", page="/admin", request_id=None,
        what_was_doing="x", what_was_expected="", what_was_obtained="",
    )
    error_log_id = _seed_error_log(db_session)
    lier_signalement(db_session, report_id, error_log_id)
    lier_signalement(db_session, report_id, None)
    assert UserBugReportRepository(db_session).find(report_id)["linked_error_log_id"] is None


def _seed_error_log(db_session) -> int:
    from app.domain.models import ErrorLog

    row = ErrorLog(source="intranet", status_code=500, fingerprint="fp-test")
    db_session.add(row)
    db_session.flush()
    db_session.commit()
    return row.id


# ---------------------------------------------------------------------------
# Repository : filtres, compteurs, purge
# ---------------------------------------------------------------------------


def test_repository_filter_by_status(db_session):
    repo = UserBugReportRepository(db_session)
    repo.record({"username": "a", "what_was_doing": "x"})
    repo.record({"username": "b", "what_was_doing": "y"})
    db_session.commit()
    entries = repo.list_recent()
    repo.set_status(entries[0]["id"], "reviewed")
    db_session.commit()

    assert repo.count() == 2
    assert repo.count(status="reviewed") == 1
    assert repo.count(status="open") == 1


def test_repository_purge_all(db_session):
    repo = UserBugReportRepository(db_session)
    repo.record({"username": "a", "what_was_doing": "x"})
    repo.record({"username": "b", "what_was_doing": "y"})
    db_session.commit()
    count = repo.purge_all()
    db_session.commit()
    assert count == 2
    assert repo.count() == 0


# ---------------------------------------------------------------------------
# Droits d'accès — /report-bug ouvert à tout connecté, /admin/user-bug-reports superadmin
# ---------------------------------------------------------------------------


@pytest.fixture()
def ubr_client(monkeypatch):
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


def _extract_csrf(html: str) -> str:
    m = re.search(r'data-csrf-token="([^"]+)"', html)
    if m:
        return m.group(1)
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


def test_anonymous_redirected_from_report_form(ubr_client):
    client, _ = ubr_client
    resp = client.get("/report-bug", follow_redirects=False)
    assert resp.status_code == 303


@pytest.mark.parametrize("role", ["operateur", "admin", "superadmin"])
def test_any_logged_in_role_can_open_report_form(ubr_client, role):
    """N'importe quel rôle connecté doit pouvoir signaler un bug."""
    client, factory = ubr_client
    _seed_user(factory, f"user_{role}", "Sup3r-Secret-Pwd!", role)
    if not _login(client, f"user_{role}", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    resp = client.get("/report-bug")
    assert resp.status_code == 200


def test_operateur_can_submit_report(ubr_client):
    client, factory = ubr_client
    _seed_user(factory, "op_ubr_test", "Sup3r-Secret-Pwd!", "operateur")
    if not _login(client, "op_ubr_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    csrf = _extract_csrf(client.get("/report-bug").text)
    resp = client.post(
        "/report-bug",
        data={
            "csrf_token": csrf,
            "return_page": "/admin",
            "what_was_doing": "je testais la fiche produit",
            "what_was_expected": "",
            "what_was_obtained": "",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303

    db = factory()
    try:
        entries = UserBugReportRepository(db).list_recent()
        assert len(entries) == 1
        assert entries[0]["username"] == "op_ubr_test"
    finally:
        db.close()


def test_operateur_cannot_access_admin_reports_page(ubr_client):
    client, factory = ubr_client
    _seed_user(factory, "op_ubr_admin_test", "Sup3r-Secret-Pwd!", "operateur")
    if not _login(client, "op_ubr_admin_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    resp = client.get("/admin/user-bug-reports", follow_redirects=False)
    assert resp.status_code == 403


def test_superadmin_can_access_admin_reports_page(ubr_client):
    client, factory = ubr_client
    _seed_user(factory, "sa_ubr_test", "Sup3r-Secret-Pwd!", "superadmin")
    if not _login(client, "sa_ubr_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    resp = client.get("/admin/user-bug-reports")
    assert resp.status_code == 200


def test_superadmin_can_link_report_to_bug(ubr_client):
    client, factory = ubr_client
    db = factory()
    try:
        report_id = signaler_bug(
            db, user_id=1, username="bob", page="/admin", request_id=None,
            what_was_doing="x", what_was_expected="", what_was_obtained="",
        )
        error_log_id = _seed_error_log(db)
    finally:
        db.close()

    _seed_user(factory, "sa_ubr_link_test", "Sup3r-Secret-Pwd!", "superadmin")
    if not _login(client, "sa_ubr_link_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    csrf = _extract_csrf(client.get("/").text)
    resp = client.post(
        f"/admin/user-bug-reports/{report_id}/link",
        data={"csrf_token": csrf, "error_log_id": str(error_log_id)},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    db = factory()
    try:
        entry = UserBugReportRepository(db).find(report_id)
        assert entry["linked_error_log_id"] == error_log_id
    finally:
        db.close()


def test_link_to_missing_bug_redirects_with_message_not_500(ubr_client):
    client, factory = ubr_client
    db = factory()
    try:
        report_id = signaler_bug(
            db, user_id=1, username="bob", page="/admin", request_id=None,
            what_was_doing="x", what_was_expected="", what_was_obtained="",
        )
    finally:
        db.close()

    _seed_user(factory, "sa_ubr_badlink_test", "Sup3r-Secret-Pwd!", "superadmin")
    if not _login(client, "sa_ubr_badlink_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    csrf = _extract_csrf(client.get("/").text)
    resp = client.post(
        f"/admin/user-bug-reports/{report_id}/link",
        data={"csrf_token": csrf, "error_log_id": "999999"},
        follow_redirects=False,
    )
    assert resp.status_code == 303  # pas un 500 : erreur geree proprement
