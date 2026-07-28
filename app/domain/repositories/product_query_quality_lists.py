"""Listes produit orientées contrôle qualité et fin de fabrication.

Couche : domaine (accès données). Module métier : produits — lecture.
Mixin des listes filtrées par état qualité : candidats au contrôle, contrôles
passés, non-conformes, candidats à la fiche de fin de fabrication, prêts pour le
stock (comptages + listes paginées). Hérite des primitives de
``ProductQueryBaseMixin`` (critères qualité, jointure qualité).

Extrait de l'ancien ``product_query.py`` — déplacement pur, comportement inchangé.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, or_, select

from app.domain.constants import (
    FINISHED_MANUFACTURING_STATUS,
    MANUFACTURING_SHEET_STATUS,
    MISSING_ARTICLE_SENTINEL,
    NON_CONFORMING_STATUS,
    QUALITY_OK,
    STOCK_LOCATION,
    UNASSIGNED_PRODUCT,
    is_missing_article_choice,
)
from app.domain.models import (
    Category,
    Product,
    ProductFamily,
    QualityControl,
)
from app.domain.repositories.product_mapper import product_dict
from app.domain.repositories.product_query_base import ProductQueryBaseMixin


class ProductQualityListsMixin(ProductQueryBaseMixin):
    """Listes produit filtrées par état qualité / étape de fabrication."""

    def quality_candidates(self, limit: int = 50) -> list[dict[str, Any]]:
        # A13 : filtre métier entièrement en SQL (équivalent de
        # is_missing_article_choice), donc plus de post-filtre Python ni de
        # surcharge `limit×2` : la requête renvoie directement les bonnes lignes.
        clean_limit = max(1, int(limit or 50))
        rows = self.db.execute(
            select(
                Product,
                QualityControl,
                Category.id.label("category_id"),
                Category.nom.label("category_name"),
                ProductFamily.name.label("family_name"),
                ProductFamily.id.label("family_id"),
            )
            .outerjoin(Category, Product.sous_ensemble_id == Category.id)
            .outerjoin(ProductFamily, Product.product_family_id == ProductFamily.id)
            .outerjoin(QualityControl, Product.serial == QualityControl.serial)
            .where(
                Product.deleted_at.is_(None),
                Product.produit != UNASSIGNED_PRODUCT,
                Product.produit != MISSING_ARTICLE_SENTINEL,
                Product.produit.notlike("Article non cr%"),
                Product.produit.notlike("Sous-ensemble non cr%"),
                (QualityControl.id.is_(None)) | (QualityControl.resultat != QUALITY_OK),
                # ANO-3 : un produit déclaré non conforme ne vit plus que dans
                # « Contrôles non conformes ». L'exclusion porte sur le STATUT,
                # jamais sur le résultat du contrôle : c'est l'axe exact sur
                # lequel `non_conforming_filtered` inclut, donc les deux listes
                # sont complémentaires et aucun produit ne devient invisible.
                Product.statut != NON_CONFORMING_STATUS,
            )
            .order_by(Product.updated_at.desc(), Product.id.desc())
            .limit(clean_limit)
        ).all()
        candidates = []
        for product, _quality, category_id, category_name, family_name, family_id in rows:
            payload = product_dict(product) or {}
            payload["product_family"] = family_name or ""
            payload["product_family_id"] = family_id
            payload["sous_ensemble_id"] = category_id
            payload["produit"] = category_name or product.produit
            candidates.append(payload)
        return candidates

    def count_quality_candidates(
        self,
        search: str = "",
        product_type: str | int = "",
        product_family_id: int = 0,
        reference_id: int = 0,
    ) -> int:
        return int(
            self.db.scalar(
                self._quality_join(select(func.count()).select_from(Product)).where(
                    *self._quality_list_criteria(search, product_type, product_family_id, reference_id),
                    (QualityControl.id.is_(None)) | (QualityControl.resultat != QUALITY_OK),
                    # ANO-3 : cf. `quality_candidates` — exclusion sur le STATUT.
                    Product.statut != NON_CONFORMING_STATUS,
                )
            )
            or 0
        )

    def quality_candidates_filtered(
        self,
        search: str = "",
        product_type: str | int = "",
        product_family_id: int = 0,
        limit: int = 50,
        offset: int = 0,
        reference_id: int = 0,
    ) -> list[dict[str, Any]]:
        safe_limit = max(1, min(int(limit or 50), 200))
        safe_offset = max(0, int(offset or 0))
        rows = self.db.execute(
            self._quality_join(
                select(
                    Product,
                    Category.id.label("category_id"),
                    Category.nom.label("category_name"),
                    ProductFamily.name.label("family_name"),
                    ProductFamily.id.label("family_id"),
                )
            )
            .where(
                *self._quality_list_criteria(search, product_type, product_family_id, reference_id),
                (QualityControl.id.is_(None)) | (QualityControl.resultat != QUALITY_OK),
                # ANO-3 : cf. `quality_candidates` — exclusion sur le STATUT.
                Product.statut != NON_CONFORMING_STATUS,
            )
            .order_by(Product.updated_at.desc(), Product.id.desc())
            .limit(safe_limit)
            .offset(safe_offset)
        ).all()
        candidates = []
        for product, category_id, category_name, family_name, family_id in rows:
            if is_missing_article_choice(product.produit):
                continue
            payload = product_dict(product) or {}
            payload["product_family"] = family_name or ""
            payload["product_family_id"] = family_id
            payload["sous_ensemble_id"] = category_id
            payload["produit"] = category_name or product.produit
            candidates.append(payload)
        return candidates

    def count_quality_passed(
        self,
        search: str = "",
        product_type: str | int = "",
        product_family_id: int = 0,
        reference_id: int = 0,
    ) -> int:
        return int(
            self.db.scalar(
                select(func.count())
                .select_from(Product)
                .outerjoin(Category, Product.sous_ensemble_id == Category.id)
                .outerjoin(ProductFamily, Product.product_family_id == ProductFamily.id)
                .join(QualityControl, Product.serial == QualityControl.serial)
                .where(
                    *self._quality_list_criteria(search, product_type, product_family_id, reference_id),
                    QualityControl.resultat == QUALITY_OK,
                )
            )
            or 0
        )

    def quality_passed_filtered(
        self,
        search: str = "",
        product_type: str | int = "",
        product_family_id: int = 0,
        limit: int = 50,
        offset: int = 0,
        reference_id: int = 0,
    ) -> list[dict[str, Any]]:
        safe_limit = max(1, min(int(limit or 50), 200))
        safe_offset = max(0, int(offset or 0))
        rows = self.db.execute(
            select(
                Product,
                QualityControl,
                Category.id.label("category_id"),
                Category.nom.label("category_name"),
                ProductFamily.name.label("family_name"),
                ProductFamily.id.label("family_id"),
            )
            .outerjoin(Category, Product.sous_ensemble_id == Category.id)
            .outerjoin(ProductFamily, Product.product_family_id == ProductFamily.id)
            .join(QualityControl, Product.serial == QualityControl.serial)
            .where(
                *self._quality_list_criteria(search, product_type, product_family_id, reference_id),
                QualityControl.resultat == QUALITY_OK,
            )
            .order_by(QualityControl.updated_at.desc(), Product.id.desc())
            .limit(safe_limit)
            .offset(safe_offset)
        ).all()
        passed = []
        for product, quality, category_id, category_name, family_name, family_id in rows:
            if is_missing_article_choice(product.produit):
                continue
            payload = product_dict(product) or {}
            payload["product_family"] = family_name or ""
            payload["product_family_id"] = family_id
            payload["sous_ensemble_id"] = category_id
            payload["produit"] = category_name or product.produit
            payload["quality_result"] = quality.resultat if quality else ""
            payload["quality_updated_at"] = quality.updated_at if quality else None
            payload["quality_updated_by"] = quality.updated_by if quality else ""
            passed.append(payload)
        return passed

    def count_non_conforming(
        self,
        search: str = "",
        product_type: str | int = "",
        product_family_id: int = 0,
        reference_id: int = 0,
    ) -> int:
        """Nombre de produits actifs au statut « Non conforme » (contrôle qualité KO)."""
        return int(
            self.db.scalar(
                select(func.count())
                .select_from(Product)
                .outerjoin(Category, Product.sous_ensemble_id == Category.id)
                .outerjoin(ProductFamily, Product.product_family_id == ProductFamily.id)
                .where(
                    *self._quality_list_criteria(search, product_type, product_family_id, reference_id),
                    Product.statut == NON_CONFORMING_STATUS,
                )
            )
            or 0
        )

    def non_conforming_filtered(
        self,
        search: str = "",
        product_type: str | int = "",
        product_family_id: int = 0,
        limit: int = 50,
        offset: int = 0,
        reference_id: int = 0,
    ) -> list[dict[str, Any]]:
        """Produits « Non conforme » (contrôle qualité KO) — page dédiée logistique/qualité."""
        safe_limit = max(1, min(int(limit or 50), 200))
        safe_offset = max(0, int(offset or 0))
        rows = self.db.execute(
            select(
                Product,
                QualityControl,
                Category.id.label("category_id"),
                Category.nom.label("category_name"),
                ProductFamily.name.label("family_name"),
                ProductFamily.id.label("family_id"),
            )
            .outerjoin(Category, Product.sous_ensemble_id == Category.id)
            .outerjoin(ProductFamily, Product.product_family_id == ProductFamily.id)
            .outerjoin(QualityControl, Product.serial == QualityControl.serial)
            .where(
                *self._quality_list_criteria(search, product_type, product_family_id, reference_id),
                Product.statut == NON_CONFORMING_STATUS,
            )
            .order_by(Product.updated_at.desc(), Product.id.desc())
            .limit(safe_limit)
            .offset(safe_offset)
        ).all()
        failed = []
        for product, quality, category_id, category_name, family_name, family_id in rows:
            if is_missing_article_choice(product.produit):
                continue
            payload = product_dict(product) or {}
            payload["product_family"] = family_name or ""
            payload["product_family_id"] = family_id
            payload["sous_ensemble_id"] = category_id
            payload["produit"] = category_name or product.produit
            payload["quality_result"] = quality.resultat if quality else ""
            payload["quality_updated_at"] = quality.updated_at if quality else None
            payload["quality_updated_by"] = quality.updated_by if quality else ""
            failed.append(payload)
        return failed

    def count_manufacturing_sheet_candidates(
        self,
        search: str = "",
        product_type: str | int = "",
        product_family_id: int = 0,
        reference_id: int = 0,
    ) -> int:
        return int(
            self.db.scalar(
                select(func.count())
                .select_from(Product)
                .outerjoin(Category, Product.sous_ensemble_id == Category.id)
                .outerjoin(ProductFamily, Product.product_family_id == ProductFamily.id)
                .join(QualityControl, Product.serial == QualityControl.serial)
                .where(
                    *self._quality_list_criteria(search, product_type, product_family_id, reference_id),
                    QualityControl.resultat == QUALITY_OK,
                    Product.statut == MANUFACTURING_SHEET_STATUS,
                )
            )
            or 0
        )

    def manufacturing_sheet_candidates_filtered(
        self,
        search: str = "",
        product_type: str | int = "",
        product_family_id: int = 0,
        limit: int = 50,
        offset: int = 0,
        reference_id: int = 0,
    ) -> list[dict[str, Any]]:
        safe_limit = max(1, min(int(limit or 50), 200))
        safe_offset = max(0, int(offset or 0))
        rows = self.db.execute(
            select(
                Product,
                QualityControl,
                Category.id.label("category_id"),
                Category.nom.label("category_name"),
                ProductFamily.name.label("family_name"),
                ProductFamily.id.label("family_id"),
            )
            .outerjoin(Category, Product.sous_ensemble_id == Category.id)
            .outerjoin(ProductFamily, Product.product_family_id == ProductFamily.id)
            .join(QualityControl, Product.serial == QualityControl.serial)
            .where(
                *self._quality_list_criteria(search, product_type, product_family_id, reference_id),
                QualityControl.resultat == QUALITY_OK,
                Product.statut == MANUFACTURING_SHEET_STATUS,
            )
            .order_by(QualityControl.updated_at.desc(), Product.id.desc())
            .limit(safe_limit)
            .offset(safe_offset)
        ).all()
        candidates = []
        for product, quality, category_id, category_name, family_name, family_id in rows:
            if is_missing_article_choice(product.produit):
                continue
            payload = product_dict(product) or {}
            payload["product_family"] = family_name or ""
            payload["product_family_id"] = family_id
            payload["sous_ensemble_id"] = category_id
            payload["produit"] = category_name or product.produit
            payload["quality_updated_at"] = quality.updated_at if quality else None
            payload["quality_updated_by"] = quality.updated_by if quality else ""
            candidates.append(payload)
        return candidates

    def count_ready_for_stock(
        self,
        search: str = "",
        product_type: str | int = "",
        product_family_id: int = 0,
        reference_id: int = 0,
    ) -> int:
        return int(
            self.db.scalar(
                select(func.count())
                .select_from(Product)
                .outerjoin(Category, Product.sous_ensemble_id == Category.id)
                .outerjoin(ProductFamily, Product.product_family_id == ProductFamily.id)
                .join(QualityControl, Product.serial == QualityControl.serial)
                .where(
                    *self._quality_list_criteria(search, product_type, product_family_id, reference_id),
                    QualityControl.resultat == QUALITY_OK,
                    Product.statut == FINISHED_MANUFACTURING_STATUS,
                    or_(Product.emplacement.is_(None), Product.emplacement != STOCK_LOCATION),
                )
            )
            or 0
        )

    def ready_for_stock_filtered(
        self,
        search: str = "",
        product_type: str | int = "",
        product_family_id: int = 0,
        limit: int = 50,
        offset: int = 0,
        reference_id: int = 0,
    ) -> list[dict[str, Any]]:
        safe_limit = max(1, min(int(limit or 50), 200))
        safe_offset = max(0, int(offset or 0))
        rows = self.db.execute(
            select(
                Product,
                QualityControl,
                Category.id.label("category_id"),
                Category.nom.label("category_name"),
                ProductFamily.name.label("family_name"),
                ProductFamily.id.label("family_id"),
            )
            .outerjoin(Category, Product.sous_ensemble_id == Category.id)
            .outerjoin(ProductFamily, Product.product_family_id == ProductFamily.id)
            .join(QualityControl, Product.serial == QualityControl.serial)
            .where(
                *self._quality_list_criteria(search, product_type, product_family_id, reference_id),
                QualityControl.resultat == QUALITY_OK,
                Product.statut == FINISHED_MANUFACTURING_STATUS,
                or_(Product.emplacement.is_(None), Product.emplacement != STOCK_LOCATION),
            )
            .order_by(Product.updated_at.desc(), Product.id.desc())
            .limit(safe_limit)
            .offset(safe_offset)
        ).all()
        ready = []
        for product, quality, category_id, category_name, family_name, family_id in rows:
            if is_missing_article_choice(product.produit):
                continue
            payload = product_dict(product) or {}
            payload["product_family"] = family_name or ""
            payload["product_family_id"] = family_id
            payload["sous_ensemble_id"] = category_id
            payload["produit"] = category_name or product.produit
            payload["quality_updated_at"] = quality.updated_at if quality else None
            payload["quality_updated_by"] = quality.updated_by if quality else ""
            ready.append(payload)
        return ready
