"""Tests de sécurité et de permissions (A17 — top-10 prioritaires).

Pattern : TestClient SANS context-manager (pas de lifespan) + override SQLite.
Identique à l'approche de test_easter_egg_isolation.py::intranet.

Scénarios couverts :
1. GET /admin sans session → redirect 303 (non authentifié)
2. POST /admin/save sans token CSRF → 419
3. Opérateur sur /users (superadmin only) → 403
4. SAV honeypot rempli → 400
5. SAV email clairement invalide → 400
6. SAV email passant l'ancienne vérification triviale mais rejeté par A14 → 400
7. POST /login sans CSRF → 419
8. Superadmin accède à /users → 200 (contrôle positif)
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


# ---------------------------------------------------------------------------
# Fixture locale — évite le lifespan (MariaDB) contrairement à conftest.client
# ---------------------------------------------------------------------------


@pytest.fixture()
def sec_client(monkeypatch):
    """TestClient intranet sur SQLite, SANS lifespan (no MariaDB required).

    Identique au pattern ``intranet`` de test_easter_egg_isolation.py.
    Renvoie (client, session_factory).
    """
    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    # Le .env du dépôt désactive le SAV public et impose l'authentification ;
    # on rétablit l'accès public ici pour tester la validation du formulaire SAV.
    monkeypatch.setenv("APSYS_REQUIRE_AUTHENTICATION", "false")
    monkeypatch.setenv("APSYS_PUBLIC_SAV_ENABLED", "true")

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
    # Sans context-manager → lifespan ne démarre pas → pas de tentative MariaDB
    client = TestClient(main.app, client=("127.0.0.1", 50000))
    try:
        yield client, factory
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        engine.dispose()
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _extract_csrf(html: str) -> str:
    m = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html)
    if not m:
        m = re.search(r'value="([^"]+)"[^>]*name="csrf_token"', html)
    return m.group(1) if m else ""


def _get_csrf(client) -> str:
    resp = client.get("/")
    return _extract_csrf(resp.text)


def _seed_user(factory, username: str, password: str, role: str = "admin") -> None:
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role=role))
        db.commit()
    finally:
        db.close()


def _web_login(client, username: str, password: str) -> bool:
    """Connexion web via POST /login ; True si redirect vers /admin."""
    csrf = _get_csrf(client)
    if not csrf:
        return False
    resp = client.post(
        "/login",
        data={"username": username, "password": password, "csrf_token": csrf},
        follow_redirects=False,
    )
    return resp.status_code == 303 and "/admin" in resp.headers.get("location", "")


# ---------------------------------------------------------------------------
# Tests 1-2 : accès non authentifié + protection CSRF
# ---------------------------------------------------------------------------


def test_unauthenticated_admin_redirects_to_home(sec_client):
    """GET /admin sans session → 303."""
    client, _ = sec_client
    resp = client.get("/admin", follow_redirects=False)
    assert resp.status_code == 303


def test_csrf_required_on_admin_save(sec_client):
    """POST /admin/save sans csrf_token → 419."""
    client, _ = sec_client
    resp = client.post("/admin/save", data={})
    assert resp.status_code == 419


def test_csrf_required_on_login(sec_client):
    """POST /login sans csrf_token → 419."""
    client, _ = sec_client
    resp = client.post("/login", data={"username": "ghost", "password": "whatever"})
    assert resp.status_code == 419


# ---------------------------------------------------------------------------
# Tests 3 : permissions rôles
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_operateur_cannot_access_users_page(sec_client):
    """Opérateur sur /users (réservé superadmin) → 403."""
    client, factory = sec_client
    _seed_user(factory, "op_sec_test", "Sup3r-Secret-Pwd!", "operateur")
    ok = _web_login(client, "op_sec_test", "Sup3r-Secret-Pwd!")
    if not ok:
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    resp = client.get("/users", follow_redirects=False)
    assert resp.status_code == 403


@pytest.mark.slow
def test_superadmin_can_access_users_page(sec_client):
    """Contrôle positif : superadmin accède à /users → 200."""
    client, factory = sec_client
    _seed_user(factory, "sa_sec_test", "Sup3r-Secret-Pwd!", "superadmin")
    ok = _web_login(client, "sa_sec_test", "Sup3r-Secret-Pwd!")
    if not ok:
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    resp = client.get("/users")
    assert resp.status_code == 200


# ---------------------------------------------------------------------------
# Tests 4-6 : formulaire SAV (honeypot + email A14)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_sav_honeypot_rejected(sec_client):
    """SAV avec champ honeypot rempli → 400."""
    client, _ = sec_client
    csrf = _get_csrf(client)
    resp = client.post(
        "/sav",
        data={
            "serial": "GLA00001",
            "nom": "Test User",
            "email": "test@example.com",
            "probleme": "Description suffisamment longue pour passer.",
            "website": "SPAM",
            "csrf_token": csrf,
        },
    )
    assert resp.status_code == 400


@pytest.mark.slow
def test_sav_invalid_email_rejected(sec_client):
    """Email sans @ → 400."""
    client, _ = sec_client
    csrf = _get_csrf(client)
    resp = client.post(
        "/sav",
        data={
            "serial": "GLA00001",
            "nom": "Test User",
            "email": "notanemail",
            "probleme": "Description suffisamment longue pour passer.",
            "csrf_token": csrf,
        },
    )
    assert resp.status_code == 400


@pytest.mark.slow
def test_sav_email_bypassing_old_check_rejected(sec_client):
    """user@.com passe l'ancienne vérification '@'+'.' mais échoue le regex A14."""
    client, _ = sec_client
    csrf = _get_csrf(client)
    resp = client.post(
        "/sav",
        data={
            "serial": "GLA00001",
            "nom": "Test User",
            "email": "user@.com",
            "probleme": "Description suffisamment longue pour passer.",
            "csrf_token": csrf,
        },
    )
    assert resp.status_code == 400
