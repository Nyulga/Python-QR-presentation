"""Tests d'integration du rate-limit de connexion (web + mobile).

Les routes accedent a ``_login_guard`` par son nom dans le namespace du module
au moment de l'appel — monkeypatch remplace donc effectivement le guard entre
les tests, sans impacter les autres tests de la suite.
"""

from __future__ import annotations

import importlib
import re

import pytest

from app.core.login_rate_guard import LoginRateGuard


# ─── Fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture()
def tight_guard(monkeypatch) -> LoginRateGuard:
    """Guard a seuils reduits (ip_max=5, user_max=3) pour les tests rapides."""
    guard = LoginRateGuard(ip_max=5, user_max=3, window_seconds=300)
    api_auth = importlib.import_module("app.api.routes.auth")
    web_auth = importlib.import_module("app.web.routes.auth")
    monkeypatch.setattr(api_auth, "_login_guard", guard)
    monkeypatch.setattr(web_auth, "_login_guard", guard)
    return guard


def _seed_user(session_factory, username="toto", password="Correct-Pwd-42!"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = session_factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role="operateur"))
        db.commit()
        return username, password
    finally:
        db.close()


def _csrf_token(client) -> str:
    """Etablit un token CSRF en session via GET / et le renvoie."""
    resp = client.get("/")
    m = re.search(r'name="csrf_token"\s+value="([^"]+)"', resp.text)
    assert m, "Token CSRF introuvable dans la page d'accueil"
    return m.group(1)


def _login_form(client, username: str, password: str, csrf: str) -> object:
    return client.post(
        "/login",
        data={
            "username": username,
            "password": password,
            "csrf_token": csrf,
            "redirect": "/admin",
            "failure_redirect": "/",
        },
        follow_redirects=False,
    )


# ─── Mobile login ─────────────────────────────────────────────────────────────

class TestMobileLoginRateLimit:
    def test_correct_credentials_pass_before_limit(self, client, sqlite_session_factory, tight_guard):
        username, password = _seed_user(sqlite_session_factory)
        resp = client.post("/api/mobile/login", json={"username": username, "password": password})
        assert resp.status_code == 200

    def test_blocked_after_user_max_failures(self, client, tight_guard):
        for _ in range(3):
            client.post("/api/mobile/login", json={"username": "victim", "password": "wrong"})
        resp = client.post("/api/mobile/login", json={"username": "victim", "password": "wrong"})
        assert resp.status_code == 429

    def test_spray_blocked_by_ip_limit(self, client, tight_guard):
        """ip_max=5 : apres 5 tentatives multi-comptes depuis la meme IP → 429."""
        for i in range(5):
            client.post("/api/mobile/login", json={"username": f"user{i}", "password": "x"})
        resp = client.post("/api/mobile/login", json={"username": "user99", "password": "x"})
        assert resp.status_code == 429

    def test_response_identical_unknown_and_wrong_password(self, client, tight_guard):
        """Timing homogene : inconnu et mauvais mdp renvoient tous deux 401."""
        r1 = client.post("/api/mobile/login", json={"username": "nobody", "password": "x"})
        r2 = client.post("/api/mobile/login", json={"username": "nobody", "password": "wrong"})
        assert r1.status_code == r2.status_code == 401

    def test_rate_limit_error_key(self, client, tight_guard):
        """Le 429 porte le message d'erreur dans la clé 'error'."""
        for _ in range(3):
            client.post("/api/mobile/login", json={"username": "toto", "password": "bad"})
        resp = client.post("/api/mobile/login", json={"username": "toto", "password": "bad"})
        assert resp.status_code == 429
        assert "Trop de tentatives" in resp.json().get("error", "")


# ─── Web login ────────────────────────────────────────────────────────────────

class TestWebLoginRateLimit:
    @pytest.mark.slow
    def test_web_blocked_after_user_max_failures(self, client, tight_guard):
        csrf = _csrf_token(client)
        for _ in range(3):
            _login_form(client, "webvictim", "bad", csrf)
        resp = _login_form(client, "webvictim", "bad", csrf)
        assert resp.status_code == 303

    @pytest.mark.slow
    def test_web_spray_blocked_by_ip_limit(self, client, tight_guard):
        csrf = _csrf_token(client)
        for i in range(5):
            _login_form(client, f"webuser{i}", "bad", csrf)
        resp = _login_form(client, "webuser99", "bad", csrf)
        assert resp.status_code == 303
