"""Tests d'intégration des upserts MySQL — INSERT … ON DUPLICATE KEY UPDATE.

Ces tests nécessitent Docker (MariaDB via testcontainers). Ils sont
automatiquement ignorés si Docker est absent (voir conftest_mariadb.py).

Ce que ces tests valident (A03) :
- upsert_admin : chemin INSERT (nouveau serial)
- upsert_admin : chemin UPDATE via ON DUPLICATE KEY (serial existant)
- upsert_operator : chemin INSERT (nouveau serial)
- Aucun doublon même après deux appels successifs avec le même serial
"""

from __future__ import annotations

# Enregistre les fixtures de conftest_mariadb.py (non-conftest) auprès de pytest.
pytest_plugins = ["conftest_mariadb"]


# ---------------------------------------------------------------------------
# upsert_admin
# ---------------------------------------------------------------------------


def test_upsert_admin_creates_product(mariadb_session):
    from app.domain.models import Product
    from app.domain.repositories.product import ProductRepository

    repo = ProductRepository(mariadb_session)
    repo.upsert_admin(
        {
            "serial": "UTEST-ADM-001",
            "produit": "Capteur Alpha",
            "statut": "Stock",
            "updated_by": "pytest",
        }
    )
    mariadb_session.commit()

    product = mariadb_session.scalar(
        __import__("sqlalchemy").select(Product).where(Product.serial == "UTEST-ADM-001")
    )
    assert product is not None
    assert product.produit == "Capteur Alpha"
    assert product.statut == "Stock"


def test_upsert_admin_updates_existing_product(mariadb_session):
    """ON DUPLICATE KEY UPDATE : le produit est modifié, pas dupliqué."""
    from sqlalchemy import func, select

    from app.domain.models import Product
    from app.domain.repositories.product import ProductRepository

    repo = ProductRepository(mariadb_session)

    # --- INSERT initial ---
    repo.upsert_admin(
        {
            "serial": "UTEST-ADM-002",
            "produit": "Capteur Initial",
            "statut": "Stock",
            "updated_by": "pytest",
        }
    )
    mariadb_session.commit()

    # --- UPDATE via ON DUPLICATE KEY ---
    repo.upsert_admin(
        {
            "serial": "UTEST-ADM-002",
            "produit": "Capteur Modifie",
            "statut": "Expedie",
            "emplacement": "Zone B",
            "updated_by": "pytest",
        }
    )
    mariadb_session.commit()

    product = mariadb_session.scalar(
        select(Product).where(Product.serial == "UTEST-ADM-002")
    )
    assert product.produit == "Capteur Modifie"
    assert product.statut == "Expedie"
    assert product.emplacement == "Zone B"

    # Vérifier l'absence de doublon (la contrainte UNIQUE doit tenir)
    count = mariadb_session.scalar(
        select(func.count()).where(Product.serial == "UTEST-ADM-002")
    )
    assert count == 1


def test_upsert_admin_restores_soft_deleted_product(mariadb_session):
    """ON DUPLICATE KEY UPDATE : deleted_at est remis à NULL par l'upsert."""
    from sqlalchemy import select, update

    from app.domain.models import Product, utc_now
    from app.domain.repositories.product import ProductRepository

    repo = ProductRepository(mariadb_session)

    repo.upsert_admin(
        {"serial": "UTEST-ADM-003", "produit": "Capteur Supprime", "statut": "Stock"}
    )
    mariadb_session.commit()

    # Soft-delete manuel
    mariadb_session.execute(
        update(Product)
        .where(Product.serial == "UTEST-ADM-003")
        .values(deleted_at=utc_now())
    )
    mariadb_session.commit()

    # L'upsert doit remettre deleted_at=NULL
    repo.upsert_admin(
        {"serial": "UTEST-ADM-003", "produit": "Capteur Restaure", "statut": "Stock"}
    )
    mariadb_session.commit()

    product = mariadb_session.scalar(
        select(Product).where(Product.serial == "UTEST-ADM-003")
    )
    assert product.deleted_at is None
    assert product.produit == "Capteur Restaure"


# ---------------------------------------------------------------------------
# upsert_operator
# ---------------------------------------------------------------------------


def test_upsert_operator_creates_product(mariadb_session):
    from sqlalchemy import select

    from app.domain.models import Product
    from app.domain.repositories.product import ProductRepository

    repo = ProductRepository(mariadb_session)
    repo.upsert_operator(
        {
            "serial": "UTEST-OPR-001",
            "produit": "Capteur Beta",
            "statut": "Stock",
            "updated_by": "operateur_test",
        }
    )
    mariadb_session.commit()

    product = mariadb_session.scalar(
        select(Product).where(Product.serial == "UTEST-OPR-001")
    )
    assert product is not None
    assert product.updated_by == "operateur_test"
