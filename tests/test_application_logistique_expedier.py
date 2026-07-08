"""Test unitaire du cas d'usage d'expédition (couche application).

Exercé SANS démarrer l'application ni MariaDB (SKILL §17) : une session SQLite en
mémoire + un produit fabriqué, on appelle ``expedier_produits`` et on vérifie
l'effet métier (statut « Expédié », journal d'audit, commit persistant).
"""

from __future__ import annotations

import pytest


@pytest.fixture()
def logi_env(sqlite_session_factory):
    """Session SQLite + un utilisateur admin + un produit prêt à expédier."""
    from app.domain.models import Product, User
    from app.domain.repositories import ProductRepository

    db = sqlite_session_factory()
    user = User(username="logi_op", role="admin", password_hash="x")
    db.add(user)
    product = Product(
        serial="EXP-001",
        produit="Module logistique",
        statut="Produit fabriqué",
        emplacement="Stock",
        client="Client A",
        date_fab="2026-06-01",
        ordre_fabrication="OF-1",
    )
    db.add(product)
    db.commit()
    try:
        yield db, ProductRepository(db), user
    finally:
        db.close()


def test_expedier_produits_ships_and_commits(logi_env):
    """Cas nominal : le produit passe « Expédié », le journal est écrit, tout est
    persisté par le commit interne au cas d'usage."""
    from app.application.logistique import expedier_produits
    from app.domain.models import Product, ProductLog

    db, products, user = logi_env
    count = expedier_produits(db, user, products, ["EXP-001"], "CMD-42")

    assert count == 1
    # expire_all : on relit depuis la BD pour prouver que le commit a bien persisté.
    db.expire_all()
    product = db.query(Product).filter_by(serial="EXP-001").one()
    assert product.statut == "Expédié"
    log = db.query(ProductLog).filter_by(action="products_shipped").one()
    assert log.serial == "*"


def test_expedier_produits_ignores_unknown_serial(logi_env):
    """Numéro inconnu : rien à expédier → count 0, aucun produit modifié."""
    from app.application.logistique import expedier_produits
    from app.domain.models import Product

    db, products, user = logi_env
    count = expedier_produits(db, user, products, ["NOPE-999"], "CMD-1")

    assert count == 0
    db.expire_all()
    product = db.query(Product).filter_by(serial="EXP-001").one()
    assert product.statut == "Produit fabriqué"
