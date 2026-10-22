"""Plaque signalétique publique — identité fabricant (globale) + specs par référence (#6, v2.67.0).

Vérifie : (1) l'identité fabricant se saisit dans Réglages > Fiche publique et
persiste ; (2) les specs « Conformité » se saisissent par référence (carte
Référence de Personnalisation fiche interne) et sont remplacées en bloc.
"""

from __future__ import annotations

import importlib
import re

import pytest
from starlette.testclient import TestClient

from app.core.config import get_settings
from conftest import commercial_ref_id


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


def _seed(factory):
    from app.core.security import hash_password
    from app.domain.models import Category, ProductFamily, Reference, User

    db = factory()
    try:
        db.add(
            User(
                username="np_admin",
                password_hash=hash_password("Sup3r-Secret-Pwd!"),
                role="admin",
            )
        )
        family = ProductFamily(name="Famille A")
        db.add(family)
        db.flush()
        category = Category(nom="Sous-ensemble A", family_id=family.id)
        db.add(category)
        db.flush()
        commercial_id = commercial_ref_id(db, "T4-E")
        ref = Reference(
            sous_ensemble_id=category.id,
            family_id=family.id,
            code="T4-E",
            designation="Mât d'éclairage",
            commercial_reference_id=commercial_id,
            is_active=True,
            sort_order=1,
        )
        db.add(ref)
        db.commit()
        return {
            "family_id": family.id,
            "category_id": category.id,
            "reference_id": ref.id,
            "commercial_id": commercial_id,
        }
    finally:
        db.close()


def _login(client):
    r = client.post(
        "/api/mobile/login", json={"username": "np_admin", "password": "Sup3r-Secret-Pwd!"}
    )
    assert r.status_code == 200, r.text


@pytest.mark.slow
def test_identity_form_persists(client, factory):
    _seed(factory)
    _login(client)

    page = client.get("/settings/public-product-sheet")
    assert page.status_code == 200
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)

    import json

    template = [
        {
            "title": "Identité",
            "rows": [
                {"label": "Fabricant", "kind": "text", "value": "INNLED"},
                {"label": "Contact", "kind": "text", "value": "contact@innled.fr"},
            ],
        },
        {
            "title": "Identification",
            "rows": [
                {"label": "N° série", "kind": "field", "value": "serial"},
                {"label": "Statut", "kind": "field", "value": "statut"},
                {"label": "Ignoré", "kind": "field", "value": "champ_inexistant"},
            ],
        },
        {"title": "Conformité", "rows": [{"label": "", "kind": "specs", "value": ""}]},
    ]
    resp = client.post(
        "/settings/nameplate-identity",
        data={
            "csrf_token": token,
            "nameplate_enabled": "1",
            "nameplate_made_in_france": "1",
            "template_json": json.dumps(template),
        },
        follow_redirects=False,
    )
    assert resp.status_code in (302, 303), resp.text

    from app.domain.repositories import NameplateRepository

    db = factory()
    try:
        tpl = NameplateRepository(db).template()
        assert tpl["enabled"] is True
        assert tpl["made_in_france"] is True
        titles = [s["title"] for s in tpl["sections"]]
        assert titles == ["Identité", "Identification", "Conformité"]
        # Section Identification : le champ produit inconnu est écarté.
        id_fields = [r["value"] for r in tpl["sections"][1]["rows"]]
        assert id_fields == ["serial", "statut"]
        # Section Conformité : la ligne specs est conservée.
        assert tpl["sections"][2]["rows"][0]["kind"] == "specs"
    finally:
        db.close()

    # Ré-affiché dans le formulaire.
    page2 = client.get("/settings/public-product-sheet")
    assert "INNLED" in page2.text
    assert "contact@innled.fr" in page2.text


@pytest.mark.slow
def test_reference_specs_replace_and_render(client, factory):
    """v1.2.0 : les specs plaque se saisissent sur la carte de la référence
    COMMERCIALE liée, depuis la carte article de /products/attributes
    (correctif UI v1.2.1 — plus de fenêtre dédiée), et vivent dans la
    table commerciale."""
    ids = _seed(factory)
    _login(client)

    page = client.get(
        f"/products/attributes?product_family_id={ids['family_id']}&category_id={ids['category_id']}&reference_id={ids['reference_id']}"
    )
    assert page.status_code == 200
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)

    resp = client.post(
        "/products/commercial-references/nameplate",
        data={
            "csrf_token": token,
            "commercial_id": str(ids["commercial_id"]),
            "spec_label[]": ["Alimentation", "Puissance", ""],
            "spec_value[]": ["230 V ~ 50 Hz", "240 W", "ignoré (libellé vide)"],
        },
        follow_redirects=False,
    )
    assert resp.status_code in (302, 303), resp.text

    from app.domain.repositories import NameplateRepository

    db = factory()
    try:
        specs = NameplateRepository(db).specs_for_commercial_reference(ids["commercial_id"])
        assert [s["label"] for s in specs] == ["Alimentation", "Puissance"]
        assert specs[0]["value"] == "230 V ~ 50 Hz"
    finally:
        db.close()

    # Réaffiché dans la section plaque de la carte article.
    page2 = client.get(
        f"/products/attributes?product_family_id={ids['family_id']}&category_id={ids['category_id']}&reference_id={ids['reference_id']}"
    )
    assert "Alimentation" in page2.text
    assert "230 V ~ 50 Hz" in page2.text

    # Remplacement total (une ligne en moins) : « Puissance » disparaît.
    resp2 = client.post(
        "/products/commercial-references/nameplate",
        data={
            "csrf_token": token,
            "commercial_id": str(ids["commercial_id"]),
            "spec_label[]": ["Classe élec."],
            "spec_value[]": ["Classe I"],
        },
        follow_redirects=False,
    )
    assert resp2.status_code in (302, 303)
    db = factory()
    try:
        specs = NameplateRepository(db).specs_for_commercial_reference(ids["commercial_id"])
        assert [s["label"] for s in specs] == ["Classe élec."]
    finally:
        db.close()
