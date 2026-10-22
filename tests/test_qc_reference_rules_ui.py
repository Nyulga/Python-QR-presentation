"""Règles QC scopées RÉFÉRENCE via l'écran de réglages (v2.62.0).

Vérifie que l'admin peut créer une règle QC au niveau d'une référence, et que le
résolveur cumule alors règles de sous-ensemble ET règles de référence
(coexistence), sans supprimer les contrôles du sous-ensemble.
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
    """Crée admin + famille + sous-ensemble + référence. Renvoie les ids."""
    from app.core.security import hash_password
    from app.domain.models import Category, ProductFamily, Reference, User

    db = factory()
    try:
        db.add(User(username="qc_admin", password_hash=hash_password("Sup3r-Secret-Pwd!"), role="admin"))
        family = ProductFamily(name="Famille A")
        db.add(family)
        db.flush()
        category = Category(nom="Sous-ensemble A", family_id=family.id)
        db.add(category)
        db.flush()
        ref = Reference(
            sous_ensemble_id=category.id,
            family_id=family.id,
            code="REF-001",
            designation="Variante lumineuse",
            commercial_reference_id=commercial_ref_id(db, "REF-001"),
            is_active=True,
            sort_order=1,
        )
        db.add(ref)
        db.commit()
        return {
            "family_id": family.id,
            "category_id": category.id,
            "category_nom": category.nom,
            "reference_id": ref.id,
        }
    finally:
        db.close()


def _login(client):
    r = client.post("/api/mobile/login", json={"username": "qc_admin", "password": "Sup3r-Secret-Pwd!"})
    assert r.status_code == 200, r.text


def _csrf(client, ids):
    page = client.get(
        f"/settings/quality-controls?product_family_id={ids['family_id']}&reference_id={ids['reference_id']}"
    )
    assert page.status_code == 200, page.text
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
    return page, token


@pytest.mark.slow
def test_reference_chip_rendered_on_qc_page(client, factory):
    ids = _seed(factory)
    _login(client)
    page, _ = _csrf(client, ids)
    # La puce de la référence apparaît (code + désignation).
    assert "REF-001" in page.text
    assert "Références" in page.text


@pytest.mark.slow
def test_live_added_controls_persist_on_save(client, factory):
    """Les contrôles ajoutés « en direct » (champs nc_*) sont créés au save du plan."""
    from app.domain.models import QualityControlRule

    ids = _seed(factory)
    _login(client)
    _, token = _csrf(client, ids)

    resp = client.post(
        "/settings/quality-controls",
        data={
            "csrf_token": token,
            "product_name": f"subset:{ids['category_id']}",
            "product_family_id": str(ids["family_id"]),
            "category_id": str(ids["category_id"]),
            # Deux contrôles ajoutés côté client (JS) dans une nouvelle étape.
            "nc_ids[]": ["nA", "nB"],
            "nc_label_nA": "Controle live A",
            "nc_step_order_nA": "1",
            "nc_step_name_nA": "Etape live",
            "nc_order_nA": "1",
            "nc_blocking_nA": "1",
            "nc_label_nB": "Controle live B",
            "nc_step_order_nB": "1",
            "nc_step_name_nB": "Etape live",
            "nc_order_nB": "2",
            # nc_blocking_nB absent = non bloquant (checkbox décochée non soumise).
        },
        follow_redirects=False,
    )
    assert resp.status_code in (302, 303), resp.text

    db = factory()
    try:
        rules = (
            db.query(QualityControlRule)
            .filter(QualityControlRule.sous_ensemble_id == ids["category_id"])
            .all()
        )
        labels = {r.label: r for r in rules}
        assert "Controle live A" in labels
        assert "Controle live B" in labels
        assert labels["Controle live A"].is_blocking is True
        assert labels["Controle live B"].is_blocking is False
        assert labels["Controle live A"].step_name == "Etape live"
    finally:
        db.close()


@pytest.mark.slow
def test_create_reference_rule_then_resolution_is_cumulative(client, factory):
    from app.domain.models import QualityControlRule
    from app.domain.repositories import QualityControlRuleRepository

    ids = _seed(factory)
    # Règle de sous-ensemble EXPLICITE (les contrôles par défaut ne sont plus
    # injectés — v2.64.0) : on teste le cumul sous-ensemble + référence.
    db0 = factory()
    try:
        from app.domain.models import QualityControlRule, User

        uid = db0.query(User).first().id
        db0.add(QualityControlRule(
            product_name=ids["category_nom"], product_family_id=ids["family_id"],
            sous_ensemble_id=ids["category_id"], label="Controle sous-ensemble",
            step_order=1, step_name="Etape 1", is_blocking=True, sort_order=1,
            is_active=True, created_by_user_id=uid,
        ))
        db0.commit()
    finally:
        db0.close()
    _login(client)
    _, token = _csrf(client, ids)

    resp = client.post(
        "/settings/quality-controls",
        data={
            "csrf_token": token,
            "product_name": f"reference:{ids['reference_id']}",
            "product_family_id": str(ids["family_id"]),
            "category_id": str(ids["category_id"]),
            "reference_id": str(ids["reference_id"]),
            "add_step_label": "Controle specifique reference",
            "add_step_order": "5",
            "add_step_name": "Etape reference",
            "add_step_blocking": "1",
        },
        follow_redirects=False,
    )
    assert resp.status_code in (302, 303), resp.text

    db = factory()
    try:
        # La règle est bien scopée référence (reference_id renseigné + sous_ensemble parent).
        rule = (
            db.query(QualityControlRule)
            .filter(QualityControlRule.reference_id == ids["reference_id"])
            .one()
        )
        assert rule.label == "Controle specifique reference"
        assert rule.sous_ensemble_id == ids["category_id"]

        # Résolution pour un produit portant cette référence : cumule la règle de
        # sous-ensemble + le contrôle propre à la référence.
        repo = QualityControlRuleRepository(db)
        rules = repo.active_for_product_ids(
            ids["category_id"], ids["family_id"], ids["category_nom"],
            reference_id=ids["reference_id"],
        )
        labels = [r["label"] for r in rules]
        assert "Controle specifique reference" in labels  # règle de référence
        assert "Controle sous-ensemble" in labels  # règle de sous-ensemble (cumul)

        # Sans la référence : sous-ensemble présent, contrôle réf. isolé (absent).
        labels_no_ref = [
            r["label"]
            for r in repo.active_for_product_ids(ids["category_id"], ids["family_id"], ids["category_nom"])
        ]
        assert "Controle sous-ensemble" in labels_no_ref
        assert "Controle specifique reference" not in labels_no_ref
    finally:
        db.close()
