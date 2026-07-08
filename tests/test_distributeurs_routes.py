"""Routes réglages Distributeurs SAV (v2.60.0) : CRUD + correspondance.

Vérifie le rendu du template et le câblage des formulaires (création
distributeur, correspondance client → distributeur, suppression).

TestClient SANS lifespan (override SQLite), comme test_delivery_notes.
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


def _seed_admin(factory, username="dist_admin", password="Sup3r-Secret-Pwd!"):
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
    response = client.post("/api/mobile/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text


def _csrf(client):
    page = client.get("/settings/distributeurs")
    assert page.status_code == 200, page.text
    return page, re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)


def test_page_renders_empty(client, factory):
    username, password = _seed_admin(factory)
    _login(client, username, password)
    page, _ = _csrf(client)
    assert "Distributeurs" in page.text
    assert "Correspondance" in page.text


def test_create_distributeur_then_map_client(client, factory):
    username, password = _seed_admin(factory)
    _login(client, username, password)

    _, token = _csrf(client)
    resp = client.post(
        "/settings/distributeurs",
        data={
            "csrf_token": token,
            "action": "create",
            "nom": "TopBox",
            "email_sav": "sav@topbox.example",
            "actif": "1",
        },
        follow_redirects=False,
    )
    assert resp.status_code in (302, 303), resp.text

    page = client.get("/settings/distributeurs")
    assert "TopBox" in page.text
    assert "sav@topbox.example" in page.text

    from app.domain.models import Distributeur

    db = factory()
    try:
        dist = db.query(Distributeur).filter(Distributeur.nom == "TopBox").one()
        dist_id = dist.id
    finally:
        db.close()

    _, token = _csrf(client)
    resp = client.post(
        "/settings/distributeurs/mapping",
        data={
            "csrf_token": token,
            "action": "set",
            "client": "  ACME  Corp ",
            "distributeur_id": str(dist_id),
        },
        follow_redirects=False,
    )
    assert resp.status_code in (302, 303), resp.text

    from app.domain.repositories import DistributeurRepository

    db = factory()
    try:
        resolved = DistributeurRepository(db).resolve_for_client("acme corp")
        assert resolved is not None
        assert resolved.email_sav == "sav@topbox.example"
    finally:
        db.close()


def test_invalid_email_is_rejected(client, factory):
    username, password = _seed_admin(factory)
    _login(client, username, password)

    _, token = _csrf(client)
    client.post(
        "/settings/distributeurs",
        data={"csrf_token": token, "action": "create", "nom": "Bad", "email_sav": "pas-un-email"},
        follow_redirects=False,
    )

    from app.domain.models import Distributeur

    db = factory()
    try:
        assert db.query(Distributeur).count() == 0
    finally:
        db.close()
