"""Cas d'usage : références du catalogue (enregistrement, suppression, archivage).

Couche : application. Module métier : catalogue — références (3e niveau).
Portent la transaction des mutations de références. La suppression valide si
supprimée, sinon annule (garde-fou : référence utilisée par produits/champs/règles).

Effets de bord : écritures BD (références, journal) + commit/rollback.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.domain.repositories import (
    CategoryRepository,
    ProductFieldRepository,
    ProductLogger,
    ReferenceRepository,
)
from app.domain.services import ProductCatalogService


def _reference_catalog(db: Session) -> ProductCatalogService:
    """Service catalogue équipé du repo références (CRUD du référentiel)."""
    return ProductCatalogService(
        CategoryRepository(db),
        ProductFieldRepository(db),
        ProductLogger(db),
        ReferenceRepository(db),
    )


def enregistrer_references(db: Session, form, user) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    """Ajoute / met à jour des références du sous-ensemble courant."""
    result = _reference_catalog(db).save_product_references(form, user)
    db.commit()
    return result


def supprimer_reference(db: Session, form, user) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    """Supprime une référence ; commit si supprimée, rollback sinon (utilisée)."""
    result = _reference_catalog(db).delete_product_reference(
        ProductCatalogService._to_int(form.get("reference_id", "0")),
        user,
    )
    if result["deleted"]:
        db.commit()
    else:
        db.rollback()
    return result


def archiver_reference(db: Session, form, user) -> tuple[bool, bool]:  # type: ignore[no-untyped-def]
    """Archive (is_active=0) ou réactive (=1) une référence, puis commit.

    Retour : ``(changed, is_active)`` — ``changed`` faux si la référence est
    introuvable ; ``is_active`` = état demandé (sert au message de la route).
    """
    reference_id = ProductCatalogService._to_int(form.get("reference_id", "0"))
    # Bascule : reference_active=1 réactive, 0 archive (input caché du template).
    is_active = ProductCatalogService._is_truthy(form.get("reference_active", "0"))
    changed = _reference_catalog(db).set_reference_active(reference_id, is_active, user)
    db.commit()
    return changed, is_active
