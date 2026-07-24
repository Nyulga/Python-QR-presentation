"""Recherche publique par n° de série SEUL (refonte v1.31.0) — app publique.

Contrat de ``POST /lookup`` (``app.public_main``) : succès (série publiée) →
303 vers ``/p/{token}`` ; échec (série inconnue / fiche non publiée) → MÊME
rendu générique ; rate-limit → 429 ; honeypot / CSRF → pas de redirection ;
interrupteur OFF → 404 + formulaire absent ; correspondance EXACTE seule (aucun
préfixe accepté) ; anciennes URL ``?sn=`` → redirection/404 générique.

Le miroir n'est pas configuré dans l'environnement de test : la résolution
``read_public_token_by_serial`` est monkeypatchée (même convention que
``test_public_app_cutover``). Plus aucun code de vérification / pepper.
"""

from __future__ import annotations

import importlib
import re

import pytest
from starlette.testclient import TestClient

from app.core.config import get_settings
from app.core.rate_limit import RateLimiter

SERIAL = "AA0042"
TOKEN = "Xk7Qm2Lp9Rt4"


@pytest.fixture()
def public_client(monkeypatch):
    """App publique avec la recherche par série ACTIVE (flag on, plus de pepper)."""
    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    monkeypatch.setenv("APSYS_PUBLIC_SERIAL_LOOKUP_ENABLED", "true")

    public_main = importlib.import_module("app.public_main")
    # Le limiteur est un global de module (partagé entre tests) : on le remet à
    # neuf, permissif, pour que chaque test parte d'un compteur propre. Les tests
    # de rate-limit le repointent explicitement sur RateLimiter(0, 60).
    monkeypatch.setattr(public_main, "serial_lookup_limiter", RateLimiter(10_000, 60))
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


def _post(client: TestClient, *, serial: str, csrf: str, website: str = ""):
    return client.post(
        "/lookup",
        data={"csrf_token": csrf, "serial": serial, "website": website},
        follow_redirects=False,
    )


# --- Formulaire présent quand actif -----------------------------------------


def test_home_affiche_le_formulaire_quand_actif(public_client):
    _, client = public_client
    page = client.get("/")
    assert page.status_code == 200
    assert 'action="/lookup"' in page.text
    assert 'name="serial"' in page.text
    # Le champ « code » a disparu.
    assert 'name="code"' not in page.text
    # Encart d'aide « le numéro est sur l'étiquette / la plaque ».
    assert "tiquette" in page.text


# --- Succès -----------------------------------------------------------------


def test_succes_redirige_303_vers_fiche_token(public_client):
    _, client = public_client
    csrf = _get_csrf(client)
    resp = _post(client, serial=SERIAL, csrf=csrf)
    assert resp.status_code == 303
    assert resp.headers["location"] == f"/p/{TOKEN}"


def test_succes_insensible_casse_espaces(public_client):
    _, client = public_client
    csrf = _get_csrf(client)
    resp = _post(client, serial=f"  {SERIAL.lower()} ", csrf=csrf)
    assert resp.status_code == 303
    assert resp.headers["location"] == f"/p/{TOKEN}"


# --- Échecs : message générique UNIQUE (aucune confirmation d'existence) -----


def test_deux_echecs_donnent_le_meme_rendu_generique(public_client):
    """Série inconnue / fiche non publiée → réponses IDENTIQUES (miroir → None)."""
    _, client = public_client
    csrf = _get_csrf(client)

    # 1) Série INCONNUE : le miroir renvoie None.
    unknown = _post(client, serial="ZZ9999", csrf=csrf)
    # 2) Fiche NON PUBLIÉE : même issue côté résolution miroir (None).
    unpublished = _post(client, serial="CC0003", csrf=csrf)

    assert unknown.status_code == unpublished.status_code == 200
    assert unknown.text == unpublished.text
    assert "non reconnu" in unknown.text
    for resp in (unknown, unpublished):
        assert "location" not in {k.lower() for k in resp.headers}


def test_correspondance_exacte_seule_pas_de_prefixe(public_client):
    """Un PRÉFIXE d'une série existante ne matche pas (aucune recherche partielle)."""
    _, client = public_client
    csrf = _get_csrf(client)
    # "AA00" est un préfixe de "AA0042" : la résolution exacte échoue → générique.
    resp = _post(client, serial="AA00", csrf=csrf)
    assert resp.status_code == 200
    assert "location" not in {k.lower() for k in resp.headers}
    assert "non reconnu" in resp.text


# --- Rate-limit -------------------------------------------------------------


def test_rate_limit_renvoie_429(public_client, monkeypatch):
    public_main, client = public_client
    # Limiteur qui refuse TOUT (max_attempts=0) → 429 dès la 1re tentative.
    monkeypatch.setattr(public_main, "serial_lookup_limiter", RateLimiter(0, 60))
    csrf_page = client.get("/")  # pose le cookie CSRF
    match = re.search(r'name="csrf_token" value="([^"]+)"', csrf_page.text)
    resp = _post(client, serial=SERIAL, csrf=match.group(1))
    assert resp.status_code == 429


# --- Honeypot ---------------------------------------------------------------


def test_honeypot_rempli_ne_redirige_pas(public_client):
    _, client = public_client
    csrf = _get_csrf(client)
    resp = _post(client, serial=SERIAL, csrf=csrf, website="http://spam")
    assert resp.status_code == 200
    assert "location" not in {k.lower() for k in resp.headers}


# --- CSRF -------------------------------------------------------------------


def test_csrf_invalide_ne_redirige_pas(public_client):
    _, client = public_client
    _get_csrf(client)  # pose le cookie
    resp = _post(client, serial=SERIAL, csrf="mauvais-jeton")
    assert resp.status_code == 400
    assert "location" not in {k.lower() for k in resp.headers}
    # Message de protocole distinct du message générique de recherche.
    assert "expir" in resp.text.lower()


# --- Interrupteur OFF -------------------------------------------------------


def test_flag_off_route_404_et_formulaire_absent(public_client, monkeypatch):
    public_main, client = public_client
    csrf = _get_csrf(client)
    # On coupe la fonctionnalité (flag OFF) : get_settings() est relu à chaque
    # requête → la bascule prend effet immédiatement.
    monkeypatch.setenv("APSYS_PUBLIC_SERIAL_LOOKUP_ENABLED", "false")
    get_settings.cache_clear()

    resp = _post(client, serial=SERIAL, csrf=csrf)
    assert resp.status_code == 404

    home = client.get("/")
    assert home.status_code == 200
    assert 'action="/lookup"' not in home.text
    assert 'name="serial"' not in home.text


# --- Rétrocompat : anciennes URL ?sn= ---------------------------------------


def test_anciennes_urls_sn_redirigent_303_vers_token(public_client):
    """Chaque ancienne route ?sn= (série publiée) → 303 vers /p/{token}."""
    _, client = public_client
    for path in ("/", "/product", "/lookup", "/bundle"):
        resp = client.get(path, params={"sn": SERIAL}, follow_redirects=False)
        assert resp.status_code == 303, path
        assert resp.headers["location"] == f"/p/{TOKEN}", path


def test_anciennes_urls_sn_inconnue_404_generique(public_client):
    """Série inconnue via ?sn= → 404 générique (même corps partout, pas de 410)."""
    _, client = public_client
    corps = set()
    for path in ("/product", "/lookup", "/bundle"):
        resp = client.get(path, params={"sn": "ZZ9999"}, follow_redirects=False)
        assert resp.status_code == 404, path
        corps.add(resp.text)
    assert len(corps) == 1  # corps identique quel que soit le chemin


def test_ancienne_url_sn_rate_limitee(public_client, monkeypatch):
    """Les redirections ?sn= passent par le MÊME rate-limit que la recherche."""
    public_main, client = public_client
    monkeypatch.setattr(public_main, "serial_lookup_limiter", RateLimiter(0, 60))
    resp = client.get("/product", params={"sn": SERIAL}, follow_redirects=False)
    assert resp.status_code == 429


def test_anciennes_urls_sn_404_generique_si_flag_off(public_client, monkeypatch):
    """Flag OFF → anciennes URL ?sn= en 404 générique (surface d'énumération coupée)."""
    _, client = public_client
    monkeypatch.setenv("APSYS_PUBLIC_SERIAL_LOOKUP_ENABLED", "false")
    get_settings.cache_clear()
    resp = client.get("/product", params={"sn": SERIAL}, follow_redirects=False)
    assert resp.status_code == 404


def test_pepper_env_absent_sans_effet(monkeypatch):
    """Plus aucune dépendance au pepper : sans APSYS_PUBLIC_CODE_PEPPER, la
    recherche reste ACTIVE (flag on) — formulaire présent, POST fonctionnel."""
    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    monkeypatch.delenv("APSYS_PUBLIC_CODE_PEPPER", raising=False)
    monkeypatch.setenv("APSYS_PUBLIC_SERIAL_LOOKUP_ENABLED", "true")
    public_main = importlib.import_module("app.public_main")
    monkeypatch.setattr(
        public_main, "read_public_token_by_serial", lambda serial: TOKEN if serial == SERIAL else None
    )
    with TestClient(public_main.app, client=("127.0.0.1", 50001)) as client:
        home = client.get("/")
        assert 'action="/lookup"' in home.text
        match = re.search(r'name="csrf_token" value="([^"]+)"', home.text)
        resp = client.post(
            "/lookup",
            data={"csrf_token": match.group(1), "serial": SERIAL},
            follow_redirects=False,
        )
        assert resp.status_code == 303
        assert resp.headers["location"] == f"/p/{TOKEN}"
    get_settings.cache_clear()
