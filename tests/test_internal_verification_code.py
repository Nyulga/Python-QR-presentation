"""Fiche produit interne : code de vérification (recherche publique, lot R1).

Un salarié consultant la fiche interne voit le « Code de vérification (recherche
publique) » calculé à la volée (pour le communiquer au client). Rien n'est
affiché si le pepper n'est pas configuré (jamais de code vide/factice). Le code
n'apparaît QUE sur la fiche interne — jamais sur la fiche publique (gardé par le
fait que ``verification_code`` n'est passé qu'au rendu connecté).

Login réel (Argon2) → tests marqués ``slow`` (hors boucle de dev rapide).
"""

from __future__ import annotations

import importlib

import pytest
from starlette.testclient import TestClient

from app.core.config import get_settings
from app.domain.services.public_code import derive_verification_code

PEPPER = "internal-fiche-pepper"
SERIAL = "AA0042"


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


def _seed_admin_and_product(factory, username="fiche_admin", password="Sup3r-Secret-Pwd!"):
    from app.core.security import hash_password
    from app.domain.models import Product, User

    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role="admin"))
        db.add(Product(serial=SERIAL, produit="Muza", statut="Stock"))
        db.commit()
        return username, password
    finally:
        db.close()


def _login(client, username, password):
    resp = client.post("/api/mobile/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text


@pytest.mark.slow
def test_fiche_interne_affiche_le_code(client, factory, monkeypatch):
    username, password = _seed_admin_and_product(factory)
    _login(client, username, password)

    monkeypatch.setenv("APSYS_PUBLIC_CODE_PEPPER", PEPPER)
    monkeypatch.setenv("APSYS_PUBLIC_SERIAL_LOOKUP_ENABLED", "true")
    get_settings.cache_clear()

    page = client.get("/product", params={"sn": SERIAL})
    assert page.status_code == 200, page.text
    expected = derive_verification_code(SERIAL, PEPPER)
    assert expected and expected in page.text
    assert "Code de v" in page.text  # libellé « Code de vérification… »


@pytest.mark.slow
def test_fiche_interne_sans_pepper_pas_de_code(client, factory, monkeypatch):
    username, password = _seed_admin_and_product(factory)
    _login(client, username, password)

    monkeypatch.delenv("APSYS_PUBLIC_CODE_PEPPER", raising=False)
    get_settings.cache_clear()

    page = client.get("/product", params={"sn": SERIAL})
    assert page.status_code == 200, page.text
    assert "Code de vérification (recherche publique)" not in page.text


@pytest.mark.slow
def test_fiche_interne_flag_off_pas_de_code(client, factory, monkeypatch):
    username, password = _seed_admin_and_product(factory)
    _login(client, username, password)

    # Pepper présent MAIS interrupteur coupé → pas de code (débranchable).
    monkeypatch.setenv("APSYS_PUBLIC_CODE_PEPPER", PEPPER)
    monkeypatch.setenv("APSYS_PUBLIC_SERIAL_LOOKUP_ENABLED", "false")
    get_settings.cache_clear()

    page = client.get("/product", params={"sn": SERIAL})
    assert page.status_code == 200, page.text
    assert "Code de vérification (recherche publique)" not in page.text
