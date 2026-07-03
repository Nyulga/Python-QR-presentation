"""Tests du contrat ``GET /api/mobile/resolve-token`` (LOT 4, jeton opaque QR).

L'APK scanne une étiquette ``/p/<token>`` puis résout le jeton en numéro de série
via cet endpoint authentifié. Ces tests figent le contrat audité au Lot A :
- 400 si le jeton est mal formé ;
- 404 si le jeton est inconnu ou pointe un produit en corbeille ;
- 200 + ``serial`` si le jeton est valide et le produit actif.
"""

from __future__ import annotations

import importlib
from datetime import datetime, timezone

import pytest


@pytest.fixture()
def mobile_client(test_env, sqlite_session_factory):
    """Client API sans lifespan pour rester sur SQLite (cf. test_mobile_logistique)."""
    from starlette.testclient import TestClient

    from app.core.database import get_db

    main = importlib.import_module("app.main")

    def override_get_db():
        db = sqlite_session_factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    client = TestClient(main.app, client=("127.0.0.1", 50000))
    try:
        yield client
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        client.close()


def _login(client, session_factory, username="mobile_token", password="Sup3r-Secret-Pwd!"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = session_factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role="operateur"))
        db.commit()
    finally:
        db.close()
    response = client.post("/api/mobile/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return response.json()["csrf_token"]


def _seed_product(session_factory, *, serial, token=None, deleted=False):
    from app.domain.models import Product

    db = session_factory()
    try:
        product = Product(
            serial=serial,
            produit="Module test",
            statut="Produit fabriqué",
            emplacement="Stock",
            public_token=token,
            deleted_at=datetime.now(timezone.utc) if deleted else None,
        )
        db.add(product)
        db.commit()
    finally:
        db.close()


def test_resolve_token_requires_auth(mobile_client):
    """Sans session, l'endpoint renvoie 401 (contrat SCAN_ROLES)."""
    response = mobile_client.get("/api/mobile/resolve-token", params={"token": "abcdefgh12345"})
    assert response.status_code == 401


def test_resolve_token_invalid_format(mobile_client, sqlite_session_factory):
    """Un jeton trop court / hors charset renvoie 400 'Jeton invalide.'."""
    _login(mobile_client, sqlite_session_factory)
    response = mobile_client.get("/api/mobile/resolve-token", params={"token": "bad!"})
    assert response.status_code == 400
    assert response.json()["error"] == "Jeton invalide."


def test_resolve_token_unknown(mobile_client, sqlite_session_factory):
    """Un jeton bien formé mais absent renvoie 404 'Jeton inconnu.'."""
    _login(mobile_client, sqlite_session_factory)
    response = mobile_client.get(
        "/api/mobile/resolve-token", params={"token": "absent0token01"}
    )
    assert response.status_code == 404
    assert response.json()["error"] == "Jeton inconnu."


def test_resolve_token_trashed_product(mobile_client, sqlite_session_factory):
    """Un produit en corbeille n'est jamais résolu (404)."""
    _login(mobile_client, sqlite_session_factory)
    _seed_product(
        sqlite_session_factory, serial="TRASH0001", token="trashed0token1", deleted=True
    )
    response = mobile_client.get(
        "/api/mobile/resolve-token", params={"token": "trashed0token1"}
    )
    assert response.status_code == 404
    assert response.json()["error"] == "Jeton inconnu."


def test_resolve_token_success(mobile_client, sqlite_session_factory):
    """Jeton valide + produit actif → 200 avec le numéro de série."""
    _login(mobile_client, sqlite_session_factory)
    _seed_product(sqlite_session_factory, serial="AA0002", token="validtoken0002")
    response = mobile_client.get(
        "/api/mobile/resolve-token", params={"token": "validtoken0002"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["serial"] == "AA0002"
    assert "csrf_token" in body
