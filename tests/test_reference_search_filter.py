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
        is_active=True,
    )
    ref_b = Reference(
        sous_ensemble_id=category.id,
        code="TP490N",
        designation="Tête 4 spots RVB",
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
