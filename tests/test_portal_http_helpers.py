"""Helpers HTTP du portail (``app/portal_web/http.py``) — cookies, CSRF, empreintes.

Tests PURS (aucun serveur, aucune base) : ``Settings`` et ``starlette.responses.Response``
sont instanciés directement. Comble un angle mort réel : tous les tests HTTP des
Lots 3-5 tournent avec ``settings.is_production == False`` (aucun test ne posait
``APSYS_ENV=production``) — la branche ``__Host-`` / ``Secure=True`` (arbitrage
A1) n'avait donc JAMAIS été exercée avant ce fichier.
"""

from __future__ import annotations

from starlette.responses import Response

from app.core.config import Settings
from app.portal_web.http import (
    csrf_cookie_name,
    csrf_cookie_value,
    double_submit_ok,
    session_cookie_name,
    session_csrf_ok,
    session_csrf_token,
    set_csrf_cookie,
    set_session_cookie,
)


def _settings(**overrides) -> Settings:
    return Settings(secret_key="x" * 32, _env_file=None, **overrides)


class _FakeCookies(dict):
    """Mini-substitut de ``request.cookies`` (juste un dict) pour ``csrf_cookie_value``."""


class _FakeRequest:
    def __init__(self, cookies: dict[str, str] | None = None) -> None:
        self.cookies = cookies or {}


# ---------------------------------------------------------------------------
# Noms de cookies selon l'environnement (arbitrage A1)
# ---------------------------------------------------------------------------


def test_session_cookie_name_dev_vs_prod():
    assert session_cookie_name(_settings(env="development")) == "apsys-portal"
    assert session_cookie_name(_settings(env="production")) == "__Host-apsys-portal"


def test_csrf_cookie_name_dev_vs_prod():
    assert csrf_cookie_name(_settings(env="development")) == "apsys-portal-csrf"
    assert csrf_cookie_name(_settings(env="production")) == "__Host-apsys-portal-csrf"


def _set_cookie_header(response: Response) -> str:
    """Concatène tous les en-têtes Set-Cookie (starlette peut en poser plusieurs)."""
    return " | ".join(v for k, v in response.raw_headers if k == b"set-cookie" for v in [v.decode()])


def test_set_session_cookie_dev_pas_secure_pas_host_prefix():
    response = Response()
    set_session_cookie(response, _settings(env="development"), "token-clair")
    header = _set_cookie_header(response)
    assert "apsys-portal=token-clair" in header
    assert "__Host-" not in header
    assert "Secure" not in header
    assert "HttpOnly" in header
    assert "samesite=lax" in header.lower()
    assert "Max-Age=28800" in header  # settings.portal_session_absolute_seconds par défaut


def test_set_session_cookie_prod_secure_et_host_prefix():
    """Angle mort comblé : la branche production n'était testée nulle part."""
    response = Response()
    set_session_cookie(response, _settings(env="production"), "token-clair")
    header = _set_cookie_header(response)
    assert "__Host-apsys-portal=token-clair" in header
    assert "Secure" in header
    assert "HttpOnly" in header
    assert "Path=/" in header
    # Le préfixe __Host- EXIGE l'absence de Domain (spec navigateurs) : aucun
    # attribut Domain= ne doit être posé, en dev comme en prod.
    assert "Domain=" not in header


def test_set_csrf_cookie_prod_prefixe_et_secure():
    response = Response()
    set_csrf_cookie(response, _settings(env="production"), "csrf-value")
    header = _set_cookie_header(response)
    assert "__Host-apsys-portal-csrf=csrf-value" in header
    assert "Secure" in header


# ---------------------------------------------------------------------------
# Cookie CSRF anonyme (double-soumission, connexion)
# ---------------------------------------------------------------------------


def test_csrf_cookie_value_genere_si_absent_ou_trop_court():
    settings = _settings(env="development")
    value, must_set = csrf_cookie_value(_FakeRequest({}), settings)
    assert must_set is True
    assert len(value) >= 32

    short = _FakeRequest({"apsys-portal-csrf": "trop-court"})
    value2, must_set2 = csrf_cookie_value(short, settings)
    assert must_set2 is True
    assert value2 != "trop-court"


def test_csrf_cookie_value_reutilise_une_valeur_plausible():
    settings = _settings(env="development")
    existing = "a" * 43  # longueur type secrets.token_urlsafe(32)
    value, must_set = csrf_cookie_value(_FakeRequest({"apsys-portal-csrf": existing}), settings)
    assert must_set is False
    assert value == existing


def test_double_submit_ok():
    token = "b" * 43
    assert double_submit_ok(token, token) is True
    assert double_submit_ok(token, "c" * 43) is False
    assert double_submit_ok(token, "") is False
    assert double_submit_ok("", token) is False
    assert double_submit_ok("trop-court", "trop-court") is False  # < 32 caractères


# ---------------------------------------------------------------------------
# Jeton CSRF lié à la session (formulaires post-connexion)
# ---------------------------------------------------------------------------


def test_session_csrf_token_deterministe_et_lie_a_la_session():
    secret = "pepper-secret-0123456789"
    token_a = session_csrf_token(secret, "session-token-A")
    token_b = session_csrf_token(secret, "session-token-B")
    assert token_a == session_csrf_token(secret, "session-token-A")  # déterministe
    assert token_a != token_b  # lié à LA session, pas réutilisable entre sessions
    assert len(token_a) == 64  # SHA-256 hex


def test_session_csrf_token_depend_du_secret_applicatif():
    assert session_csrf_token("secret-1", "session-token") != session_csrf_token(
        "secret-2", "session-token"
    )


def test_session_csrf_ok_accepte_le_bon_jeton_refuse_le_reste():
    secret = "pepper-secret-0123456789"
    valid = session_csrf_token(secret, "session-token")
    assert session_csrf_ok(secret, "session-token", valid) is True
    assert session_csrf_ok(secret, "session-token", "n-importe-quoi") is False
    assert session_csrf_ok(secret, "", valid) is False  # pas de session -> refus
    assert session_csrf_ok(secret, "session-token", "") is False  # pas de jeton soumis -> refus
    # Le jeton d'UNE AUTRE session ne vaut rien ici (non transférable).
    other_valid = session_csrf_token(secret, "autre-session-token")
    assert session_csrf_ok(secret, "session-token", other_valid) is False
