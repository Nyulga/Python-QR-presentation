"""Export XLS + vue imprimable de la VUE PRODUITS FILTRÉE (Lot 3).

Vérifie que ``GET /products/export`` et ``GET /products/print`` :
- respectent les filtres de la page Produits (q, famille, sous-ensemble, référence) ;
- suivent les colonnes configurées de l'utilisateur (dont champs personnalisés) ;
- enrichissent Réf/Désignation + valeurs personnalisées ;
- excluent la colonne « Action » (UI seule) ;
- sont réservés aux rôles admin ;
- l'export est bien un flux (générateur paresseux, pas de matérialisation).

TestClient SANS lifespan (override SQLite), comme les autres tests de routes.
"""

from __future__ import annotations

import importlib
import types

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


def _seed_user(factory, username, role="admin", password="Sup3r-Secret-Pwd!"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        user = User(username=username, password_hash=hash_password(password), role=role)
        db.add(user)
        db.commit()
        return user.id, username, password
    finally:
        db.close()


def _login(client, username, password):
    r = client.post("/api/mobile/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text


def _seed_catalog(factory):
    """Deux familles / sous-ensembles / références + produits, pour les filtres.

    Renvoie un dictionnaire d'ids utiles aux assertions de filtre.
    """
    from app.domain.models import (
        Category,
        Product,
        ProductFamily,
        Reference,
    )

    db = factory()
    try:
        fam_a = ProductFamily(name="Famille A")
        fam_b = ProductFamily(name="Famille B")
        db.add_all([fam_a, fam_b])
        db.flush()
        cat_tete = Category(nom="Tete", family_id=fam_a.id)
        cat_rallonge = Category(nom="Rallonge", family_id=fam_b.id)
        db.add_all([cat_tete, cat_rallonge])
        db.flush()
        ref_tpn = Reference(
            sous_ensemble_id=cat_tete.id, family_id=fam_a.id, code="TPN52",
            designation="Tete T4 CCT",
            commercial_reference_id=commercial_ref_id(db, "TPN52"),
        )
        ref_ral = Reference(
            sous_ensemble_id=cat_rallonge.id, family_id=fam_b.id, code="RAL10",
            designation="Rallonge courte",
            commercial_reference_id=commercial_ref_id(db, "RAL10"),
        )
        db.add_all([ref_tpn, ref_ral])
        db.flush()
        # 2 produits famille A / sous-ensemble Tete / réf TPN52
        db.add_all(
            [
                Product(
                    serial="AA0001", produit="Tete", statut="Stock", client="ACME",
                    sous_ensemble_id=cat_tete.id, product_family_id=fam_a.id,
                    reference_id=ref_tpn.id,
                ),
                Product(
                    serial="AA0002", produit="Tete", statut="Stock", client="ACME",
                    sous_ensemble_id=cat_tete.id, product_family_id=fam_a.id,
                    reference_id=ref_tpn.id,
                ),
                # 1 produit famille B / sous-ensemble Rallonge / réf RAL10
                Product(
                    serial="BB0001", produit="Rallonge", statut="Stock", client="ZENITH",
                    sous_ensemble_id=cat_rallonge.id, product_family_id=fam_b.id,
                    reference_id=ref_ral.id,
                ),
            ]
        )
        db.commit()
        return {
            "fam_a": fam_a.id, "fam_b": fam_b.id,
            "cat_tete": cat_tete.id, "cat_rallonge": cat_rallonge.id,
            "ref_tpn": ref_tpn.id, "ref_ral": ref_ral.id,
        }
    finally:
        db.close()


# ─────────────────────────── Export XLS ───────────────────────────

def test_export_requires_admin_role(client, factory):
    _, username, password = _seed_user(factory, "op1", role="operateur")
    _login(client, username, password)
    assert client.get("/products/export").status_code == 403


def test_export_respects_family_filter(client, factory):
    _, username, password = _seed_user(factory, "adm")
    _login(client, username, password)
    ids = _seed_catalog(factory)

    # Sans filtre : les 3 produits.
    full = client.get("/products/export")
    assert full.status_code == 200
    assert "AA0001" in full.text and "AA0002" in full.text and "BB0001" in full.text

    # Filtre famille A : seuls AA0001/AA0002.
    filtered = client.get("/products/export", params={"product_family": ids["fam_a"]})
    assert filtered.status_code == 200
    assert "AA0001" in filtered.text and "AA0002" in filtered.text
    assert "BB0001" not in filtered.text


def test_export_respects_reference_and_type_and_search(client, factory):
    _, username, password = _seed_user(factory, "adm")
    _login(client, username, password)
    ids = _seed_catalog(factory)

    by_ref = client.get("/products/export", params={"reference": ids["ref_ral"]})
    assert "BB0001" in by_ref.text and "AA0001" not in by_ref.text

    by_type = client.get("/products/export", params={"product_type": ids["cat_tete"]})
    assert "AA0001" in by_type.text and "BB0001" not in by_type.text

    by_q = client.get("/products/export", params={"q": "ZENITH"})
    assert "BB0001" in by_q.text and "AA0001" not in by_q.text


def test_export_enriches_reference_and_excludes_action_column(client, factory):
    _, username, password = _seed_user(factory, "adm")
    _login(client, username, password)
    _seed_catalog(factory)

    resp = client.get("/products/export")
    assert resp.status_code == 200
    # Réf + désignation résolues depuis le catalogue.
    assert "TPN52" in resp.text and "Tete T4 CCT" in resp.text
    assert "RAL10" in resp.text and "Rallonge courte" in resp.text
    # La colonne « Action » (UI seule) n'a pas d'entête dans l'export.
    assert "<th>Action</th>" not in resp.text
    # Réponse en flux (téléchargement XLS).
    assert "attachment" in resp.headers.get("content-disposition", "")


def test_export_follows_custom_column_config(client, factory):
    """Un champ personnalisé visible apparaît ; une colonne masquée disparaît."""
    import json

    from app.domain.models import (
        ProductCustomField,
        ProductCustomFieldValue,
        UserDashboardLayout,
    )
    from app.domain.repositories import (
        AppSettingRepository,
        ProductFieldRepository,
        TableColumnLayoutRepository,
    )

    user_id, username, password = _seed_user(factory, "adm")
    _login(client, username, password)
    _seed_catalog(factory)

    # Champ personnalisé global (colonne de tableau) + une valeur sur AA0001.
    db = factory()
    try:
        field = ProductCustomField(
            field_key="couleur", label="Couleur", field_type="text",
            is_active=True, show_in_table=True, category_id=None, reference_id=None,
        )
        db.add(field)
        db.flush()
        from app.domain.models import Product

        aa1 = db.query(Product).filter_by(serial="AA0001").first()
        db.add(ProductCustomFieldValue(product_id=aa1.id, field_id=field.id, value="Rouge"))

        # Config colonnes : ne garder visibles que serial + le champ perso (client masqué).
        # Insertion directe de la préférence (l'upsert MySQL de save_columns ne se
        # compile pas sous SQLite ; on écrit le layout_json que save_columns produit).
        settings_repo = AppSettingRepository(db)
        field_repo = ProductFieldRepository(db)
        defaults = TableColumnLayoutRepository.product_columns(
            settings_repo.product_field_labels(),
            field_repo.table_fields(),
            settings_repo.ui_texts(),
        )
        keep = {"serial", "action", f"custom_{field.id}"}
        layout = [{"id": c["id"], "visible": c["id"] in keep} for c in defaults]
        db.add(
            UserDashboardLayout(
                user_id=user_id,
                page_name=TableColumnLayoutRepository._page_name(
                    TableColumnLayoutRepository.TABLE_PRODUCTS
                ),
                layout_json=json.dumps(layout, ensure_ascii=False),
            )
        )
        db.commit()
    finally:
        db.close()

    resp = client.get("/products/export")
    assert resp.status_code == 200
    # Le champ perso est une colonne et sa valeur est exportée.
    assert "<th>Couleur</th>" in resp.text
    assert "Rouge" in resp.text
    # La colonne « Client » masquée n'apparaît pas (valeur ACME absente).
    assert "ACME" not in resp.text


def test_iter_export_cells_is_lazy_generator(factory):
    """L'export est un générateur (flux), pas une liste matérialisée (audit A02)."""
    from app.application.product_export import (
        data_columns,
        iter_product_export_cells,
        resolve_visible_product_columns,
    )

    user_id, _, _ = _seed_user(factory, "adm")
    _seed_catalog(factory)
    db = factory()
    try:
        columns = data_columns(resolve_visible_product_columns(db, user_id))
        gen = iter_product_export_cells(db, "", 0, 0, 0, columns)
        assert isinstance(gen, types.GeneratorType)
        rows = list(gen)
        assert len(rows) == 3  # les 3 produits seedés
    finally:
        db.close()


# ─────────────────────────── Vue imprimable ───────────────────────────

def test_print_requires_admin_role(client, factory):
    _, username, password = _seed_user(factory, "op1", role="operateur")
    _login(client, username, password)
    assert client.get("/products/print").status_code == 403


def test_print_renders_filtered_rows(client, factory):
    _, username, password = _seed_user(factory, "adm")
    _login(client, username, password)
    ids = _seed_catalog(factory)

    resp = client.get("/products/print", params={"product_family": ids["fam_a"]})
    assert resp.status_code == 200
    assert "AA0001" in resp.text and "BB0001" not in resp.text
    # Bouton d'impression + JS externe (CSP : pas de JS inline).
    assert "data-print-trigger" in resp.text
    assert "/static/js/product-print.js" in resp.text
    # Réf enrichie visible dans la vue imprimable.
    assert "TPN52" in resp.text


def test_print_truncation_banner(client, factory, monkeypatch):
    """Au-delà de la borne, un avertissement de troncature s'affiche."""
    import app.web.routes.product as product_routes

    _, username, password = _seed_user(factory, "adm")
    _login(client, username, password)
    _seed_catalog(factory)  # 3 produits

    monkeypatch.setattr(product_routes, "PRODUCTS_PRINT_MAX_ROWS", 2)
    resp = client.get("/products/print")
    assert resp.status_code == 200
    # 2 lignes rendues, avertissement présent (3 > 2).
    assert "Aperçu limité" in resp.text
