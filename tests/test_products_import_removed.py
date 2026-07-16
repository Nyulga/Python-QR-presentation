"""Retrait de l'import CSV produit côté web (Lot 4D mission import/export).

L'onglet Produits n'a plus d'import : les routes `/products/import` (GET+POST)
sont retirées, ainsi que le bouton de la liste, l'entrée de raccourci et le
mapping de redirection PHP historique. `ProductImportService`/`save_scan_item`
et `CsvParser` restent intacts (utilisés par l'API mobile — hors périmètre,
zéro fichier `app/api/` modifié).
"""

from __future__ import annotations

import importlib

import pytest
from starlette.testclient import TestClient

from app.core.config import get_settings


@pytest.fixture()
def factory(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")

    from app.domain.models import Base

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    engine.dispose()
    get_settings.cache_clear()


@pytest.fixture()
def client(factory):
    from app.core.database import get_db

    main = importlib.import_module("app.main")

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(main.app, client=("127.0.0.1", 50000))
    finally:
        main.app.dependency_overrides.pop(get_db, None)


def _seed_user(factory, username="adm", role="admin", password="Sup3r-Secret-Pwd!"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role=role))
        db.commit()
        return username, password
    finally:
        db.close()


def _login(client, username, password):
    r = client.post("/api/mobile/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text


def test_get_products_import_is_404(client, factory):
    username, password = _seed_user(factory)
    _login(client, username, password)
    assert client.get("/products/import").status_code == 404


def test_post_products_import_is_404(client, factory):
    """Même un superadmin (ex-rôle autorisé) reçoit un 404 propre — route absente."""
    username, password = _seed_user(factory, role="superadmin")
    _login(client, username, password)
    assert client.post("/products/import").status_code == 404


def test_products_list_has_no_import_button(client, factory):
    username, password = _seed_user(factory)
    _login(client, username, password)
    page = client.get("/products")
    assert page.status_code == 200
    assert "/products/import" not in page.text
    assert "Importer CSV" not in page.text


def test_legacy_php_redirect_falls_back_gracefully(client, factory):
    """L'ancien raccourci PHP ?r=products/import ne pointe plus nulle part → accueil."""
    username, password = _seed_user(factory)
    _login(client, username, password)
    resp = client.get("/index.php?r=products/import", follow_redirects=False)
    assert resp.status_code == 308
    assert resp.headers["location"].rstrip("/") in ("", "http://testserver")


def test_shortcut_key_no_longer_registered():
    from app.domain.shortcuts import SHORTCUT_REGISTRY, is_allowed

    assert "products.import" not in SHORTCUT_REGISTRY
    assert is_allowed("products.import", "superadmin") is False


def test_persisted_shortcut_preference_silently_drops_removed_key():
    """Une préférence persistée pointant sur la clé retirée disparaît sans erreur."""
    from app.domain.shortcuts import resolve_preferences

    raw = [{"key": "products.import", "label": "", "visible": True}]
    resolved = resolve_preferences(raw, "admin")
    assert resolved == []  # filtré silencieusement, pas d'exception


def test_csv_parser_and_import_service_still_used_by_mobile_api():
    """CsvParser / ProductImportService / importer_produits restent (API mobile)."""
    from app.api.routes import product as api_product

    assert hasattr(api_product, "importer_produits")
    assert hasattr(api_product, "ProductImportService")
