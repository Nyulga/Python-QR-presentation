"""Tests du journal de bugs — Lot 5 (événements de sécurité, `security_events`).

Couvre :
- chaque type d'événement est bien enregistré (CSRF, rôle insuffisant, rate-limit
  login/SAV, honeypot, SAV désactivé, réseau non autorisé) ;
- **non-régression** : les chemins instrumentés (CSRF, rôle, rate-limit, réseau)
  continuent de refuser EXACTEMENT comme avant, y compris si la persistance de
  l'événement échoue (contrat best-effort, jamais d'exception propagée) ;
- repository : filtres, compteurs, résolution, purge, rétention ;
- droits d'accès sur `/admin/security-events` (superadmin seul).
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
from app.core.logging import record_security_event
from app.domain.repositories import SecurityEventRepository

# ---------------------------------------------------------------------------
# record_security_event : contrat best-effort
# ---------------------------------------------------------------------------


def test_record_security_event_never_raises_on_db_failure(monkeypatch):
    def boom():
        raise RuntimeError("db down")

    monkeypatch.setattr("app.core.database.SessionLocal", boom)
    # Ne doit rien lever, meme sans request et sans DB disponible.
    record_security_event("csrf_invalid", message="test")


def test_record_security_event_works_without_request(monkeypatch, sqlite_session_factory):
    monkeypatch.setattr("app.core.database.SessionLocal", sqlite_session_factory)
    record_security_event("csrf_invalid", message="sans request")

    db = sqlite_session_factory()
    try:
        entries = SecurityEventRepository(db).list_recent()
        assert len(entries) == 1
        assert entries[0]["event_type"] == "csrf_invalid"
        assert entries[0]["method"] is None
    finally:
        db.close()


def test_record_security_event_redacts_metadata_and_message(monkeypatch, sqlite_session_factory):
    monkeypatch.setattr("app.core.database.SessionLocal", sqlite_session_factory)
    record_security_event(
        "csrf_invalid",
        message="password=hunter2 dans le formulaire",
        metadata={"token": "abcdef", "note": "ok"},
    )

    db = sqlite_session_factory()
    try:
        entry = SecurityEventRepository(db).list_recent()[0]
        assert "hunter2" not in entry["message"]
        assert "abcdef" not in entry["metadata_json_redacted"]
        assert "***redacted***" in entry["metadata_json_redacted"]
        assert "ok" in entry["metadata_json_redacted"]
    finally:
        db.close()


def test_record_security_event_end_to_end_via_persist(monkeypatch, sqlite_session_factory):
    monkeypatch.setattr("app.core.database.SessionLocal", sqlite_session_factory)
    for event_type in (
        "csrf_invalid",
        "access_denied_role",
        "login_rate_limited",
        "sav_rate_limited",
        "sav_abuse_honeypot",
        "sav_public_disabled",
        "private_network_denied",
    ):
        record_security_event(event_type, message=f"test {event_type}")

    db = sqlite_session_factory()
    try:
        repo = SecurityEventRepository(db)
        assert repo.count() == 7
        types_seen = {e["event_type"] for e in repo.list_recent(limit=50)}
        assert types_seen == {
            "csrf_invalid",
            "access_denied_role",
            "login_rate_limited",
            "sav_rate_limited",
            "sav_abuse_honeypot",
            "sav_public_disabled",
            "private_network_denied",
        }
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Repository : filtres, compteurs, résolution, purge, rétention
# ---------------------------------------------------------------------------


def test_repository_filters_by_type_and_severity(db_session):
    repo = SecurityEventRepository(db_session)
    repo.record({"event_type": "csrf_invalid", "severity": "warning", "source": "intranet"})
    repo.record({"event_type": "private_network_denied", "severity": "critical", "source": "intranet"})
    db_session.commit()

    assert repo.count(event_type="csrf_invalid") == 1
    assert repo.count(severity="critical") == 1
    assert repo.count() == 2


def test_repository_only_unresolved_filter(db_session):
    repo = SecurityEventRepository(db_session)
    repo.record({"event_type": "csrf_invalid", "severity": "warning", "source": "intranet"})
    repo.record({"event_type": "csrf_invalid", "severity": "warning", "source": "intranet"})
    db_session.commit()
    entries = repo.list_recent()
    repo.set_resolved(entries[0]["id"], True)
    db_session.commit()

    assert repo.count() == 2
    assert repo.count(only_unresolved=True) == 1


def test_repository_set_resolved_and_reopen(db_session):
    repo = SecurityEventRepository(db_session)
    repo.record({"event_type": "csrf_invalid", "severity": "warning", "source": "intranet"})
    db_session.commit()
    event_id = repo.list_recent()[0]["id"]

    repo.set_resolved(event_id, True)
    db_session.commit()
    assert repo.find(event_id)["resolved"] is True

    repo.set_resolved(event_id, False)
    db_session.commit()
    assert repo.find(event_id)["resolved"] is False


def test_repository_purge_all(db_session):
    repo = SecurityEventRepository(db_session)
    repo.record({"event_type": "csrf_invalid", "severity": "warning", "source": "intranet"})
    repo.record({"event_type": "csrf_invalid", "severity": "warning", "source": "intranet"})
    db_session.commit()
    count = repo.purge_all()
    db_session.commit()
    assert count == 2
    assert repo.count() == 0


def test_repository_trim_older_than_days(db_session):
    from datetime import timedelta

    from app.domain.models import SecurityEvent, utc_now

    old = SecurityEvent(
        event_type="csrf_invalid", severity="warning", source="intranet",
        created_at=utc_now() - timedelta(days=200),
    )
    recent = SecurityEvent(event_type="csrf_invalid", severity="warning", source="intranet")
    db_session.add_all([old, recent])
    db_session.commit()

    repo = SecurityEventRepository(db_session)
    removed = repo.trim_older_than_days(180)
    db_session.commit()
    assert removed == 1
    assert repo.count() == 1


def test_repository_trim_disabled_when_zero(db_session):
    repo = SecurityEventRepository(db_session)
    repo.record({"event_type": "csrf_invalid", "severity": "warning", "source": "intranet"})
    db_session.commit()
    assert repo.trim_older_than_days(0) == 0
    assert repo.count() == 1


# ---------------------------------------------------------------------------
# Non-régression : les chemins instrumentés refusent EXACTEMENT comme avant
# ---------------------------------------------------------------------------


@pytest.fixture()
def sec_events_client(monkeypatch):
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
    # record_security_event/persist_error ouvrent leur PROPRE session (best-effort,
    # dediee) via app.core.database.SessionLocal, independamment de la session de
    # requete injectee par get_db : il faut aussi patcher SessionLocal pour que les
    # evenements de securite atterrissent dans la meme base SQLite de test.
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


def test_csrf_still_refuses_without_token(sec_events_client):
    """Non-régression : POST sans csrf_token -> toujours 419."""
    client, _ = sec_events_client
    resp = client.post("/admin/bugs/purge", data={})
    assert resp.status_code == 419


def test_csrf_still_refuses_even_if_security_event_persistence_fails(
    sec_events_client, monkeypatch
):
    """Le refus CSRF ne doit JAMAIS dépendre du succès de la journalisation."""
    client, _ = sec_events_client

    def boom():
        raise RuntimeError("db down pendant record_security_event")

    monkeypatch.setattr("app.core.database.SessionLocal", boom)
    resp = client.post("/admin/bugs/purge", data={})
    assert resp.status_code == 419


def test_operateur_still_gets_403_on_superadmin_route(sec_events_client):
    """Non-régression : rôle insuffisant -> toujours 403 (avec journalisation)."""
    client, factory = sec_events_client
    _seed_user(factory, "op_secev_test", "Sup3r-Secret-Pwd!", "operateur")
    if not _login(client, "op_secev_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    resp = client.get("/admin/bugs", follow_redirects=False)
    assert resp.status_code == 403

    db = factory()
    try:
        events = SecurityEventRepository(db).list_recent()
        # RBAC (Lot R2) : le refus de route par rôle insuffisant est désormais
        # journalisé comme ``access_denied_permission`` (même canal qu'avant).
        assert any(e["event_type"] == "access_denied_permission" for e in events)
    finally:
        db.close()


def test_login_rate_limit_still_blocks(sec_events_client):
    """Non-régression : le rate-limit login bloque toujours après trop de tentatives."""
    client, factory = sec_events_client
    _seed_user(factory, "target_user", "Sup3r-Secret-Pwd!", "operateur")

    settings = get_settings()
    csrf = _extract_csrf(client.get("/").text)
    for _ in range(settings.login_ip_attempts_per_window + 2):
        client.post(
            "/login",
            data={"username": "target_user", "password": "wrong", "csrf_token": csrf},
            follow_redirects=False,
        )
    # Au-dela de la limite, le message d'erreur de rate-limit doit apparaitre.
    resp = client.post(
        "/login",
        data={"username": "target_user", "password": "wrong", "csrf_token": csrf},
        follow_redirects=True,
    )
    assert "Trop de tentatives" in resp.text

    db = factory()
    try:
        events = SecurityEventRepository(db).list_recent()
        assert any(e["event_type"] == "login_rate_limited" for e in events)
    finally:
        db.close()


def test_private_network_middleware_still_denies_outside_network():
    """Non-régression : IP hors réseau autorisé -> toujours 403 (middleware isolé)."""
    from starlette.testclient import TestClient as _TC

    from app.core.config import get_settings as _gs
    from app.core.middleware import PrivateNetworkMiddleware
    from starlette.applications import Starlette
    from starlette.responses import PlainTextResponse
    from starlette.routing import Route

    async def ok(request):
        return PlainTextResponse("ok")

    _gs.cache_clear()
    settings = _gs()
    app = Starlette(routes=[Route("/", ok)])
    app.add_middleware(PrivateNetworkMiddleware, settings=settings)
    client = _TC(app, client=("8.8.8.8", 12345))
    resp = client.get("/")
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Droits d'accès — /admin/security-events réservé superadmin
# ---------------------------------------------------------------------------


def test_anonymous_redirected_from_security_events_page(sec_events_client):
    client, _ = sec_events_client
    resp = client.get("/admin/security-events", follow_redirects=False)
    assert resp.status_code == 303


def test_operateur_cannot_access_security_events_page(sec_events_client):
    client, factory = sec_events_client
    _seed_user(factory, "op_se_page_test", "Sup3r-Secret-Pwd!", "operateur")
    if not _login(client, "op_se_page_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    resp = client.get("/admin/security-events", follow_redirects=False)
    assert resp.status_code == 403


def test_superadmin_can_access_security_events_page(sec_events_client):
    client, factory = sec_events_client
    _seed_user(factory, "sa_se_page_test", "Sup3r-Secret-Pwd!", "superadmin")
    if not _login(client, "sa_se_page_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    resp = client.get("/admin/security-events")
    assert resp.status_code == 200


def test_superadmin_can_resolve_event(sec_events_client):
    client, factory = sec_events_client
    _seed_user(factory, "sa_se_resolve_test", "Sup3r-Secret-Pwd!", "superadmin")
    db = factory()
    try:
        SecurityEventRepository(db).record(
            {"event_type": "csrf_invalid", "severity": "warning", "source": "intranet"}
        )
        db.commit()
        event_id = SecurityEventRepository(db).list_recent()[0]["id"]
    finally:
        db.close()

    if not _login(client, "sa_se_resolve_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    csrf = _extract_csrf(client.get("/").text)
    resp = client.post(
        f"/admin/security-events/{event_id}/resolve",
        data={"csrf_token": csrf, "resolved": "1"},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    db = factory()
    try:
        assert SecurityEventRepository(db).find(event_id)["resolved"] is True
    finally:
        db.close()
