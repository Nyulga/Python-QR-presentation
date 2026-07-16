"""Export des fiches produit (iterateur + liste materialisee)."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import aliased

from app.domain.constants import (
    UNASSIGNED_PRODUCT,
)
from app.domain.models import (
    Category,
    Product,
    ProductFamily,
    User,
)
from app.domain.repositories.product_mapper import product_dict
from app.domain.repositories.product_query_base import ProductQueryBaseMixin


class ProductExportMixin:
    """Export des fiches produit (iterateur + liste materialisee)."""

    def export_active_filtered_iter(
        self,
        search: str = "",
        product_type: str | int = "",
        product_family_id: int = 0,
        reference_id: int = 0,
        batch_size: int = 1000,
    ) -> Iterator[dict[str, Any]]:
        """Itère les produits actifs **filtrés** par lots, sans tout charger en RAM.

        Variante filtrée d'``export_rows_iter`` : applique exactement les mêmes
        critères que la page Produits (``_active_search_criteria`` : recherche
        texte, sous-ensemble, famille, référence) et lit la base par paquets
        (``LIMIT/OFFSET``) pour borner la mémoire sur les gros exports (audit A02).
        Chaque ligne a la **même forme** que ``active_list`` (mêmes clés) afin que
        l'enrichissement Réf/Désignation + valeurs personnalisées et le rendu des
        colonnes soient identiques à l'affichage. Tri ``Product.id`` décroissant,
        comme l'affichage. Lecture seule.
        """
        updated_user = aliased(User)
        criteria = ProductQueryBaseMixin._active_search_criteria(
            search, product_type, product_family_id, reference_id
        )
        base_stmt = (
            select(
                Product,
                updated_user.username.label("updated_by_username"),
                Category.id.label("category_id"),
                Category.nom.label("category_name"),
                ProductFamily.name.label("family_name"),
                ProductFamily.id.label("family_id"),
            )
            .outerjoin(updated_user, Product.updated_by_user_id == updated_user.id)
            .outerjoin(Category, Product.sous_ensemble_id == Category.id)
            .outerjoin(ProductFamily, Product.product_family_id == ProductFamily.id)
            .where(*criteria)
            .order_by(Product.id.desc())
        )
        size = max(1, int(batch_size))
        offset = 0
        while True:
            rows = self.db.execute(base_stmt.limit(size).offset(offset)).all()
            if not rows:
                break
            for (
                product,
                updated_by_username,
                category_id,
                category_name,
                family_name,
                family_id,
            ) in rows:
                payload = {
                    "id": product.id,
                    "serial": product.serial,
                    "product_family": family_name or "",
                    "product_family_id": family_id,
                    "sous_ensemble_id": category_id,
                    "reference_id": product.reference_id,
                    "produit": category_name or product.produit,
                    "statut": product.statut,
                    "emplacement": product.emplacement,
                    "client": product.client,
                    "date_fab": product.date_fab,
                    "ordre_fabrication": product.ordre_fabrication,
                    "order_number": product.order_number,
                    "facture": bool(product.facture),
                    "updated_by": updated_by_username or product.updated_by,
                    "updated_at": product.updated_at,
                }
                # Détache l'objet ORM : la mémoire ne croît pas avec le nombre de lots.
                self.db.expunge(product)
                yield payload
            if len(rows) < size:
                break
            offset += size

    def export_rows_iter(
        self,
        include_trash: bool = False,
        only_unassigned: bool = False,
        batch_size: int = 1000,
    ) -> Iterator[dict[str, Any]]:
        """Itère les lignes d'export produit **par lots**, sans tout charger en RAM.

        Lit la base par paquets via ``LIMIT/OFFSET`` (taille ``batch_size``) au lieu
        d'un seul ``.all()`` global : sur une base de plusieurs dizaines de milliers
        de produits, cela évite de matérialiser toutes les lignes ORM d'un coup
        (risque d'``OOM`` sur le conteneur NAS à mémoire limitée). Chaque objet ORM
        est détaché de la session après usage pour borner la mémoire.

        Pré-condition : aucune. Effet de bord : lecture seule (aucune écriture base).
        À consommer en flux (``StreamingResponse``) pour les gros exports.
        """
        criteria = [Product.deleted_at.is_not(None) if include_trash else Product.deleted_at.is_(None)]
        if only_unassigned:
            criteria.append(Product.produit == UNASSIGNED_PRODUCT)
        base_stmt = (
            select(
                Product,
                Category.id.label("category_id"),
                Category.nom.label("category_name"),
                ProductFamily.name.label("family_name"),
                ProductFamily.id.label("family_id"),
            )
            .outerjoin(Category, Product.sous_ensemble_id == Category.id)
            .outerjoin(ProductFamily, Product.product_family_id == ProductFamily.id)
            .where(*criteria)
            .order_by(Product.id.asc())
        )
        size = max(1, int(batch_size))
        offset = 0
        while True:
            rows = self.db.execute(base_stmt.limit(size).offset(offset)).all()
            if not rows:
                break
            for product, category_id, category_name, family_name, family_id in rows:
                payload = product_dict(product) or {}
                payload["product_family"] = family_name or ""
                payload["product_family_id"] = family_id
                payload["sous_ensemble_id"] = category_id
                payload["produit"] = category_name or product.produit
                # Détache l'objet ORM : la mémoire ne croît pas avec le nombre de lots.
                self.db.expunge(product)
                yield payload
            if len(rows) < size:
                break
            offset += size

    def export_rows(self, include_trash: bool = False, only_unassigned: bool = False) -> list[dict[str, Any]]:
        """Version matérialisée d'``export_rows_iter`` (liste complète en mémoire).

        Conservée pour les appelants qui ont besoin de toute la liste d'un bloc
        (p.ex. l'export mobile renvoyé en JSON, dont le contrat Android attend le
        contenu complet). Pour les exports navigateur volumineux, préférer
        ``export_rows_iter`` + ``StreamingResponse``.
        """
        return list(self.export_rows_iter(include_trash, only_unassigned))
