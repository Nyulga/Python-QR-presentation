"""Facturation des produits (#4, v2.66.0).

Vérifie : (1) l'expédition recopie le n° de commande sur le produit ;
(2) la vue Facturation liste/filtre par n° de commande et ordre de fabrication ;
(3) l'action en masse « Marquer facturé » pose le statut indépendant + la date,
sans toucher au statut/emplacement physique.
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


def _seed_admin(factory):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username="fact_admin", password_hash=hash_password("Sup3r-Secret-Pwd!"), role="admin"))
        db.commit()
    finally:
        db.close()


def _add_product(factory, serial, *, produit="Prod", of=None, order=None):
    from app.domain.models import Product

    db = factory()
    try:
        db.add(Product(serial=serial, produit=produit, statut="Produit fabriqué",
                       ordre_fabrication=of, order_number=order))
        db.commit()
    finally:
        db.close()


def _login(client):
    r = client.post("/api/mobile/login", json={"username": "fact_admin", "password": "Sup3r-Secret-Pwd!"})
    assert r.status_code == 200, r.text


def test_ship_stamps_order_number(factory):
    """L'expédition recopie le n° de commande sur les produits (ship + order_number)."""
    from app.domain.models import Product, User
    from app.domain.repositories import ProductRepository

    _seed_admin(factory)
    _add_product(factory, "SN-SHIP-1")
    db = factory()
    try:
        user = db.query(User).first()
        n = ProductRepository(db).ship(["SN-SHIP-1"], user, order_number="CMD-2026-001")
        db.commit()
        assert n == 1
        p = db.query(Product).filter_by(serial="SN-SHIP-1").one()
        assert p.order_number == "CMD-2026-001"
        assert p.emplacement == "Client"  # statut physique posé
        assert p.facture is False  # facturation indépendante, pas touchée
    finally:
        db.close()


@pytest.mark.slow
def test_facturation_view_lists_and_filters(client, factory):
    _seed_admin(factory)
    _add_product(factory, "SN-A", of="OF-1", order="CMD-1")
    _add_product(factory, "SN-B", of="OF-2", order="CMD-2")
    _login(client)

    # Sans filtre : les 2 produits avec n° de commande apparaissent.
    page = client.get("/facturation")
    assert page.status_code == 200
    assert "SN-A" in page.text and "SN-B" in page.text

    # Filtre par n° de commande.
    page = client.get("/facturation?order_number=CMD-1")
    assert "SN-A" in page.text and "SN-B" not in page.text

    # Filtre par ordre de fabrication.
    page = client.get("/facturation?ordre_fabrication=OF-2")
    assert "SN-B" in page.text and "SN-A" not in page.text


@pytest.mark.slow
def test_mark_invoiced_bulk(client, factory):
    from app.domain.models import Product

    _seed_admin(factory)
    _add_product(factory, "SN-A", of="OF-1", order="CMD-1")
    _login(client)

    page = client.get("/facturation")
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)

    resp = client.post(
        "/facturation/mark",
        data={"csrf_token": token, "serial[]": ["SN-A"], "facture": "1", "order_number": "CMD-1"},
        follow_redirects=False,
    )
    assert resp.status_code in (302, 303), resp.text

    db = factory()
    try:
        p = db.query(Product).filter_by(serial="SN-A").one()
        assert p.facture is True
        assert p.date_facturation  # date posée
        assert p.statut == "Produit fabriqué"  # statut physique intact
    finally:
        db.close()

    # Annulation.
    resp = client.post(
        "/facturation/mark",
        data={"csrf_token": token, "serial[]": ["SN-A"], "facture": "0"},
        follow_redirects=False,
    )
    assert resp.status_code in (302, 303)
    db = factory()
    try:
        p = db.query(Product).filter_by(serial="SN-A").one()
        assert p.facture is False
        assert p.date_facturation is None
    finally:
        db.close()
