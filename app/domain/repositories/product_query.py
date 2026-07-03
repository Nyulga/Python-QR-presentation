"""Lecture, recherche et listes des fiches produit (acces MySQL)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import aliased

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
    Reference,
    User,
)
from app.domain.repositories.product_mapper import product_dict


class ProductQueryMixin:
    """Lecture, recherche et listes des fiches produit (acces MySQL)."""

    def find_active_by_serial(self, serial: str) -> Product | None:
        return self.db.scalar(
            select(Product)
            .where(Product.serial == serial, Product.deleted_at.is_(None))
            .limit(1)
        )

    def find_any_by_serial(self, serial: str) -> Product | None:
        return self.db.scalar(select(Product).where(Product.serial == serial).limit(1))

    def public_tokens_for(self, serials: list[str]) -> dict[str, str]:
        """Retourne ``{serial: public_token}`` pour les numéros demandés (1 requête).

        Utilisé à la génération d'étiquettes : permet de construire le lien QR à
        jeton opaque sans une requête par étiquette. Les numéros sans jeton (cas
        hérité non backfillé) sont simplement absents du dictionnaire.
        """
        clean = [str(s or "").strip() for s in serials if str(s or "").strip()]
        if not clean:
            return {}
        rows = self.db.execute(
            select(Product.serial, Product.public_token).where(
                Product.serial.in_(clean),
                Product.public_token.is_not(None),
            )
        ).all()
        return {str(serial): str(token) for serial, token in rows if token}

    def serial_for_public_token(self, public_token: str) -> str | None:
        """Résout un jeton opaque → numéro de série (endpoint mobile resolve).

        Réservé à un appel authentifié (l'ouvrier scanne la nouvelle étiquette à
        jeton et doit retrouver le numéro de série pour son flux métier). Renvoie
        ``None`` si le jeton est inconnu ou si le produit est en corbeille.
        """
        clean = str(public_token or "").strip()
        if not clean:
            return None
        return self.db.scalar(
            select(Product.serial).where(
                Product.public_token == clean,
                Product.deleted_at.is_(None),
            ).limit(1)
        )

    def is_trashed(self, serial: str) -> bool:
        product = self.find_any_by_serial(serial)
        return bool(product and product.deleted_at is not None)

    def _count(self, *criteria) -> int:  # type: ignore[no-untyped-def]
        return int(self.db.scalar(select(func.count()).select_from(Product).where(*criteria)) or 0)

    def stats(self) -> dict[str, int]:
        row = self.db.execute(
            select(
                func.coalesce(
                    func.sum(
                        case(
                            (
                                Product.deleted_at.is_(None)
                                & (Product.produit != UNASSIGNED_PRODUCT)
                                & Product.produit.notlike("Article non cr%"),
                                1,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ).label("actifs"),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                Product.deleted_at.is_(None)
                                & (Product.produit == UNASSIGNED_PRODUCT),
                                1,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ).label("non_affecte"),
                func.coalesce(
                    func.sum(
                        case(
                            (Product.deleted_at.is_(None) & (Product.emplacement == STOCK_LOCATION), 1),
                            else_=0,
                        )
                    ),
                    0,
                ).label("stock"),
                func.coalesce(
                    func.sum(
                        case(
                            (Product.deleted_at.is_(None) & (Product.statut == "SAV"), 1),
                            else_=0,
                        )
                    ),
                    0,
                ).label("sav"),
                func.coalesce(
                    func.sum(
                        case(
                            (Product.deleted_at.is_(None) & (Product.statut == NON_CONFORMING_STATUS), 1),
                            else_=0,
                        )
                    ),
                    0,
                ).label("non_conforme"),
                func.coalesce(
                    func.sum(case((Product.deleted_at.is_not(None), 1), else_=0)),
                    0,
                ).label("corbeille"),
            )
        ).one()
        return {
            "actifs": int(row.actifs or 0),
            "non_affecte": int(row.non_affecte or 0),
            "stock": int(row.stock or 0),
            "sav": int(row.sav or 0),
            "non_conforme": int(row.non_conforme or 0),
            "corbeille": int(row.corbeille or 0),
        }

    def count_active(self) -> int:
        return self._count(Product.deleted_at.is_(None))

    def count_trash(self) -> int:
        return self._count(Product.deleted_at.is_not(None))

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
                    ProductQueryMixin._reference_text_match(pattern),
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

    def count_active_filtered(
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
                .where(*self._active_search_criteria(search, product_type, product_family_id, reference_id))
            )
            or 0
        )

    def active_list(
        self,
        search: str = "",
        limit: int = 200,
        offset: int = 0,
        product_type: str | int = "",
        product_family_id: int = 0,
        reference_id: int = 0,
    ) -> list[dict[str, Any]]:
        updated_user = aliased(User)
        safe_limit = max(1, min(int(limit or 200), 500))
        safe_offset = max(0, int(offset or 0))
        rows = self.db.execute(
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
            .where(*self._active_search_criteria(search, product_type, product_family_id, reference_id))
            .order_by(Product.id.desc())
            .limit(safe_limit)
            .offset(safe_offset)
        ).all()
        return [
            {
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
                "updated_by": updated_by_username or product.updated_by,
                "updated_at": product.updated_at,
            }
            for product, updated_by_username, category_id, category_name, family_name, family_id in rows
        ]

    def count_stock(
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
                .where(
                    *self._active_search_criteria(search, product_type, product_family_id, reference_id),
                    Product.emplacement == STOCK_LOCATION,
                    # v2.29.1 : un produit re-contrôlé KO puis remis en stock ne doit plus
                    # remonter en logistique (ni être expédiable).
                    Product.statut != NON_CONFORMING_STATUS,
                )
            )
            or 0
        )

    def stock_list(
        self,
        search: str = "",
        limit: int = 100,
        offset: int = 0,
        product_type: str | int = "",
        product_family_id: int = 0,
        reference_id: int = 0,
    ) -> list[dict[str, Any]]:
        """Produits disponibles en stock (Emplacement = Stock) pour la Logistique."""
        updated_user = aliased(User)
        safe_limit = max(1, min(int(limit or 100), 500))
        safe_offset = max(0, int(offset or 0))
        rows = self.db.execute(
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
            .where(
                *self._active_search_criteria(search, product_type, product_family_id, reference_id),
                Product.emplacement == STOCK_LOCATION,
                # v2.29.1 : exclut les non-conformes du stock logistique (cf. count_stock).
                Product.statut != NON_CONFORMING_STATUS,
            )
            .order_by(Product.id.desc())
            .limit(safe_limit)
            .offset(safe_offset)
        ).all()
        return [
            {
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
                "updated_by": updated_by_username or product.updated_by,
                "updated_at": product.updated_at,
            }
            for product, updated_by_username, category_id, category_name, family_name, family_id in rows
        ]

    def detail_by_serial(self, serial: str) -> dict[str, Any] | None:
        created_user = aliased(User)
        updated_user = aliased(User)
        row = self.db.execute(
            select(
                Product,
                created_user.username.label("created_by_username"),
                updated_user.username.label("updated_by_username"),
                Category.id.label("category_id"),
                Category.nom.label("category_name"),
                ProductFamily.name.label("family_name"),
                ProductFamily.id.label("family_id"),
                Reference.code.label("reference_code"),
                Reference.designation.label("reference_designation"),
            )
            .outerjoin(created_user, Product.created_by_user_id == created_user.id)
            .outerjoin(updated_user, Product.updated_by_user_id == updated_user.id)
            .outerjoin(Category, Product.sous_ensemble_id == Category.id)
            .outerjoin(ProductFamily, Product.product_family_id == ProductFamily.id)
            .outerjoin(Reference, Product.reference_id == Reference.id)
            .where(Product.serial == serial, Product.deleted_at.is_(None))
            .limit(1)
        ).first()
        if row is None:
            return None
        (
            product,
            created_by_username,
            updated_by_username,
            category_id,
            category_name,
            family_name,
            family_id,
            reference_code,
            reference_designation,
        ) = row
        payload = product_dict(product) or {}
        payload["product_family"] = family_name or ""
        payload["product_family_id"] = family_id
        payload["sous_ensemble_id"] = category_id
        payload["produit"] = category_name or product.produit
        payload["reference_code"] = reference_code or ""
        payload["reference_designation"] = reference_designation or ""
        payload["created_by_username"] = created_by_username
        payload["updated_by_username"] = updated_by_username or product.updated_by
        return payload

    def active_by_serials(self, serials: list[str]) -> list[dict[str, Any]]:
        if not serials:
            return []
        rows = self.db.execute(
            select(
                Product,
                Category.id.label("category_id"),
                Category.nom.label("category_name"),
                ProductFamily.name.label("family_name"),
                ProductFamily.id.label("family_id"),
            )
            .outerjoin(Category, Product.sous_ensemble_id == Category.id)
            .outerjoin(ProductFamily, Product.product_family_id == ProductFamily.id)
            .where(Product.serial.in_(serials), Product.deleted_at.is_(None))
        ).all()
        by_serial = {}
        for row, category_id, category_name, family_name, family_id in rows:
            payload = product_dict(row) or {}
            payload["product_family"] = family_name or ""
            payload["product_family_id"] = family_id
            payload["sous_ensemble_id"] = category_id
            payload["produit"] = category_name or row.produit
            by_serial[row.serial] = payload
        return [by_serial[serial] for serial in serials if serial in by_serial]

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
                    ProductQueryMixin._reference_text_match(pattern),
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

    def trash_list(self, limit: int = 200) -> list[dict[str, Any]]:
        rows = self.db.scalars(
            select(Product)
            .where(Product.deleted_at.is_not(None))
            .order_by(Product.deleted_at.desc(), Product.id.desc())
            .limit(limit)
        ).all()
        return [
            {
                "serial": row.serial,
                "produit": row.produit,
                "statut": row.statut,
                "client": row.client,
                "date_fab": row.date_fab,
                "deleted_at": row.deleted_at,
            }
            for row in rows
        ]

    def serials_by_prefix(self, prefix: str) -> list[str]:
        return list(
            self.db.scalars(
                select(Product.serial).where(Product.serial.like(f"{prefix}%"))
            ).all()
        )

    def existing_serials(self, serials: list[str]) -> list[str]:
        if not serials:
            return []
        return list(self.db.scalars(select(Product.serial).where(Product.serial.in_(serials))).all())
