"""Mapper produit : conversion d'une entite Product en dict serialisable."""

from __future__ import annotations

from typing import Any

from app.domain.models import Product


def product_dict(product: Product | None) -> dict[str, Any] | None:
    if product is None:
        return None
    return {
        "id": product.id,
        "serial": product.serial,
        "product_family_id": product.product_family_id,
        "sous_ensemble_id": product.sous_ensemble_id,
        "reference_id": product.reference_id,
        "produit": product.produit,
        "statut": product.statut,
        "emplacement": product.emplacement,
        "client": product.client,
        "date_fab": product.date_fab,
        "ordre_fabrication": product.ordre_fabrication,
        "order_number": product.order_number,
        "facture": bool(product.facture),
        "date_facturation": product.date_facturation,
        "commentaire": product.commentaire,
        "updated_by": product.updated_by,
        "created_by_user_id": product.created_by_user_id,
        "updated_by_user_id": product.updated_by_user_id,
        "created_at": product.created_at,
        "updated_at": product.updated_at,
        "deleted_at": product.deleted_at,
    }
