"""Bons de livraison (v2.52.0) : expédition produits + bundles depuis la Logistique.

Couvre :
- le repository (snapshot, numérotation BL, recherche, find, suppression) ;
- ``BundleRepository.stock_bundles`` / ``product_serials`` (sélecteur + dépliage) ;
- la route web ``/logistique/delivery-note/create`` : expédie produits libres ET
  bundles entiers, crée le bon de livraison persisté ;
- le générateur PDF (colonnes obligatoires + colonne Bundle).

TestClient SANS lifespan (override SQLite), comme test_manufacturing_sheets.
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


def _seed_user(factory, username="logi_user", password="Sup3r-Secret-Pwd!", role="admin"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role=role))
        db.commit()
        return username, password
    finally:
        db.close()


def _user(factory):
    from app.domain.models import User

    db = factory()
    try:
        return db.query(User).first()
    finally:
        db.close()


def _login(client, username, password):
    response = client.post("/api/mobile/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text


# --------------------------------------------------------------------------
# Repository
# --------------------------------------------------------------------------


def test_repository_create_search_find_delete(factory):
    from app.domain.repositories import DeliveryNoteRepository

    _seed_user(factory)
    user = _user(factory)
    db = factory()
    try:
        repo = DeliveryNoteRepository(db)
        fields = [{"id": 1, "label": "Transporteur"}]
        entries = [
            {
                "serial": "SN0001",
                "product_family": "Tete T4",
                "sous_ensemble": "Tete",
                "reference_code": "TP458N",
                "reference_designation": "LED CCT",
                "bundle_serial": "BDL000001",
                "values": {"1": "DHL"},
            }
        ]
        bundles = [{"serial": "BDL000001", "label": "Palette 1", "count": 1}]
        note = repo.create_from_entries(
            fields=fields, entries=entries, bundles=bundles, user=user, order_number="CMD-9"
        )
        db.commit()

        assert note.serial == "PL000001"
        assert note.product_count == 1
        assert note.bundle_count == 1

        assert repo.search("CMD-9")
        assert repo.search("SN0001")  # série dans le snapshot
        assert repo.search("PL000001")
        assert repo.search("inexistant-zzz") == []

        found = repo.find_by_serial("PL000001")
        assert found is not None
        assert found["order_number"] == "CMD-9"
        assert found["rows"][0]["bundle_serial"] == "BDL000001"
        assert found["bundles"][0]["serial"] == "BDL000001"
        assert [f["label"] for f in found["fields"]] == ["Transporteur"]

        note2 = repo.create_from_entries(fields=fields, entries=entries, user=user)
        db.commit()
        assert note2.serial == "PL000002"

        assert repo.delete("PL000001")["product_count"] == 1
        db.commit()
        assert repo.find_by_serial("PL000001") is None
    finally:
        db.close()


def test_repository_no_entries_returns_none(factory):
    from app.domain.repositories import DeliveryNoteRepository

    _seed_user(factory)
    user = _user(factory)
    db = factory()
    try:
        assert DeliveryNoteRepository(db).create_from_entries(
            fields=[], entries=[], user=user
        ) is None
    finally:
        db.close()


def test_bundle_stock_helpers(factory):
    from app.domain.constants import FINISHED_MANUFACTURING_STATUS, SHIPPED_STATUS, STOCK_LOCATION
    from app.domain.models import Product
    from app.domain.repositories import BundleRepository

    _seed_user(factory)
    user = _user(factory)
    db = factory()
    try:
        db.add(Product(serial="PB0001", produit="T4", statut=FINISHED_MANUFACTURING_STATUS, emplacement=STOCK_LOCATION))
        db.add(Product(serial="PB0002", produit="T4", statut=SHIPPED_STATUS, emplacement="Client"))
        db.commit()
        repo = BundleRepository(db)
        # Bundle A : un produit en stock → expédiable. Bundle B : tout expédié → exclu.
        repo.create_bundle(["PB0001"], "A", user)
        repo.create_bundle(["PB0002"], "B", user)
        db.commit()

        assert repo.product_serials("BDL000001") == ["PB0001"]
        stock = {b["serial"]: b for b in repo.stock_bundles()}
        assert "BDL000001" in stock and stock["BDL000001"]["count"] == 1
        assert "BDL000002" not in stock  # entièrement expédié
    finally:
        db.close()


def test_stock_individuel_exclut_les_produits_en_bundle(factory):
    """Un produit regroupé en bundle sort du stock INDIVIDUEL (v1.41.0).

    Règle métier : il s'expédie par la ligne de son bundle, jamais à l'unité —
    on ne peut plus expédier par erreur un produit qui appartient à un lot déjà
    constitué. L'exclusion est AUTO-RÉPARATRICE : ``delete_bundle`` supprimant
    le bundle en base, défaire le regroupement remet le produit au stock.
    """
    from app.domain.constants import FINISHED_MANUFACTURING_STATUS, STOCK_LOCATION
    from app.domain.models import Product
    from app.domain.repositories import BundleRepository, ProductRepository

    _seed_user(factory)
    user = _user(factory)
    db = factory()
    try:
        for serial in ("PS0001", "PS0002"):
            db.add(
                Product(
                    serial=serial,
                    produit="T4",
                    statut=FINISHED_MANUFACTURING_STATUS,
                    emplacement=STOCK_LOCATION,
                )
            )
        db.commit()
        products = ProductRepository(db)
        assert products.count_stock() == 2
        assert {row["serial"] for row in products.stock_list()} == {"PS0001", "PS0002"}

        BundleRepository(db).create_bundle(["PS0001"], "Palette 1", user)
        db.commit()

        # PS0001 est regroupé : il quitte le stock individuel, PS0002 reste libre.
        assert products.count_stock() == 1
        assert [row["serial"] for row in products.stock_list()] == ["PS0002"]

        # Regroupement défait → le produit redevient expédiable à l'unité.
        BundleRepository(db).delete_bundle("BDL000001")
        db.commit()
        assert products.count_stock() == 2
        assert {row["serial"] for row in products.stock_list()} == {"PS0001", "PS0002"}
    finally:
        db.close()


# --------------------------------------------------------------------------
# Générateur PDF
# --------------------------------------------------------------------------


def test_delivery_pdf_has_bundle_and_reference_columns():
    """Colonnes de la packing list : les informations de base, et rien d'autre.

    Décision PO du 2026-07-29 (lot « codes série ») : le document que le client
    reçoit ne porte plus que le numéro de ligne, la série, la référence, la
    désignation et le bundle d'origine — plus le code lisible par machine. Les
    champs LOGISTIQUES restent saisis, contrôlés et conservés dans l'instantané,
    mais ne sont plus imprimés ; le SOUS-ENSEMBLE quitte le tableau pour devenir
    le titre du bloc qui sépare les produits. Verrouillé plus finement dans
    ``tests/test_packing_list_codes.py``.
    """
    from app.domain.labels.documents import _delivery_columns

    keys = [c[0] for c in _delivery_columns([])]
    assert keys == ["index", "serial", "reference_code", "reference_designation", "bundle_serial"]
    # plus AUCUNE colonne par champ logistique
    with_field = [c[0] for c in _delivery_columns([{"id": 7, "label": "Transporteur"}])]
    assert with_field == keys


# --------------------------------------------------------------------------
# Intégration : la route expédie produits libres + bundles et crée le BL
# --------------------------------------------------------------------------


@pytest.mark.slow
def test_batch_specific_fields_surface_when_filtered_by_reference(client, factory):
    """v2.55.0 : filtré par UNE référence, ses champs spécifiques apparaissent en
    saisie PAR LOT — logistique (rail, préfixe logistique_batch_custom_field_) et
    fin de fab (batch, préfixe batch_custom_field_). SQLite (SELECT seulement)."""
    from app.domain.constants import (
        FINISHED_MANUFACTURING_STATUS,
        MANUFACTURING_SHEET_STATUS,
        QUALITY_OK,
        STOCK_LOCATION,
    )
    from app.domain.models import (
        Category,
        Product,
        ProductCustomField,
        QualityControl,
        Reference,
    )

    username, password = _seed_user(factory)
    db = factory()
    try:
        cat = Category(nom="Tête T4")
        db.add(cat)
        db.flush()
        ref = Reference(sous_ensemble_id=cat.id, code="TP458N", designation="LED", is_active=True,
                        commercial_reference_id=commercial_ref_id(db, "TP458N"))
        db.add(ref)
        db.flush()
        logi_field = ProductCustomField(
            field_key="lot_bl", label="N° lot BL", field_type="text",
            entry_stage="logistique", is_active=True, category_id=cat.id,
        )
        prod_field = ProductCustomField(
            field_key="couleur_ref", label="Couleur ref", field_type="text",
            entry_stage="production", is_active=True, category_id=cat.id,
        )
        db.add_all([logi_field, prod_field])
        db.add(Product(
            serial="SP0001", produit="Tête", statut=FINISHED_MANUFACTURING_STATUS,
            emplacement=STOCK_LOCATION, sous_ensemble_id=cat.id, reference_id=ref.id, client="ACME",
        ))
        db.add(Product(
            serial="MF0001", produit="Tête", statut=MANUFACTURING_SHEET_STATUS,
            sous_ensemble_id=cat.id, reference_id=ref.id,
        ))
        db.add(QualityControl(serial="MF0001", resultat=QUALITY_OK))
        db.commit()
        ref_id, lid, pid = ref.id, logi_field.id, prod_field.id
    finally:
        db.close()

    _login(client, username, password)

    logi = client.get("/logistique", params={"reference": ref_id})
    assert logi.status_code == 200
    assert f"logistique_batch_custom_field_{lid}" in logi.text  # rendu en batch (rail)
    assert "N° lot BL" in logi.text

    ff = client.get("/fin-fabrication", params={"reference": ref_id})
    assert ff.status_code == 200
    assert f"batch_custom_field_{pid}" in ff.text  # rendu en batch (à côté d'ordre fab)


@pytest.mark.slow
def test_logistique_specific_fields_prerendered_and_tagged_for_live(client, factory):
    """v2.56.0 : les champs spécifiques logistique sont pré-rendus (masqués) et
    chaque case produit/bundle porte data-spec-fields (ids) → affichage live JS.
    Vérifié SANS filtre référence (l'affichage dépend de la sélection, pas du filtre)."""
    from app.domain.constants import FINISHED_MANUFACTURING_STATUS, STOCK_LOCATION
    from app.domain.models import Category, Product, ProductCustomField, Reference

    username, password = _seed_user(factory)
    db = factory()
    try:
        cat = Category(nom="Tête T4")
        db.add(cat)
        db.flush()
        ref = Reference(sous_ensemble_id=cat.id, code="TP458N", designation="LED", is_active=True,
                        commercial_reference_id=commercial_ref_id(db, "TP458N"))
        db.add(ref)
        db.flush()
        field = ProductCustomField(
            field_key="lot_bl", label="N° lot BL", field_type="text",
            entry_stage="logistique", is_active=True, category_id=cat.id,
        )
        db.add(field)
        db.add(Product(
            serial="SP0001", produit="Tête", statut=FINISHED_MANUFACTURING_STATUS,
            emplacement=STOCK_LOCATION, sous_ensemble_id=cat.id, reference_id=ref.id, client="ACME",
        ))
        db.commit()
        lid = field.id
        rid = ref.id
    finally:
        db.close()

    _login(client, username, password)
    page = client.get("/logistique")  # AUCUN filtre référence
    assert page.status_code == 200
    # conteneur pré-rendu (masqué) + case produit taguée avec l'id du champ
    assert f'data-spec-field="{lid}"' in page.text
    assert f'data-spec-fields="{lid}"' in page.text
    # v2.57.0 : câblage du garde-fou multi-réf que le JS exploite
    assert f'data-ref="{rid}"' in page.text            # ref sur la case produit
    assert "data-spec-warning" in page.text            # élément message
    assert "data-logi-submit" in page.text             # bouton expédition (blocable)


@pytest.mark.slow
def test_delivery_note_ships_products_and_bundles(client, factory):
    from app.domain.constants import FINISHED_MANUFACTURING_STATUS, SHIPPED_STATUS, STOCK_LOCATION
    from app.domain.models import Product
    from app.domain.repositories import BundleRepository, DeliveryNoteRepository

    username, password = _seed_user(factory)
    db = factory()
    try:
        for sn in ("SL0001", "SL0002", "SL0003"):
            db.add(
                Product(
                    serial=sn,
                    produit="T4",
                    statut=FINISHED_MANUFACTURING_STATUS,
                    emplacement=STOCK_LOCATION,
                )
            )
        db.commit()
        # SL0002 + SL0003 regroupés en bundle (déjà en stock).
        BundleRepository(db).create_bundle(["SL0002", "SL0003"], "Palette", _user(factory))
        db.commit()
    finally:
        db.close()

    _login(client, username, password)
    page = client.get("/logistique")
    assert page.status_code == 200
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)

    response = client.post(
        "/logistique/delivery-note/create",
        data={
            "csrf_token": token,
            "serial[]": "SL0001",
            "bundle_serial[]": "BDL000001",
            "order_number": "CMD-2026-1",
            # « client » = menu déroulant strict (registre Fiche Client) : posté en _select.
            "logistique_sysfield_client_batch_select": "ACME",
        },
        follow_redirects=False,
    )
    assert response.status_code in (302, 303), response.text
    assert "/logistique/delivery-note/PL" in response.headers["location"]

    db = factory()
    try:
        # Les 3 produits (libre + les 2 du bundle) sont expédiés.
        for sn in ("SL0001", "SL0002", "SL0003"):
            product = db.query(Product).filter(Product.serial == sn).one()
            assert product.statut == SHIPPED_STATUS, sn
        note = DeliveryNoteRepository(db).find_by_serial("PL000001")
        assert note is not None
        assert note["product_count"] == 3
        assert note["bundle_count"] == 1
        assert note["bundles"][0]["serial"] == "BDL000001"
        assert note["bundles"][0]["count"] == 2
    finally:
        db.close()


def test_delivery_note_pdf_download_is_reachable(client, factory):
    """BUG-8 (recette prod) : GET /logistique/delivery-note/{serial}.pdf ne doit PAS
    être masqué par la route de détail {serial} (qui capturait « PL000001.pdf »
    extension comprise → find_by_serial('PL000001.PDF') → « introuvable »). Le
    téléchargement doit renvoyer un vrai PDF."""
    from app.domain.repositories import DeliveryNoteRepository

    username, password = _seed_user(factory)
    user = _user(factory)
    db = factory()
    try:
        note = DeliveryNoteRepository(db).create_from_entries(
            fields=[{"id": 1, "label": "Transporteur"}],
            entries=[
                {
                    "serial": "SN0001",
                    "product_family": "T4",
                    "sous_ensemble": "Tete",
                    "reference_code": "TP",
                    "reference_designation": "LED",
                    "bundle_serial": "",
                    "values": {"1": "DHL"},
                }
            ],
            user=user,
            order_number="CMD-1",
        )
        db.commit()
        serial = note.serial  # PL000001
    finally:
        db.close()

    _login(client, username, password)
    resp = client.get(f"/logistique/delivery-note/{serial}.pdf", follow_redirects=False)
    assert resp.status_code == 200, f"{resp.status_code} {resp.headers.get('location', '')}"
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.content[:5] == b"%PDF-"
