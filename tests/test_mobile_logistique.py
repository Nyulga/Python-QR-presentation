"""Tests de parite entre logistique web et logistique mobile."""

from __future__ import annotations

import importlib

import pytest


@pytest.fixture()
def mobile_client(test_env, sqlite_session_factory):
    """Client API sans lifespan pour rester sur SQLite et eviter MariaDB locale."""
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


def _seed_user(session_factory, username="mobile_logi", password="Sup3r-Secret-Pwd!", role="admin"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = session_factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role=role))
        db.commit()
        return username, password
    finally:
        db.close()


def _login(client, session_factory):
    username, password = _seed_user(session_factory)
    response = client.post("/api/mobile/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return response.json()["csrf_token"]


def _seed_stock_product(session_factory, serial="GLA-LOG-001", client="Client A"):
    from app.domain.models import Product

    db = session_factory()
    try:
        product = Product(
            serial=serial,
            produit="Module logistique",
            statut="Produit fabriqué",
            emplacement="Stock",
            client=client,
            date_fab="2026-06-01",
            ordre_fabrication="OF-LOG",
        )
        db.add(product)
        db.commit()
        return product.id
    finally:
        db.close()


def _seed_logistique_field(session_factory, label="Bon livraison"):
    from app.domain.models import ProductCustomField

    db = session_factory()
    try:
        field = ProductCustomField(
            field_key=label.lower().replace(" ", "_"),
            label=label,
            field_type="text",
            entry_stage="logistique",
            is_active=True,
            show_in_table=True,
        )
        db.add(field)
        db.commit()
        return field.id
    finally:
        db.close()


def _seed_custom_value(session_factory, product_id: int, field_id: int, value="BL-42"):
    from app.domain.models import ProductCustomFieldValue

    db = session_factory()
    try:
        db.add(ProductCustomFieldValue(product_id=product_id, field_id=field_id, value=value))
        db.commit()
    finally:
        db.close()


def test_mobile_logistique_context_exposes_displayed_fields(mobile_client, sqlite_session_factory):
    from app.domain.models import ProductCustomField

    csrf = _login(mobile_client, sqlite_session_factory)
    _seed_stock_product(sqlite_session_factory, serial="GLA-CTX-001")
    _seed_logistique_field(sqlite_session_factory, label="Bon livraison")

    db = sqlite_session_factory()
    try:
        db.add(
            ProductCustomField(
                field_key="client_duplicate",
                label="Client",
                field_type="text",
                entry_stage="logistique",
                is_active=True,
                show_in_table=True,
            )
        )
        db.commit()
    finally:
        db.close()

    response = mobile_client.get("/api/mobile/logistique/context", params={"sns": "GLA-CTX-001"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["csrf_token"] == csrf
    assert [field["label"] for field in payload["logistique_fields"]] == ["Bon livraison"]
    assert any(field["key"] == "client" for field in payload["logistique_system_fields"])
    assert payload["products"][0]["serial"] == "GLA-CTX-001"


def test_mobile_ship_applies_submitted_system_client(mobile_client, sqlite_session_factory):
    csrf = _login(mobile_client, sqlite_session_factory)
    _seed_stock_product(sqlite_session_factory, serial="GLA-SHIP-001", client="")

    response = mobile_client.post(
        "/api/mobile/ship",
        json={
            "csrf_token": csrf,
            "serials": ["GLA-SHIP-001"],
            "order_number": "CMD-001",
            "system_fields": {"client": "Client Mobile"},
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["shipped"] == 1

    from app.domain.models import Product

    db = sqlite_session_factory()
    try:
        product = db.query(Product).filter_by(serial="GLA-SHIP-001").one()
        assert product.client == "Client Mobile"
        assert product.emplacement == "Client"
        assert product.statut == "Expédié"
    finally:
        db.close()


def test_mobile_bundle_requires_all_logistique_fields_and_ships(mobile_client, sqlite_session_factory):
    csrf = _login(mobile_client, sqlite_session_factory)
    first_id = _seed_stock_product(sqlite_session_factory, serial="GLA-BDL-001", client="Client A")
    second_id = _seed_stock_product(sqlite_session_factory, serial="GLA-BDL-002", client="Client A")
    field_id = _seed_logistique_field(sqlite_session_factory, label="Bon livraison")

    blocked = mobile_client.post(
        "/api/mobile/bundle/create",
        json={
            "csrf_token": csrf,
            "serials": ["GLA-BDL-001", "GLA-BDL-002"],
            "order_number": "CMD-BDL",
        },
    )

    assert blocked.status_code == 200
    blocked_payload = blocked.json()
    assert blocked_payload["status"] == "error"
    assert "Bon livraison" in blocked_payload["message"]

    _seed_custom_value(sqlite_session_factory, first_id, field_id)
    _seed_custom_value(sqlite_session_factory, second_id, field_id)

    created = mobile_client.post(
        "/api/mobile/bundle/create",
        json={
            "csrf_token": blocked_payload["csrf_token"],
            "serials": ["GLA-BDL-001", "GLA-BDL-002"],
            "order_number": "CMD-BDL",
        },
    )

    assert created.status_code == 200
    payload = created.json()
    assert payload["status"] == "ok"
    assert payload["count"] == 2
    assert payload["shipped"] == 2

    from app.domain.models import Bundle, Product

    db = sqlite_session_factory()
    try:
        assert db.query(Bundle).count() == 1
        rows = db.query(Product).filter(Product.serial.in_(["GLA-BDL-001", "GLA-BDL-002"])).all()
        assert {row.emplacement for row in rows} == {"Client"}
        assert {row.statut for row in rows} == {"Expédié"}
    finally:
        db.close()


def test_mobile_logistique_context_exposes_subensemble_specific_fields(
    mobile_client, sqlite_session_factory
):
    """Le contexte logistique expose les champs spécifiques (étape logistique) du
    sous-ensemble, par serial — ce que l'APK affichera pour la saisie « par lot »."""
    from app.domain.models import Category, Product, ProductCustomField

    _login(mobile_client, sqlite_session_factory)
    db = sqlite_session_factory()
    try:
        category = Category(nom="Caisson Muza")
        db.add(category)
        db.flush()
        db.add(
            Product(
                serial="GLA-SPEC-001", produit="Caisson Muza", statut="Produit fabriqué",
                emplacement="Stock", sous_ensemble_id=category.id,
                date_fab="2026-06-01", ordre_fabrication="OF-SPEC",
            )
        )
        db.add(
            ProductCustomField(
                field_key="bl_specifique", label="BL spécifique", field_type="text",
                entry_stage="logistique", is_active=True, category_id=category.id,
            )
        )
        db.commit()
    finally:
        db.close()

    response = mobile_client.get(
        "/api/mobile/logistique/context", params={"sns": "GLA-SPEC-001"}
    )

    assert response.status_code == 200
    specifics = response.json()["specific_logistique_fields_by_serial"]
    assert "GLA-SPEC-001" in specifics
    assert [f["label"] for f in specifics["GLA-SPEC-001"]] == ["BL spécifique"]
