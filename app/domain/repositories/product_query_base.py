"""Primitives de requête produit partagées (critères, jointures, comptage).

Couche : domaine (accès données). Module métier : produits — lecture.
Mixin de base réunissant les fragments SQL communs aux lectures produit :
critères de recherche (barre de recherche, filtres type/famille/référence),
sous-requête « référence », jointure qualité et comptage générique. Composé par
``ProductSearchQueryMixin`` (lectures générales) et ``ProductQualityListsMixin``
(listes orientées qualité) ; ``ProductQueryMixin`` (``product_query.py``) assemble
les deux à l'identique pour ses utilisateurs.

Extrait de l'ancien ``product_query.py`` — déplacement pur, comportement inchangé.
"""

from __future__ import annotations

from sqlalchemy import func, or_, select

from app.domain.constants import UNASSIGNED_PRODUCT
from app.domain.models import (
    Category,
    Product,
    ProductFamily,
    QualityControl,
    Reference,
)


class ProductQueryBaseMixin:
    """Fragments SQL partagés. Requiert ``self.db`` (Session), fourni par l'hôte."""

    def _count(self, *criteria) -> int:  # type: ignore[no-untyped-def]
        return int(self.db.scalar(select(func.count()).select_from(Product).where(*criteria)) or 0)

    @staticmethod
    def _reference_text_match(pattern: str):  # type: ignore[no-untyped-def]
        """Sous-requête : produits dont la référence (code OU désignation) matche.

        Permet d'inclure la recherche par référence/désignation dans la barre de
        recherche produit (v2.47.0) sans jointure dans la requête principale — la
        table ``product_references`` est petite, la sous-requête reste peu coûteuse.
        """
        return Product.reference_id.in_(
            select(Reference.id).where(
                or_(Reference.code.like(pattern), Reference.designation.like(pattern))
            )
        )

    @staticmethod
    def _active_search_criteria(
        search: str = "",
        product_type: str | int = "",
        product_family_id: int = 0,
        reference_id: int = 0,
    ):  # type: ignore[no-untyped-def]
        criteria = [Product.deleted_at.is_(None)]
        query = str(search or "").strip()
        if query:
            pattern = f"%{query}%"
            criteria.append(
                or_(
                    Product.serial.like(pattern),
                    Product.produit.like(pattern),
                    Product.statut.like(pattern),
                    Product.client.like(pattern),
                    Product.date_fab.like(pattern),
                    Product.updated_by.like(pattern),
                    ProductQueryBaseMixin._reference_text_match(pattern),
                )
            )
        try:
            clean_product_type_id = int(str(product_type or "0").strip() or "0")
        except ValueError:
            clean_product_type_id = 0
        if clean_product_type_id:
            criteria.append(Product.sous_ensemble_id == clean_product_type_id)
        clean_family_id = int(product_family_id or 0)
        if clean_family_id:
            criteria.append(Product.product_family_id == clean_family_id)
        clean_reference_id = int(reference_id or 0)
        if clean_reference_id:
            criteria.append(Product.reference_id == clean_reference_id)
        return criteria

    @staticmethod
    def _quality_list_criteria(
        search: str = "",
        product_type: str | int = "",
        product_family_id: int = 0,
        reference_id: int = 0,
    ):  # type: ignore[no-untyped-def]
        criteria = [
            Product.deleted_at.is_(None),
            Product.produit != UNASSIGNED_PRODUCT,
            Product.produit.notlike("Article non cr%"),
            Product.produit.notlike("Sous-ensemble non cr%"),
        ]
        query = str(search or "").strip()
        if query:
            pattern = f"%{query}%"
            criteria.append(
                or_(
                    Product.serial.like(pattern),
                    Product.produit.like(pattern),
                    Product.statut.like(pattern),
                    Product.client.like(pattern),
                    Product.date_fab.like(pattern),
                    Product.updated_by.like(pattern),
                    ProductQueryBaseMixin._reference_text_match(pattern),
                )
            )
        try:
            clean_product_type_id = int(str(product_type or "0").strip() or "0")
        except ValueError:
            clean_product_type_id = 0
        if clean_product_type_id:
            criteria.append(Product.sous_ensemble_id == clean_product_type_id)
        clean_family_id = int(product_family_id or 0)
        if clean_family_id:
            criteria.append(Product.product_family_id == clean_family_id)
        clean_reference_id = int(reference_id or 0)
        if clean_reference_id:
            criteria.append(Product.reference_id == clean_reference_id)
        return criteria

    def _quality_join(self, statement):  # type: ignore[no-untyped-def]
        return (
            statement.outerjoin(Category, Product.sous_ensemble_id == Category.id)
            .outerjoin(ProductFamily, Product.product_family_id == ProductFamily.id)
            .outerjoin(QualityControl, Product.serial == QualityControl.serial)
        )
