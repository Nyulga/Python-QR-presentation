"""HSTS par surface (durcissement P1-1) — ``SecurityHeadersMiddleware`` ne doit
plus dépendre du ``is_https`` global ambigu, mais de ``app_is_https``
(surface intranet) ou ``public_is_https`` (surface publique), indépendamment
l'un de l'autre. Constat confirmé de l'audit : avec
``APSYS_APP_BASE_URL=http://…`` + ``APSYS_PUBLIC_BASE_URL=https://…``, HSTS
s'appliquait à tort à l'intranet HTTP.
"""

from __future__ import annotations

from types import SimpleNamespace

from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from app.core.middleware import SecurityHeadersMiddleware


def _settings(**overrides) -> SimpleNamespace:
    base = dict(
        enable_hsts=True,
        is_production=True,
        app_is_https=True,
        public_is_https=True,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


async def _ok(request):
    return PlainTextResponse("ok")


def _client(settings, surface: str) -> TestClient:
    app = Starlette(routes=[Route("/", _ok)])
    app.add_middleware(SecurityHeadersMiddleware, settings=settings, surface=surface)
    return TestClient(app)


def test_intranet_https_gets_hsts():
    client = _client(_settings(app_is_https=True), surface="intranet")
    assert "Strict-Transport-Security" in client.get("/").headers


def test_intranet_http_no_hsts_even_if_public_https():
    # Le cas du constat : intranet HTTP ne doit PAS hériter du HTTPS public.
    client = _client(_settings(app_is_https=False, public_is_https=True), surface="intranet")
    assert "Strict-Transport-Security" not in client.get("/").headers


def test_public_https_gets_hsts_even_if_intranet_http():
    client = _client(_settings(app_is_https=False, public_is_https=True), surface="public")
    assert "Strict-Transport-Security" in client.get("/").headers


def test_public_http_no_hsts():
    client = _client(_settings(app_is_https=True, public_is_https=False), surface="public")
    assert "Strict-Transport-Security" not in client.get("/").headers


def test_default_surface_is_intranet():
    app = Starlette(routes=[Route("/", _ok)])
    app.add_middleware(SecurityHeadersMiddleware, settings=_settings(app_is_https=False))
    client = TestClient(app)
    assert "Strict-Transport-Security" not in client.get("/").headers
