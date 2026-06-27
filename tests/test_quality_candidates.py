"""Caractérisation de ProductRepository.quality_candidates (audit A13).

Verrouille le comportement observable AVANT de pousser le filtre métier dans la
requête SQL (au lieu d'un post-filtre Python sur `limit×2` lignes) :

- exclut les produits non affectés / "Article non cr…" / "Sous-ensemble non cr…"
  / le sentinel ;
- exclut les produits en corbeille (`deleted_at`) ;
- exclut les produits dont le QC est déjà OK ;
- respecte `limit` et l'ordre (updated_at desc, id desc).

Tourne sur SQLite (que des SELECT) — aucun Docker requis.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.domain.constants import (
    MISSING_ARTICLE_SENTINEL,
    QUALITY_OK,
    UNASSIGNED_PRODUCT,
)
from app.domain.models import Product, QualityControl
from app.domain.repositories.product import ProductRepository


@pytest.fixture()
def repo(db_session):
    return ProductRepository(db_session)


def _add_product(session, *, serial, produit, statut="Controle qualite", deleted=False, minutes=0):
    base = datetime(2026, 6, 1, 12, 0, 0, tzinfo=timezone.utc)
    product = Product(
        serial=serial,
        produit=produit,
        statut=statut,
        updated_at=base + timedelta(minutes=minutes),
        deleted_at=base if deleted else None,
    )
    session.add(product)
    return product


def test_quality_candidates_excludes_missing_and_deleted_and_ok(db_session, repo):
    # Candidat valide.
    _add_product(db_session, serial="AA0001", produit="Caisson Muza", minutes=10)
    # Exclus : non affecté / article non créé / sous-ensemble non créé / sentinel.
    _add_product(db_session, serial="AA0002", produit=UNASSIGNED_PRODUCT)
    _add_product(db_session, serial="AA0003", produit="Article non cree")
    _add_product(db_session, serial="AA0004", produit="Sous-ensemble non cree")
    _add_product(db_session, serial="AA0005", produit=MISSING_ARTICLE_SENTINEL)
    # Exclu : en corbeille.
    _add_product(db_session, serial="AA0006", produit="Tete Muza", deleted=True)
    # Exclu : QC déjà OK.
    _add_product(db_session, serial="AA0007", produit="Pied Muza", minutes=5)
    db_session.add(QualityControl(serial="AA0007", resultat=QUALITY_OK))
    db_session.commit()

    serials = [c["serial"] for c in repo.quality_candidates()]
    assert serials == ["AA0001"]


def test_quality_candidates_includes_product_with_non_ok_qc(db_session, repo):
    _add_product(db_session, serial="BB0001", produit="Caisson Muza")
    db_session.add(QualityControl(serial="BB0001", resultat="en_attente"))
    db_session.commit()

    serials = [c["serial"] for c in repo.quality_candidates()]
    assert serials == ["BB0001"]


def test_quality_candidates_orders_recent_first_and_respects_limit(db_session, repo):
    for i in range(5):
        _add_product(
            db_session,
            serial=f"CC{i:04d}",
            produit=f"Sous-ensemble {i}",
            minutes=i,  # minutes croissantes -> CC0004 le plus récent
        )
    db_session.commit()

    result = repo.quality_candidates(limit=3)
    serials = [c["serial"] for c in result]
    # Ordre updated_at desc : les 3 plus récents.
    assert serials == ["CC0004", "CC0003", "CC0002"]
    assert len(result) == 3
