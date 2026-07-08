"""Tests unitaires des cas d'usage de fin de fabrication (couche application).

Exercés SANS démarrer l'application ni MariaDB (SKILL §17) : session SQLite en
mémoire + produits fabriqués. La validation complète des fiches
(``valider_fiches_fabrication``) est couverte en intégration par
``test_manufacturing_sheets`` (route ``/fin-fabrication/save``) ; ici on cible la
mise en stock, le bundle fin de fab et la suppression de fiche.
"""

from __future__ import annotations

import pytest


class _FakeForm:
    """Formulaire minimal (aucun champ personnalisé saisi) : ``.get`` renvoie vide."""

    def get(self, _key, default=""):
        return default

    def getlist(self, _key):
        return []


@pytest.fixture()
def stock_env(sqlite_session_factory):
    """Session SQLite + un utilisateur + un produit fabriqué prêt pour le stock."""
    from app.domain.constants import FINISHED_MANUFACTURING_STATUS
    from app.domain.models import Product, User

    db = sqlite_session_factory()
    user = User(username="fab_op", role="admin", password_hash="x")
    db.add(user)
    db.add(
        Product(
            serial="FAB-001",
            produit="Module",
            statut=FINISHED_MANUFACTURING_STATUS,
            emplacement="Atelier",
            date_fab="2026-06-01",
            ordre_fabrication="OF-1",
        )
    )
    db.commit()
    try:
        yield db, user
    finally:
        db.close()


def test_mettre_en_stock_moves_finished_product(stock_env):
    from app.application.manufacturing import mettre_en_stock
    from app.domain.constants import STOCK_LOCATION
    from app.domain.models import Product

    db, user = stock_env
    count, errors = mettre_en_stock(db, _FakeForm(), user, ["FAB-001"])

    assert count == 1
    assert errors == []
    db.expire_all()
    assert db.query(Product).filter_by(serial="FAB-001").one().emplacement == STOCK_LOCATION


def test_mettre_en_stock_rejects_incomplete_sheet(sqlite_session_factory):
    """Produit sans date/ordre de fab : refusé (erreur), rien mis en stock."""
    from app.application.manufacturing import mettre_en_stock
    from app.domain.constants import FINISHED_MANUFACTURING_STATUS
    from app.domain.models import Product, User

    db = sqlite_session_factory()
    try:
        user = User(username="fab_op2", role="admin", password_hash="x")
        db.add(user)
        db.add(
            Product(serial="FAB-002", produit="M", statut=FINISHED_MANUFACTURING_STATUS, emplacement="Atelier")
        )
        db.commit()
        count, errors = mettre_en_stock(db, _FakeForm(), user, ["FAB-002"])
        assert count == 0
        assert errors and "incomplete" in errors[0]
    finally:
        db.close()


def test_creer_bundle_fin_fab_groups_and_stocks(stock_env):
    from app.application.manufacturing import creer_bundle_fin_fab
    from app.domain.constants import STOCK_LOCATION
    from app.domain.models import Product

    db, user = stock_env
    result = creer_bundle_fin_fab(db, _FakeForm(), user, ["FAB-001"], "Palette A")

    assert result.statut == "ok"
    assert result.bundle_serial
    assert result.count == 1
    db.expire_all()
    assert db.query(Product).filter_by(serial="FAB-001").one().emplacement == STOCK_LOCATION


def test_creer_bundle_fin_fab_no_eligible_product(stock_env):
    """Aucun produit éligible → statut aucun_valide, pas de bundle."""
    from app.application.manufacturing import creer_bundle_fin_fab

    db, user = stock_env
    result = creer_bundle_fin_fab(db, _FakeForm(), user, ["INCONNU-999"], "Palette")
    assert result.statut == "aucun_valide"
    assert result.bundle_serial == ""


def test_supprimer_fiche_fabrication_absent_returns_none(stock_env):
    from app.application.manufacturing import supprimer_fiche_fabrication

    db, user = stock_env
    assert supprimer_fiche_fabrication(db, user, "FICHE-INEXISTANTE") is None
