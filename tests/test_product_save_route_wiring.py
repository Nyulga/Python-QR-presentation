"""Tests de cablage des routes vers ProductSaveService.persist (audit A09 phase 2).

Le coeur ``persist`` utilise l'upsert MySQL et possede son filet MariaDB dedie.
Ici, on mocke uniquement le service pour verifier que les routes gardent leur
parsing propre (formulaire web vs JSON mobile) et construisent une commande
normalisee sans executer l'upsert sur SQLite.
"""

from __future__ import annotations

import importlib
import re
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient
from conftest import commercial_ref_id


@pytest.fixture()
def no_lifespan_client(test_env, sqlite_session_factory):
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


def _seed_user_category_and_field(session_factory):
    from app.core.security import hash_password
    from app.domain.models import Category, ProductCustomField, User

    db = session_factory()
    try:
        user = User(username="a09_route", password_hash=hash_password("Sup3r-Secret-Pwd!"), role="admin")
        category = Category(nom="Capteur A09")
        text_field = ProductCustomField(
            field_key="route_text",
            label="Route text",
            field_type="text",
            entry_stage="general",
            is_active=True,
            show_in_table=True,
            sort_order=1,
        )
        select_field = ProductCustomField(
            field_key="route_select",
            label="Route select",
            field_type="select",
            field_options='["Std"]',
            entry_stage="general",
            is_active=True,
            show_in_table=True,
            sort_order=2,
        )
        db.add_all([user, category, text_field, select_field])
        db.flush()
        # Point c (v2.45.0) : l'affectation à un sous-ensemble ayant des références
        # exige une référence valide → le sous-ensemble de test en porte une active.
        from app.domain.models import Reference

        reference = Reference(
            sous_ensemble_id=category.id,
            code="A09REF",
            designation="Capteur A09 standard",
            commercial_reference_id=commercial_ref_id(db, "A09REF"),
            is_active=True,
        )
        db.add(reference)
        db.commit()
        return {
            "username": "a09_route",
            "password": "Sup3r-Secret-Pwd!",
            "category_id": category.id,
            "reference_id": reference.id,
            "text_field_id": text_field.id,
            "select_field_id": select_field.id,
        }
    finally:
        db.close()


def _fake_service(monkeypatch, module_path: str):
    module = importlib.import_module(module_path)
    captured = {}

    class FakeProductSaveService:
        def __init__(self, db):
            self.db = db

        def resolve_stock_transition(self, **kwargs):
            captured["resolve"] = kwargs
            return kwargs["status_value"]

    def fake_enregistrer_produit(db, command):
        # Vague 3 (Lot 6) : la route ne commit plus via ProductSaveService.persist,
        # elle délègue au cas d'usage enregistrer_produit (qui porte la transaction).
        # On intercepte donc ICI la commande normalisée par la route — mêmes
        # assertions qu'avant, seul le point de câblage a changé.
        captured["command"] = command
        return SimpleNamespace(message="persist-ok")

    monkeypatch.setattr(module, "ProductSaveService", FakeProductSaveService)
    monkeypatch.setattr(module, "enregistrer_produit", fake_enregistrer_produit)
    return captured


def _csrf_from(html: str) -> str:
    match = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html)
    if not match:
        match = re.search(r'value="([^"]+)"[^>]*name="csrf_token"', html)
    assert match, "csrf_token introuvable"
    return match.group(1)


def test_mobile_product_save_builds_normalized_command(no_lifespan_client, sqlite_session_factory, monkeypatch):
    seeded = _seed_user_category_and_field(sqlite_session_factory)
    captured = _fake_service(monkeypatch, "app.api.routes.product")

    login = no_lifespan_client.post(
        "/api/mobile/login",
        json={"username": seeded["username"], "password": seeded["password"]},
    )
    assert login.status_code == 200
    csrf = login.json()["csrf_token"]

    response = no_lifespan_client.post(
        "/api/mobile/product/save",
        json={
            "csrf_token": csrf,
            "serial": "a09-mobile-001",
            "product_category_id": seeded["category_id"],
            "reference_id": seeded["reference_id"],
            "custom_fields": {str(seeded["text_field_id"]): "mobile custom"},
        },
    )

    assert response.status_code == 200
    command = captured["command"]
    assert command.serial == "A09-MOBILE-001"
    assert command.product_name == "Capteur A09"
    assert command.product_category_id == seeded["category_id"]
    assert command.is_admin is True
    assert command.custom_form_values[seeded["text_field_id"]] == "mobile custom"
    assert response.json()["message"] == "persist-ok"


@pytest.mark.slow
def test_web_admin_save_builds_normalized_command(no_lifespan_client, sqlite_session_factory, monkeypatch):
    seeded = _seed_user_category_and_field(sqlite_session_factory)
    captured = _fake_service(monkeypatch, "app.web.routes.admin")

    home = no_lifespan_client.get("/")
    csrf = _csrf_from(home.text)
    login = no_lifespan_client.post(
        "/login",
        data={
            "username": seeded["username"],
            "password": seeded["password"],
            "csrf_token": csrf,
        },
        follow_redirects=False,
    )
    assert login.status_code == 303

    admin_page = no_lifespan_client.get("/admin")
    csrf = _csrf_from(admin_page.text)
    response = no_lifespan_client.post(
        "/admin/save",
        data={
            "csrf_token": csrf,
            "serial": "a09-web-001",
            "produit_select": str(seeded["category_id"]),
            "reference_id": str(seeded["reference_id"]),
            f"custom_field_{seeded['text_field_id']}": "web text",
            f"custom_field_{seeded['select_field_id']}_select": "__manual__",
            f"custom_field_{seeded['select_field_id']}_manual": "web manual",
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert "persist-ok" in response.headers["location"]
    command = captured["command"]
    assert command.serial == "A09-WEB-001"
    assert command.product_name == "Capteur A09"
    assert command.product_category_id == seeded["category_id"]
    assert command.is_admin is True
    assert command.custom_form_values[seeded["text_field_id"]] == "web text"
    assert command.custom_form_values[seeded["select_field_id"]] == "web manual"