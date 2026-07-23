"""Tests des fiches de fin de fabrication persistees (v2.6.0).

Couvre :
- le repository (creation snapshot, numerotation FAB, recherche, regen, suppression) ;
- le generateur PDF enrichi (groupe par famille + colonnes champs perso) ;
- les routes web (liste/recherche, PDF regenere, suppression admin) ;
- la creation automatique de la fiche a la validation web (parite mobile = meme
  appel repository cote serveur).

Les tests routes/integration construisent un TestClient SANS lancer le lifespan
(qui exige MariaDB), avec un override SQLite (cf. test_easter_egg_isolation).
"""

from __future__ import annotations

import importlib
import re

import pytest
from starlette.testclient import TestClient

from app.core.config import get_settings
from app.domain.constants import QUALITY_OK


def _seed_user(factory, username="fab_user", password="Sup3r-Secret-Pwd!", role="admin"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        user = User(username=username, password_hash=hash_password(password), role=role)
        db.add(user)
        db.commit()
        return username, password
    finally:
        db.close()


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


def _user(factory):
    from app.domain.models import User

    db = factory()
    try:
        return db.query(User).first()
    finally:
        db.close()


# --------------------------------------------------------------------------
# Repository
# --------------------------------------------------------------------------


def _sample_entries():
    fields = [{"id": 1, "label": "Couleur LED"}, {"id": 2, "label": "Version BMS"}]
    entries = [
        {
            "serial": "GLA00001",
            "product_family": "Tete T4",
            "sous_ensemble": "Tete",
            "date_fab": "2026-06-26",
            "ordre_fabrication": "OF-123",
            "values": {"1": "Blanc chaud", "2": "v2.1"},
        },
        {
            "serial": "GLA00002",
            "product_family": "Batterie T4",
            "sous_ensemble": "Batterie",
            "date_fab": "2026-06-26",
            "ordre_fabrication": "OF-123",
            "values": {"1": "", "2": "v2.1"},
        },
    ]
    return fields, entries


def test_repository_create_search_find_delete(factory):
    from app.domain.repositories import ManufacturingSheetRepository

    _seed_user(factory)
    user = _user(factory)
    db = factory()
    try:
        repo = ManufacturingSheetRepository(db)
        fields, entries = _sample_entries()
        sheet = repo.create_from_entries(
            fields=fields, entries=entries, user=user, ordre_fabrication="OF-123", date_fab="2026-06-26"
        )
        db.commit()

        assert sheet.serial == "FAB000001"
        assert sheet.product_count == 2

        # recherche par OF, par serie produit (dans le snapshot), par numero de fiche
        assert repo.search("OF-123")
        assert repo.search("GLA00002")
        assert repo.search("FAB000001")
        assert repo.search("inexistant-zzz") == []

        found = repo.find_by_serial("FAB000001")
        assert found is not None
        assert len(found["rows"]) == 2
        assert [f["label"] for f in found["fields"]] == ["Couleur LED", "Version BMS"]
        assert found["rows"][0]["values"]["1"] == "Blanc chaud"

        # un second appel incremente le numero
        sheet2 = repo.create_from_entries(fields=fields, entries=entries[:1], user=user)
        db.commit()
        assert sheet2.serial == "FAB000002"

        assert repo.delete("FAB000001")["product_count"] == 2
        db.commit()
        assert repo.find_by_serial("FAB000001") is None
    finally:
        db.close()


def test_repository_no_entries_returns_none(factory):
    from app.domain.repositories import ManufacturingSheetRepository

    _seed_user(factory)
    user = _user(factory)
    db = factory()
    try:
        assert ManufacturingSheetRepository(db).create_from_entries(
            fields=[], entries=[], user=user
        ) is None
    finally:
        db.close()


# --------------------------------------------------------------------------
# Generateur PDF
# --------------------------------------------------------------------------


def test_finish_sheet_reference_columns_are_mandatory():
    """Réf + Désignation = colonnes obligatoires du PDF (v2.49.0).

    Elles sont présentes même sans aucun champ spécifique, et leur valeur est lue
    directement sur la ligne d'instantané (``reference_code`` / ``reference_designation``).
    """
    from app.domain.labels.documents import _finish_cell_value, _finish_columns

    keys = [col[0] for col in _finish_columns([])]
    assert "reference_code" in keys
    assert "reference_designation" in keys
    # Ordre : juste après le sous-ensemble.
    assert keys.index("reference_code") == keys.index("sous_ensemble") + 1
    assert keys.index("reference_designation") == keys.index("reference_code") + 1

    row = {"serial": "HH0002", "reference_code": "TP458N", "reference_designation": "Tête 4 spots"}
    assert _finish_cell_value("reference_code", row, 1) == "TP458N"
    assert _finish_cell_value("reference_designation", row, 1) == "Tête 4 spots"
    # Produit sans référence : cellule vide, la colonne reste présente.
    assert _finish_cell_value("reference_code", {"serial": "X"}, 1) == ""


def test_pdf_generation_from_snapshot():
    pytest.importorskip("reportlab")
    from app.domain.labels import manufacturing_finish_sheet_pdf

    fields, entries = _sample_entries()
    pdf = manufacturing_finish_sheet_pdf(
        entries,
        fields=fields,
        sheet_serial="FAB000001",
        ordre_fabrication="OF-123",
        date_fab="2026-06-26",
        generated_by="alice",
        generated_at="26/06/2026 10:00",
    )
    assert pdf[:4] == b"%PDF"
    assert len(pdf) > 800

    # cas vide : ne casse pas
    empty = manufacturing_finish_sheet_pdf([], fields=fields, sheet_serial="FAB000002")
    assert empty[:4] == b"%PDF"


# --------------------------------------------------------------------------
# Routes web (liste / PDF / suppression)
# --------------------------------------------------------------------------


def _login(client, username, password):
    response = client.post(
        "/api/mobile/login", json={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text


def _seed_sheet(factory):
    from app.domain.repositories import ManufacturingSheetRepository

    user = _user(factory)
    db = factory()
    try:
        fields, entries = _sample_entries()
        sheet = ManufacturingSheetRepository(db).create_from_entries(
            fields=fields, entries=entries, user=user, ordre_fabrication="OF-123", date_fab="2026-06-26"
        )
        db.commit()
        return sheet.serial
    finally:
        db.close()


@pytest.mark.slow
def test_routes_list_pdf_and_admin_delete(client, factory):
    username, password = _seed_user(factory)
    serial = _seed_sheet(factory)
    _login(client, username, password)

    # liste + recherche
    listing = client.get("/fin-fabrication/fiches")
    assert listing.status_code == 200
    assert serial in listing.text
    assert client.get("/fin-fabrication/fiches?q=OF-123").status_code == 200

    # PDF regenere
    pdf = client.get(f"/fin-fabrication/fiches/{serial}.pdf")
    assert pdf.status_code == 200
    assert pdf.content[:4] == b"%PDF"
    assert pdf.headers["content-type"] == "application/pdf"

    # suppression admin (CSRF scrappe depuis la page)
    token = re.search(r'name="csrf_token" value="([^"]+)"', listing.text)
    assert token, "csrf token absent de la page fiches"
    deleted = client.post(
        f"/fin-fabrication/fiches/{serial}/delete",
        data={"csrf_token": token.group(1)},
    )
    assert deleted.status_code == 200
    # la fiche n'existe plus
    from app.domain.repositories import ManufacturingSheetRepository

    db = factory()
    try:
        assert ManufacturingSheetRepository(db).find_by_serial(serial) is None
    finally:
        db.close()


# --------------------------------------------------------------------------
# Integration : la validation cree la fiche
# --------------------------------------------------------------------------


@pytest.mark.slow
def test_finish_bundle_stocks_without_shipping(client, factory):
    """Bundle en fin de fab (v2.51.0) : regroupe + met en stock, sans expédier.

    Pré-requis = produit validé (statut « Produit fabriqué » + date/ordre fab).
    Après POST /fin-fabrication/bundle : un Bundle existe, les produits passent en
    emplacement Stock, le statut RESTE « Produit fabriqué » (jamais « Expédié »).
    """
    from app.domain.constants import (
        FINISHED_MANUFACTURING_STATUS,
        SHIPPED_STATUS,
        STOCK_LOCATION,
    )
    from app.domain.models import Bundle, BundleItem, Product

    username, password = _seed_user(factory)
    db = factory()
    try:
        db.add(
            Product(
                serial="BND00001",
                produit="Tete T4",
                statut=FINISHED_MANUFACTURING_STATUS,
                date_fab="2026-06-26",
                ordre_fabrication="OF-777",
            )
        )
        db.commit()
    finally:
        db.close()

    _login(client, username, password)
    page = client.get("/fin-fabrication")
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)

    response = client.post(
        "/fin-fabrication/bundle",
        data={
            "csrf_token": token,
            "serial[]": "BND00001",
            "bundle_label": "Palette client X",
        },
        follow_redirects=False,
    )
    # Redirection vers la fiche du bundle créé (BDL…).
    assert response.status_code in (302, 303)
    assert "/logistique/bundle/BDL" in response.headers["location"]

    db = factory()
    try:
        product = db.query(Product).filter(Product.serial == "BND00001").one()
        assert product.emplacement == STOCK_LOCATION
        assert product.statut == FINISHED_MANUFACTURING_STATUS
        assert product.statut != SHIPPED_STATUS  # jamais expédié par un bundle
        bundle = db.query(Bundle).one()
        assert bundle.label == "Palette client X"
        item = db.query(BundleItem).filter(BundleItem.bundle_id == bundle.id).one()
        assert item.product_serial == "BND00001"
    finally:
        db.close()


@pytest.mark.slow
def test_validation_creates_sheet(client, factory):
    from app.domain.models import Product, QualityControl
    from app.domain.repositories import ManufacturingSheetRepository

    username, password = _seed_user(factory)
    db = factory()
    try:
        db.add(Product(serial="GLA00001", produit="Tete T4", statut="Controle qualite"))
        db.add(QualityControl(serial="GLA00001", resultat=QUALITY_OK))
        db.commit()
    finally:
        db.close()

    _login(client, username, password)
    page = client.get("/fin-fabrication")
    assert page.status_code == 200
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)

    response = client.post(
        "/fin-fabrication/save",
        data={
            "csrf_token": token,
            "serial[]": "GLA00001",
            "batch_date_fab": "2026-06-26",
            "batch_ordre_fabrication": "OF-999",
        },
    )
    assert response.status_code == 200

    db = factory()
    try:
        sheets = ManufacturingSheetRepository(db).search("OF-999")
        assert len(sheets) == 1
        assert sheets[0]["product_count"] == 1
        found = ManufacturingSheetRepository(db).find_by_serial(sheets[0]["serial"])
        assert found["rows"][0]["serial"] == "GLA00001"
    finally:
        db.close()
