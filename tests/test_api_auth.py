"""Tests d'integration de l'authentification API (login / logout / session).

Utilise un TestClient branche sur SQLite (voir conftest.py). On verifie le
flux de connexion mobile, le rejet des identifiants invalides et la protection
de l'endpoint de session.
"""

from __future__ import annotations


def _seed_user(session_factory, username="alice", password="Sup3r-Secret-Pwd!", role="admin"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = session_factory()
    try:
        user = User(username=username, password_hash=hash_password(password), role=role)
        db.add(user)
        db.commit()
        return username, password
    finally:
        db.close()


def test_login_rejects_missing_credentials(client):
    response = client.post("/api/mobile/login", json={})
    assert response.status_code == 400


def test_login_rejects_unknown_user(client):
    response = client.post(
        "/api/mobile/login", json={"username": "ghost", "password": "whatever"}
    )
    assert response.status_code == 401


def test_login_success_returns_session_payload(client, sqlite_session_factory):
    username, password = _seed_user(sqlite_session_factory, username="login_ok")

    response = client.post(
        "/api/mobile/login", json={"username": username, "password": password}
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["user"]["username"] == username
    assert payload["user"]["role"] == "admin"
    assert payload["csrf_token"]


def test_login_rejects_wrong_password(client, sqlite_session_factory):
    username, _ = _seed_user(sqlite_session_factory, username="login_bad")

    response = client.post(
        "/api/mobile/login", json={"username": username, "password": "wrong-password"}
    )
    assert response.status_code == 401


def test_me_requires_authentication(client):
    response = client.get("/api/mobile/me")
    assert response.status_code == 401


def test_login_then_me_and_logout_flow(client, sqlite_session_factory):
    username, password = _seed_user(sqlite_session_factory, username="login_flow")

    login = client.post(
        "/api/mobile/login", json={"username": username, "password": password}
    )
    assert login.status_code == 200

    me = client.get("/api/mobile/me")
    assert me.status_code == 200
    assert me.json()["user"]["username"] == username

    logout = client.post("/api/mobile/logout")
    assert logout.status_code == 200
    assert logout.json()["logged_out"] is True

    assert client.get("/api/mobile/me").status_code == 401
