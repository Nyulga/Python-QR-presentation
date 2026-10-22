"""Filet d'intégration de ProductSaveService.persist (audit A09 phase 2).

Le cœur de sauvegarde produit (upsert admin/opérateur + champs personnalisés +
journalisation + reset QC) passe par ``INSERT … ON DUPLICATE KEY UPDATE``
(dialecte MySQL) : non exécutable sur SQLite (cf. A03). Ces tests le verrouillent
contre une vraie MariaDB (testcontainers) — **auto-skip sans Docker**.

But : garantir que la mutualisation web/mobile de ``persist`` préserve le
comportement (action created/updated/assigned, message admin/opérateur, reset QC
quand le sous-ensemble change) AVANT de recâbler les deux routes.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import func, select

from app.domain.constants import QUALITY_OK, QUALITY_PENDING, UNASSIGNED_PRODUCT
from app.domain.models import Category, Product, ProductLog, QualityControl, Reference, User
from app.domain.product_save import ProductSaveCommand, ProductSaveService
from conftest import commercial_ref_id

pytest_plugins = ["conftest_mariadb"]


@pytest.fixture()
def user(mariadb_session):
    # Username unique : persist() commit, et le conteneur MariaDB est partagé
    # entre les tests (pas de rollback du commit) → éviter le doublon de username.
    import uuid

    u = User(username=f"audit-a09-{uuid.uuid4().hex[:8]}", password_hash="x", role="admin")
    mariadb_session.add(u)
    mariadb_session.flush()
    return u


def _command(user, **overrides):
    params = {
        "serial": "PSAVE-001",
        "product_name": "Caisson Muza",
        "product_category_id": None,
        "product_family_id": None,
        "status_value": "Controle qualite",
        "emplacement_value": "",
        "client_value": "",
        "date_fab_value": "",
        "ordre_fabrication_value": "",
        "commentaire": "",
        "is_admin": True,
        "user": user,
        "custom_form_values": {},
    }
    params.update(overrides)
    return ProductSaveCommand(**params)


def test_persist_creates_product(mariadb_session, user):
    service = ProductSaveService(mariadb_session)
    result = service.persist(_command(user, serial="PSAVE-001"))

    assert result.action == "created"
    assert result.message == "Produit enregistre."
    product = mariadb_session.scalar(
        select(Product).where(Product.serial == "PSAVE-001")
    )
    assert product is not None
    assert product.produit == "Caisson Muza"


def test_persist_updates_existing_product(mariadb_session, user):
    service = ProductSaveService(mariadb_session)
    service.persist(_command(user, serial="PSAVE-002", product_name="Caisson Muza"))
    result = service.persist(
        _command(user, serial="PSAVE-002", product_name="Tete Muza", commentaire="maj")
    )

    assert result.action == "updated"
    product = mariadb_session.scalar(select(Product).where(Product.serial == "PSAVE-002"))
    assert product.produit == "Tete Muza"
    assert product.commentaire == "maj"


def test_persist_operator_message(mariadb_session, user):
    service = ProductSaveService(mariadb_session)
    result = service.persist(_command(user, serial="PSAVE-003", is_admin=False))
    assert result.message == "Produit cree / mis a jour par operateur."


def test_persist_assigns_and_resets_quality_when_subset_changes(mariadb_session, user):
    service = ProductSaveService(mariadb_session)
    # Produit existant non affecté + un contrôle qualité OK.
    service.persist(_command(user, serial="PSAVE-004", product_name=UNASSIGNED_PRODUCT))
    mariadb_session.add(
        QualityControl(serial="PSAVE-004", resultat=QUALITY_OK, completed_steps=3, total_steps=3)
    )
    mariadb_session.commit()

    result = service.persist(_command(user, serial="PSAVE-004", product_name="Caisson Muza"))

    # Passage de "non affecté" à un vrai sous-ensemble → action "assigned".
    assert result.action == "assigned"
    # Le sous-ensemble a changé → le contrôle qualité est réinitialisé.
    qc = mariadb_session.scalar(
        select(QualityControl).where(QualityControl.serial == "PSAVE-004")
    )
    assert qc.resultat == QUALITY_PENDING


def _affectation_log_count(session, serial: str) -> int:
    return session.scalar(
        select(func.count())
        .select_from(ProductLog)
        .where(ProductLog.serial == serial, ProductLog.action == "affectation_modifiee")
    )


def test_persist_logs_affectation_modifiee_when_reference_changes(mariadb_session, user):
    """Verrouillage : changer la référence d'un produit déjà affecté trace un log
    dédié ``affectation_modifiee`` (exigence PO) ; la première affectation non."""
    tag = uuid.uuid4().hex[:8]
    category = Category(nom=f"Tete T4 {tag}")
    mariadb_session.add(category)
    mariadb_session.flush()
    ref_a = Reference(sous_ensemble_id=category.id, code=f"TPN-A-{tag}", designation="Version A",
                      commercial_reference_id=commercial_ref_id(mariadb_session, f"TPN-A-{tag}"))
    ref_b = Reference(sous_ensemble_id=category.id, code=f"TPN-B-{tag}", designation="Version B",
                      commercial_reference_id=commercial_ref_id(mariadb_session, f"TPN-B-{tag}"))
    mariadb_session.add_all([ref_a, ref_b])
    mariadb_session.flush()

    service = ProductSaveService(mariadb_session)
    serial = f"PSAVE-REF-{tag}"

    # 1) Première affectation (réf A) : PAS de trace de modification d'affectation.
    service.persist(
        _command(
            user,
            serial=serial,
            product_name=category.nom,
            product_category_id=category.id,
            reference_id=ref_a.id,
        )
    )
    assert _affectation_log_count(mariadb_session, serial) == 0

    # 2) Changement de référence A → B sur un produit déjà affecté : 1 trace.
    service.persist(
        _command(
            user,
            serial=serial,
            product_name=category.nom,
            product_category_id=category.id,
            reference_id=ref_b.id,
        )
    )
    assert _affectation_log_count(mariadb_session, serial) == 1
    product = mariadb_session.scalar(select(Product).where(Product.serial == serial))
    assert product.reference_id == ref_b.id
