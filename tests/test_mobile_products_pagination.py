"""Contrat de pagination CURSEUR de ``/api/mobile/products`` (durcissement C4).

Fige les invariants figés avec Codex (docs/api/MOBILE_API_1_2.md) :
- réponse LEGACY par défaut (compat APK 1.1.2 : ni ``has_more`` ni ``next_cursor``) ;
- pagination OPT-IN : curseur opaque stable, page bornée, ``has_more`` juste sur
  la dernière page, aucune ligne sautée/dupliquée ;
- changement de filtre entre deux pages → 400 ``cursor_invalid``.

Harnais SQLite sans lifespan (cf. test_mobile_workflows).
"""

from __future__ import annotations

import importlib

import pytest


@pytest.fixture(autouse=True)
def _fresh_login_guard(monkeypatch):
    from app.core.login_rate_guard import LoginRateGuard

    api_auth = importlib.import_module("app.api.routes.auth")
    monkeypatch.setattr(
        api_auth, "_login_guard", LoginRateGuard(ip_max=1000, user_max=1000, window_seconds=300)
    )


@pytest.fixture()
def mobile_client(test_env, sqlite_session_factory):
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
        yield client, sqlite_session_factory
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        client.close()


def _login(client, factory, username="pager", password="Sup3r-Secret-Pwd!", role="operateur"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role=role))
        db.commit()
    finally:
        db.close()
    response = client.post("/api/mobile/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return response.json()


def _seed_products(factory, count, prefix="PG"):
    from app.domain.models import Product

    db = factory()
    try:
        for i in range(1, count + 1):
            db.add(Product(serial=f"{prefix}{i:04d}", produit="Module", statut="Stock", emplacement="Stock"))
        db.commit()
    finally:
        db.close()


def test_login_advertises_pagination_capability(mobile_client):
    client, factory = mobile_client
    payload = _login(client, factory)
    assert "products.cursor_pagination" in payload["api_capabilities"]


def test_products_legacy_response_by_default(mobile_client):
    """Sans paramètre de pagination : réponse legacy (aucun champ curseur)."""
    client, factory = mobile_client
    _login(client, factory)
    _seed_products(factory, 3)
    payload = client.get("/api/mobile/products").json()
    assert "products" in payload and len(payload["products"]) == 3
    assert "has_more" not in payload
    assert "next_cursor" not in payload


def test_products_cursor_paginates_without_gap_or_overlap(mobile_client):
    """Curseur stable : toutes les lignes vues une seule fois, ordre id desc."""
    client, factory = mobile_client
    _login(client, factory)
    _seed_products(factory, 5)

    seen: list[str] = []
    cursor = ""
    pages = 0
    while True:
        params = {"limit": 2}
        if cursor:
            params["cursor"] = cursor
        payload = client.get("/api/mobile/products", params=params).json()
        assert len(payload["products"]) <= 2  # page bornée
        seen.extend(p["serial"] for p in payload["products"])
        pages += 1
        if not payload["has_more"]:
            assert payload["next_cursor"] is None
            break
        cursor = payload["next_cursor"]
        assert cursor
        assert pages < 10  # garde-fou anti-boucle

    assert pages == 3  # 2 + 2 + 1
    assert seen == [f"PG{i:04d}" for i in range(5, 0, -1)]  # id desc, aucune répétition
    assert len(set(seen)) == 5


def test_products_last_page_has_more_false(mobile_client):
    client, factory = mobile_client
    _login(client, factory)
    _seed_products(factory, 2)
    payload = client.get("/api/mobile/products", params={"paginated": 1}).json()
    assert payload["has_more"] is False
    assert payload["next_cursor"] is None
    assert len(payload["products"]) == 2


def test_products_page_size_is_server_bounded(mobile_client):
    """Un ``limit`` > plafond serveur est ramené au plafond (page bornée)."""
    client, factory = mobile_client
    _login(client, factory)
    _seed_products(factory, 3)
    payload = client.get("/api/mobile/products", params={"limit": 9999}).json()
    assert payload["page_size"] == 50  # mobile_products_page_size, jamais 9999


def test_cursor_invalidated_by_filter_change(mobile_client):
    """Un curseur émis sous un filtre puis rejoué sous un autre → 400 cursor_invalid."""
    client, factory = mobile_client
    _login(client, factory)
    _seed_products(factory, 5)

    first = client.get("/api/mobile/products", params={"limit": 2}).json()
    cursor = first["next_cursor"]
    assert cursor

    # Même curseur mais un filtre de recherche différent → l'empreinte ne matche plus.
    response = client.get("/api/mobile/products", params={"cursor": cursor, "search": "autre"})
    assert response.status_code == 400
    body = response.json()
    assert body["error_code"] == "cursor_invalid"


def test_cursor_tampered_is_rejected(mobile_client):
    """Un curseur falsifié (signature cassée) → 400 cursor_invalid."""
    client, factory = mobile_client
    _login(client, factory)
    _seed_products(factory, 2)
    response = client.get("/api/mobile/products", params={"cursor": "n. imp0rte.quoi"})
    assert response.status_code == 400
    assert response.json()["error_code"] == "cursor_invalid"
