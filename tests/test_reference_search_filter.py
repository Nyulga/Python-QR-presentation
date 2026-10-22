"""Recherche + filtre par référence dans les listes Produits et Contrôle qualité (v2.47.0).

Vérifie que :
- la barre de recherche (`search`) matche le **code** de référence ET la **désignation**
  (via la sous-requête sur ``product_references``), en plus des colonnes produit ;
- le filtre déroulant (`reference_id`) restreint aux produits d'UNE référence ;
- ces deux comportements valent pour les Produits (``active_list`` /
  ``count_active_filtered``) ET le Contrôle qualité (``quality_candidates_filtered`` /
  ``count_quality_candidates``).

SQLite, aucun Docker requis (que des SELECT).
"""

from __future__ import annotations

import pytest

from app.domain.models import Category, Product, Reference
from app.domain.repositories.product import ProductRepository
from conftest import commercial_ref_id


@pytest.fixture()
def repo(db_session):
    return ProductRepository(db_session)


@pytest.fixture()
def seeded(db_session):
    category = Category(nom="Tête T4")
    db_session.add(category)
    db_session.flush()
    ref_a = Reference(
        sous_ensemble_id=category.id,
        code="TP458N",
        designation="Tête 4 spots LED CCT",
        commercial_reference_id=commercial_ref_id(db_session, "TP458N"),
        is_active=True,
    )
    ref_b = Reference(
        sous_ensemble_id=category.id,
        code="TP490N",
        designation="Tête 4 spots RVB",
        commercial_reference_id=commercial_ref_id(db_session, "TP490N"),
        is_active=True,
    )
    db_session.add_all([ref_a, ref_b])
    db_session.flush()
    # Deux produits sur ref_a, un sur ref_b, un sans référence.
    common = {"produit": "Tête T4", "statut": "Controle qualite", "sous_ensemble_id": category.id}
    db_session.add_all(
        [
            Product(serial="HH0001", reference_id=ref_a.id, **common),
            Product(serial="HH0002", reference_id=ref_a.id, **common),
            Product(serial="HH0003", reference_id=ref_b.id, **common),
            Product(serial="HH0004", reference_id=None, **common),
        ]
    )
    db_session.commit()
    return {"category_id": category.id, "ref_a": ref_a.id, "ref_b": ref_b.id}


def _serials(rows):
    return sorted(row["serial"] for row in rows)


# ── Produits ──────────────────────────────────────────────────────────────

def test_products_search_by_reference_code(repo, seeded):
    assert repo.count_active_filtered("TP458N") == 2
    assert _serials(repo.active_list("TP458N")) == ["HH0001", "HH0002"]


def test_products_search_by_reference_designation(repo, seeded):
    # Un mot de la désignation de ref_b uniquement.
    assert _serials(repo.active_list("RVB")) == ["HH0003"]


def test_products_filter_by_reference_id(repo, seeded):
    assert repo.count_active_filtered("", "", 0, seeded["ref_b"]) == 1
    assert _serials(repo.active_list("", 200, 0, "", 0, seeded["ref_a"])) == ["HH0001", "HH0002"]


def test_products_reference_search_ignores_unassigned(repo, seeded):
    # La recherche sur une référence ne remonte pas le produit sans référence.
    assert "HH0004" not in _serials(repo.active_list("TP"))


# ── Contrôle qualité ──────────────────────────────────────────────────────

def test_quality_search_by_reference_code(repo, seeded):
    assert repo.count_quality_candidates("TP458N") == 2
    assert _serials(repo.quality_candidates_filtered("TP458N")) == ["HH0001", "HH0002"]


def test_quality_filter_by_reference_id(repo, seeded):
    assert repo.count_quality_candidates("", "", 0, seeded["ref_b"]) == 1
    got = repo.quality_candidates_filtered("", "", 0, 50, 0, seeded["ref_b"])
    assert _serials(got) == ["HH0003"]


# ── Autres listes internes (stock/logistique, QC OK, non conformes, fin de fab) ──

def test_stock_passed_and_failed_lists_filter_by_reference(db_session, repo):
    """Le filtre référence est honoré par toutes les listes internes (v2.50.0)."""
    from app.domain.constants import NON_CONFORMING_STATUS, QUALITY_OK, STOCK_LOCATION
    from app.domain.models import QualityControl

    category = Category(nom="Tête T4")
    db_session.add(category)
    db_session.flush()
    ref_a = Reference(sous_ensemble_id=category.id, code="TP458N", designation="LED CCT", is_active=True,
                      commercial_reference_id=commercial_ref_id(db_session, "TP458N"))
    ref_b = Reference(sous_ensemble_id=category.id, code="TP490N", designation="RVB", is_active=True,
                      commercial_reference_id=commercial_ref_id(db_session, "TP490N"))
    db_session.add_all([ref_a, ref_b])
    db_session.flush()
    base = {"produit": "Tête T4", "sous_ensemble_id": category.id}
    # Stock : ref_a en stock (conforme), ref_b en stock aussi.
    db_session.add(Product(serial="ST0001", statut="Produit fabrique", emplacement=STOCK_LOCATION, reference_id=ref_a.id, **base))
    db_session.add(Product(serial="ST0002", statut="Produit fabrique", emplacement=STOCK_LOCATION, reference_id=ref_b.id, **base))
    # QC OK : ref_a.
    db_session.add(Product(serial="OK0001", statut="Produit fabrique", reference_id=ref_a.id, **base))
    db_session.add(QualityControl(serial="OK0001", resultat=QUALITY_OK))
    # Non conforme : ref_b.
    db_session.add(Product(serial="NC0001", statut=NON_CONFORMING_STATUS, reference_id=ref_b.id, **base))
    db_session.commit()

    assert repo.count_stock("", "", 0, ref_a.id) == 1
    assert _serials(repo.stock_list("", 100, 0, "", 0, ref_a.id)) == ["ST0001"]
    assert repo.count_quality_passed("", "", 0, ref_a.id) == 1
    assert _serials(repo.quality_passed_filtered("", "", 0, 50, 0, ref_a.id)) == ["OK0001"]
    assert repo.count_non_conforming("", "", 0, ref_b.id) == 1
    assert _serials(repo.non_conforming_filtered("", "", 0, 50, 0, ref_b.id)) == ["NC0001"]
    # Filtre sur l'autre référence → aucune correspondance croisée.
    assert repo.count_quality_passed("", "", 0, ref_b.id) == 0
