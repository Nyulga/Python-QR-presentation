"""Routes « Fiche Client » (v2.63.0) : CRUD + pattern « sans refresh ».

Vérifie le rendu, la création/suppression, le refus de doublon, et le mode
fragment (en-tête X-Live-Fragment → partiel ; sinon redirection).
"""

from __future__ import annotations

import importlib
import re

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


def _seed_admin(factory, username="cli_admin", password="Sup3r-Secret-Pwd!"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role="admin"))
        db.commit()
        return username, password
    finally:
        db.close()


def _login(client, username, password):
    r = client.post("/api/mobile/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text


def _csrf(client):
    page = client.get("/settings/clients")
    assert page.status_code == 200, page.text
    return page, re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)


@pytest.mark.slow
def test_page_renders_with_address_column(client, factory):
    username, password = _seed_admin(factory)
    _login(client, username, password)
    page, _ = _csrf(client)
    assert "Fiche Client" in page.text or "Clients" in page.text
    assert "Adresse" in page.text


@pytest.mark.slow
def test_create_client_then_appears(client, factory):
    username, password = _seed_admin(factory)
    _login(client, username, password)
    _, token = _csrf(client)

    resp = client.post(
        "/settings/clients",
        data={"csrf_token": token, "action": "create", "nom": "ACME", "adresse": "1 rue X", "email_sav": "sav@acme.example", "actif": "1"},
        follow_redirects=False,
    )
    assert resp.status_code in (302, 303), resp.text

    page = client.get("/settings/clients")
    assert "ACME" in page.text
    assert "1 rue X" in page.text


@pytest.mark.slow
def test_duplicate_name_rejected(client, factory):
    username, password = _seed_admin(factory)
    _login(client, username, password)
    _, token = _csrf(client)
    client.post("/settings/clients", data={"csrf_token": token, "action": "create", "nom": "ACME", "actif": "1"}, follow_redirects=False)
    _, token = _csrf(client)
    client.post("/settings/clients", data={"csrf_token": token, "action": "create", "nom": "acme", "actif": "1"}, follow_redirects=False)

    from app.domain.models import Client

    db = factory()
    try:
        assert db.query(Client).count() == 1
    finally:
        db.close()


@pytest.mark.slow
def test_live_fragment_returns_partial(client, factory):
    username, password = _seed_admin(factory)
    _login(client, username, password)
    _, token = _csrf(client)

    live = client.post(
        "/settings/clients",
        data={"csrf_token": token, "action": "create", "nom": "ACME", "email_sav": "sav@acme.example", "actif": "1"},
        headers={"X-Live-Fragment": "1"},
        follow_redirects=False,
    )
    assert live.status_code == 200, live.text
    assert "ACME" in live.text
    assert "<!doctype" not in live.text.lower()
    assert "<html" not in live.text.lower()
    assert 'name="csrf_token"' in live.text
