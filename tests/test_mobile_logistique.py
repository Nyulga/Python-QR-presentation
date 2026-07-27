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


def test_mobile_logistique_context_client_options_from_registry(mobile_client, sqlite_session_factory):
    """Le menu déroulant « client » du contexte mobile vient de la Fiche Client.

    Non-régression v2.64.2 : la feature v2.63.0 avait été codée dans le module
    mort ``mobile.py`` (shadowé par le paquet homonyme) → l'APK recevait un
    menu clients vide. Les options doivent être les noms des clients ACTIFS du
    registre (table ``clients``, migration 0012), triés par nom.
    """
    from app.domain.models import Client

    _login(mobile_client, sqlite_session_factory)
    _seed_stock_product(sqlite_session_factory, serial="GLA-CLI-001")

    db = sqlite_session_factory()
    try:
        db.add(Client(nom="Client Beta", actif=True))
        db.add(Client(nom="Client Alpha", actif=True))
        db.add(Client(nom="Client Inactif", actif=False))
        db.commit()
    finally:
        db.close()

    response = mobile_client.get("/api/mobile/logistique/context", params={"sns": "GLA-CLI-001"})

    assert response.status_code == 200
    fields = response.json()["logistique_system_fields"]
    client_field = next(field for field in fields if field["key"] == "client")
    assert client_field["options"] == ["Client Alpha", "Client Beta"]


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


def test_mobile_manufacturing_bundle_stocks_without_shipping(mobile_client, sqlite_session_factory):
    """Fin de fab mobile (v2.53.0) : /manufacturing/bundle regroupe + met en stock,
    sans jamais expédier (parité avec le web /fin-fabrication/bundle)."""
    csrf = _login(mobile_client, sqlite_session_factory)
    _seed_stock_product(sqlite_session_factory, serial="GLA-MBD-001")
    _seed_stock_product(sqlite_session_factory, serial="GLA-MBD-002")

    response = mobile_client.post(
        "/api/mobile/manufacturing/bundle",
        json={
            "csrf_token": csrf,
            "label": "Palette mobile",
            "items": [{"serial": "GLA-MBD-001"}, {"serial": "GLA-MBD-002"}],
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["bundle_serial"].startswith("BDL")

    from app.domain.models import Bundle, Product

    db = sqlite_session_factory()
    try:
        bundle = db.query(Bundle).one()
        assert bundle.label == "Palette mobile"
        rows = db.query(Product).filter(Product.serial.in_(["GLA-MBD-001", "GLA-MBD-002"])).all()
        assert {row.emplacement for row in rows} == {"Stock"}
        assert {row.statut for row in rows} == {"Produit fabriqué"}  # jamais Expédié
    finally:
        db.close()


def test_mobile_ship_delivery_note_with_products_and_bundle(mobile_client, sqlite_session_factory):
    """Expédition mobile (v2.53.0) : /ship expédie produits libres + bundles entiers
    et crée un bon de livraison (delivery_note_serial)."""
    csrf = _login(mobile_client, sqlite_session_factory)
    _seed_stock_product(sqlite_session_factory, serial="GLA-DN-001", client="Client A")
    _seed_stock_product(sqlite_session_factory, serial="GLA-DN-002", client="Client A")
    _seed_stock_product(sqlite_session_factory, serial="GLA-DN-003", client="Client A")

    from app.domain.models import User
    from app.domain.repositories import BundleRepository

    db = sqlite_session_factory()
    try:
        user = db.query(User).first()
        BundleRepository(db).create_bundle(["GLA-DN-002", "GLA-DN-003"], "Palette", user)
        db.commit()
    finally:
        db.close()

    response = mobile_client.post(
        "/api/mobile/ship",
        json={
            "csrf_token": csrf,
            "serials": ["GLA-DN-001"],
            "bundle_serials": ["BDL000001"],
            "order_number": "CMD-DN",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["shipped"] == 3
    assert payload["delivery_note_serial"].startswith("PL")

    from app.domain.models import Product
    from app.domain.repositories import DeliveryNoteRepository

    db = sqlite_session_factory()
    try:
        for sn in ("GLA-DN-001", "GLA-DN-002", "GLA-DN-003"):
            assert db.query(Product).filter_by(serial=sn).one().statut == "Expédié"
        note = DeliveryNoteRepository(db).find_by_serial(payload["delivery_note_serial"])
        assert note["product_count"] == 3
        assert note["bundle_count"] == 1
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
