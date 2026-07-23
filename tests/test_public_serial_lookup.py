"""Recherche publique série + code de vérification (lot R1) — app publique.

Contrat de ``POST /lookup/verify`` (``app.public_main``) : succès → 303 vers
``/p/{token}`` ; échec (code faux / série inconnue / fiche non publiée) → MÊME
rendu générique ; rate-limit → 429 ; honeypot / CSRF → pas de redirection ;
interrupteur OFF → 404 + formulaire absent ; routes 410 anti-énumération
intactes.

Le miroir n'est pas configuré dans l'environnement de test : la résolution
``read_public_token_by_serial`` est monkeypatchée (même convention que
``test_public_app_cutover``). La vérification HMAC du code, elle, est RÉELLE
(dérivée du pepper de test).
"""

from __future__ import annotations

import importlib
import re

import pytest
from starlette.testclient import TestClient

from app.core.config import get_settings
from app.core.rate_limit import RateLimiter
from app.domain.services.public_code import derive_verification_code

PEPPER = "route-test-pepper-value"
SERIAL = "AA0042"
TOKEN = "Xk7Qm2Lp9Rt4"


def _code(serial: str = SERIAL) -> str:
    return derive_verification_code(serial, PEPPER)


@pytest.fixture()
def public_client(monkeypatch):
    """App publique avec la recherche série+code ACTIVE (pepper + flag on)."""
    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    monkeypatch.setenv("APSYS_PUBLIC_CODE_PEPPER", PEPPER)
    monkeypatch.setenv("APSYS_PUBLIC_SERIAL_LOOKUP_ENABLED", "true")

    public_main = importlib.import_module("app.public_main")
    # Miroir non configuré en test : on résout la série → jeton par monkeypatch.
    # Par défaut la fiche EXISTE (renvoie un jeton) ; les tests d'échec de
    # résolution le repointent sur None.
    monkeypatch.setattr(
        public_main, "read_public_token_by_serial", lambda serial: TOKEN if serial == SERIAL else None
    )
    with TestClient(public_main.app, client=("127.0.0.1", 50000)) as client:
        yield public_main, client
    get_settings.cache_clear()


def _get_csrf(client: TestClient) -> str:
    page = client.get("/")
    assert page.status_code == 200, page.text
    match = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
    assert match, "jeton CSRF absent du formulaire de recherche"
    return match.group(1)


def _post(client: TestClient, *, serial: str, code: str, csrf: str, website: str = ""):
    return client.post(
        "/lookup/verify",
        data={"csrf_token": csrf, "serial": serial, "code": code, "website": website},
        follow_redirects=False,
    )


# --- Formulaire présent quand actif -----------------------------------------


def test_home_affiche_le_formulaire_quand_actif(public_client):
    _, client = public_client
    page = client.get("/")
    assert page.status_code == 200
    assert 'action="/lookup/verify"' in page.text
    assert 'name="serial"' in page.text
    assert 'name="code"' in page.text
    # Encart d'aide « le code est sur l'étiquette ».
    assert "tiquette" in page.text


# --- Succès -----------------------------------------------------------------


def test_succes_redirige_303_vers_fiche_token(public_client):
    _, client = public_client
    csrf = _get_csrf(client)
    resp = _post(client, serial=SERIAL, code=_code(), csrf=csrf)
    assert resp.status_code == 303
    assert resp.headers["location"] == f"/p/{TOKEN}"


def test_succes_insensible_casse_espaces(public_client):
    _, client = public_client
    csrf = _get_csrf(client)
    resp = _post(client, serial=f"  {SERIAL.lower()} ", code=_code().lower(), csrf=csrf)
    assert resp.status_code == 303
    assert resp.headers["location"] == f"/p/{TOKEN}"


# --- Échecs : message générique UNIQUE (aucune confirmation d'existence) -----


def test_trois_echecs_donnent_le_meme_rendu_generique(public_client):
    """Code faux / série inconnue / fiche non publiée → réponses IDENTIQUES."""
    public_main, client = public_client
    csrf = _get_csrf(client)

    # 1) Bonne série, MAUVAIS code (miroir jamais interrogé — HMAC échoue avant).
    wrong_code = client.post(
        "/lookup/verify",
        data={"csrf_token": csrf, "serial": SERIAL, "code": "ZZZZZZ", "website": ""},
        follow_redirects=False,
    )

    # 2) Série INCONNUE mais code correct pour cette série : le miroir renvoie None.
    unknown_serial = "ZZ9999"
    unknown = client.post(
        "/lookup/verify",
        data={
            "csrf_token": csrf,
            "serial": unknown_serial,
            "code": _code(unknown_serial),
            "website": "",
        },
        follow_redirects=False,
    )

    # 3) Fiche NON PUBLIÉE : série + code corrects mais résolution miroir → None.
    unpublished_serial = "CC0003"
    unpublished = client.post(
        "/lookup/verify",
        data={
            "csrf_token": csrf,
            "serial": unpublished_serial,
            "code": _code(unpublished_serial),
            "website": "",
        },
        follow_redirects=False,
    )

    assert wrong_code.status_code == unknown.status_code == unpublished.status_code == 200
    assert wrong_code.text == unknown.text == unpublished.text
    assert "non reconnus" in wrong_code.text
    # Aucune redirection ne fuite.
    for resp in (wrong_code, unknown, unpublished):
        assert "location" not in {k.lower() for k in resp.headers}


def test_code_faux_ne_touche_pas_le_miroir(public_client, monkeypatch):
    """Vérif HMAC AVANT toute requête miroir : code faux → lecteur jamais appelé."""
    public_main, client = public_client
    called = {"n": 0}

    def _spy(serial):
        called["n"] += 1
        return TOKEN

    monkeypatch.setattr(public_main, "read_public_token_by_serial", _spy)
    csrf = _get_csrf(client)
    resp = _post(client, serial=SERIAL, code="ZZZZZZ", csrf=csrf)
    assert resp.status_code == 200
    assert called["n"] == 0  # aucun accès miroir sur code faux


# --- Rate-limit -------------------------------------------------------------


def test_rate_limit_renvoie_429(public_client, monkeypatch):
    public_main, client = public_client
    # Limiteur qui refuse TOUT (max_attempts=0) → 429 dès la 1re tentative.
    monkeypatch.setattr(public_main, "serial_lookup_limiter", RateLimiter(0, 60))
    csrf_page = client.get("/")  # pose le cookie CSRF
    match = re.search(r'name="csrf_token" value="([^"]+)"', csrf_page.text)
    resp = _post(client, serial=SERIAL, code=_code(), csrf=match.group(1))
    assert resp.status_code == 429


# --- Honeypot ---------------------------------------------------------------


def test_honeypot_rempli_ne_redirige_pas(public_client):
    _, client = public_client
    csrf = _get_csrf(client)
    resp = _post(client, serial=SERIAL, code=_code(), csrf=csrf, website="http://spam")
    assert resp.status_code == 200
    assert "location" not in {k.lower() for k in resp.headers}


# --- CSRF -------------------------------------------------------------------


def test_csrf_invalide_ne_redirige_pas(public_client):
    _, client = public_client
    _get_csrf(client)  # pose le cookie
    resp = _post(client, serial=SERIAL, code=_code(), csrf="mauvais-jeton")
    assert resp.status_code == 400
    assert "location" not in {k.lower() for k in resp.headers}
    # Message de protocole distinct du message générique de recherche.
    assert "expir" in resp.text.lower()


# --- Interrupteur OFF -------------------------------------------------------


def test_flag_off_route_404_et_formulaire_absent(public_client, monkeypatch):
    public_main, client = public_client
    csrf = _get_csrf(client)
    # On coupe la fonctionnalité (pepper toujours là, flag OFF) : get_settings()
    # est relu à chaque requête → la bascule prend effet immédiatement.
    monkeypatch.setenv("APSYS_PUBLIC_SERIAL_LOOKUP_ENABLED", "false")
    get_settings.cache_clear()

    resp = _post(client, serial=SERIAL, code=_code(), csrf=csrf)
    assert resp.status_code == 404

    home = client.get("/")
    assert home.status_code == 200
    assert 'action="/lookup/verify"' not in home.text
    assert 'name="serial"' not in home.text


def test_pepper_absent_desactive(monkeypatch):
    """Sans pepper (flag on), la fonctionnalité est inactive : 404 + form absent."""
    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    monkeypatch.delenv("APSYS_PUBLIC_CODE_PEPPER", raising=False)
    monkeypatch.setenv("APSYS_PUBLIC_SERIAL_LOOKUP_ENABLED", "true")
    public_main = importlib.import_module("app.public_main")
    with TestClient(public_main.app, client=("127.0.0.1", 50001)) as client:
        home = client.get("/")
        assert 'action="/lookup/verify"' not in home.text
        resp = client.post(
            "/lookup/verify",
            data={"csrf_token": "x", "serial": SERIAL, "code": "ABCDEF"},
            follow_redirects=False,
        )
        assert resp.status_code == 404
    get_settings.cache_clear()


# --- Routes 410 anti-énumération inchangées ---------------------------------


def test_routes_410_legacy_intactes(public_client):
    _, client = public_client
    assert client.get("/product", params={"sn": SERIAL}, follow_redirects=False).status_code == 410
    assert client.get("/", params={"sn": SERIAL}, follow_redirects=False).status_code == 410
    assert client.get("/lookup", params={"sn": SERIAL}, follow_redirects=False).status_code == 410
