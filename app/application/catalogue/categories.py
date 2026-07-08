"""Cas d'usage : familles et sous-ensembles du catalogue (enregistrement, suppression).

Couche : application. Module métier : catalogue.
Portent la transaction des mutations de catégories/familles. La suppression valide
la transaction si l'élément a été supprimé, sinon l'annule (garde-fou : élément
utilisé) et renvoie le résultat pour le message de la route.

Effets de bord : écritures BD (catalogue, journal) + commit/rollback.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.domain.repositories import (
    CategoryRepository,
    ProductFieldRepository,
    ProductLogger,
)
from app.domain.services import ProductCatalogService


def _catalog(db: Session) -> ProductCatalogService:
    return ProductCatalogService(
        CategoryRepository(db),
        ProductFieldRepository(db),
        ProductLogger(db),
    )


def enregistrer_categories(db: Session, form, user) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    """Enregistre les sous-ensembles/familles saisis (renommages, ajouts, suppressions).

    Retour : le dict de résultat du service (compteurs renamed/new/deleted + blocked).
    """
    result = _catalog(db).save_product_categories(form, user)
    db.commit()
    return result


def supprimer_categorie(db: Session, form, user) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    """Supprime un sous-ensemble ; commit si supprimé, rollback sinon (utilisé)."""
    result = _catalog(db).delete_product_category(
        ProductCatalogService._to_int(form.get("category_id", "0")),
        user,
    )
    if result["deleted"]:
        db.commit()
    else:
        db.rollback()
    return result


def supprimer_famille(db: Session, form, user) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    """Supprime une famille (Produit) ; commit si supprimée, rollback sinon (non vide)."""
    result = _catalog(db).delete_product_family(
        ProductCatalogService._to_int(form.get("family_id", "0")),
        user,
    )
    if result["deleted"]:
        db.commit()
    else:
        db.rollback()
    return result
