"""Lectures produit générales : recherche, listes, fiches, stock, corbeille.

Couche : domaine (accès données). Module métier : produits — lecture.
Mixin des lectures produit hors « listes qualité » : résolution par numéro de
série / jeton, statistiques, recherche filtrée, liste active, liste stock
(logistique), fiche détaillée, lecture par lot, corbeille et utilitaires de
numéros de série. Hérite des primitives de ``ProductQueryBaseMixin``.

Extrait de l'ancien ``product_query.py`` — déplacement pur, comportement inchangé.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import case, exists, func, select
from sqlalchemy.orm import aliased

from app.domain.constants import (
    NON_CONFORMING_STATUS,
    STOCK_LOCATION,
    UNASSIGNED_PRODUCT,
)
from app.domain.models import (
    BundleItem,
    Category,
    Product,
    ProductFamily,
    Reference,
    User,
)
from app.domain.repositories.product_mapper import product_dict
from app.domain.repositories.product_query_base import ProductQueryBaseMixin


class ProductSearchQueryMixin(ProductQueryBaseMixin):
    """Lectures produit générales (recherche, listes, fiches, stock, corbeille)."""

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
                "order_number": product.order_number,
                "facture": bool(product.facture),
                "updated_by": updated_by_username or product.updated_by,
                "updated_at": product.updated_at,
            }
            for product, updated_by_username, category_id, category_name, family_name, family_id in rows
        ]

    def active_page(
        self,
        *,
        after_id: int = 0,
        limit: int = 50,
        search: str = "",
        product_type: str | int = "",
        product_family_id: int = 0,
        reference_id: int = 0,
    ) -> tuple[list[dict[str, Any]], bool]:
        """Page de produits actifs par CURSEUR (keyset ``id DESC``, C4).

        Pagination sans dérive : le tri ``id DESC`` est stable et la page suivante
        applique ``id < after_id`` (le pivot du dernier élément renvoyé), ce qui —
        contrairement à ``offset`` — ne saute ni ne duplique de ligne quand des
        produits sont créés pendant le défilement. ``after_id`` = 0 → première page.

        Renvoie ``(rows, has_more)`` : on lit ``limit + 1`` lignes ; la présence
        d'une ligne surnuméraire indique qu'une page suivante existe (elle n'est
        pas renvoyée). Même forme de dict que ``active_list``. Page bornée serveur.
        """
        updated_user = aliased(User)
        safe_limit = max(1, min(int(limit or 50), 50))
        criteria = list(
            self._active_search_criteria(search, product_type, product_family_id, reference_id)
        )
        if after_id:
            criteria.append(Product.id < int(after_id))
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
            .where(*criteria)
            .order_by(Product.id.desc())
            .limit(safe_limit + 1)
        ).all()
        has_more = len(rows) > safe_limit
        page = rows[:safe_limit]
        products = [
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
                "order_number": product.order_number,
                "facture": bool(product.facture),
                "updated_by": updated_by_username or product.updated_by,
                "updated_at": product.updated_at,
            }
            for product, updated_by_username, category_id, category_name, family_name, family_id in page
        ]
        return products, has_more

    @staticmethod
    def _not_bundled_criterion():
        """Critère « produit n'appartenant à AUCUN bundle » (v1.41.0).

        Un produit regroupé en bundle disparaît du stock INDIVIDUEL de la
        Logistique : il s'expédie par la ligne de son bundle (cf.
        ``BundleRepository.stock_bundles``), jamais à l'unité. Évite d'expédier
        par erreur un produit qui appartient déjà à un lot constitué.

        Auto-réparateur : ``supprimer_bundle`` supprime le bundle EN BASE (pas
        de suppression logique), donc les produits redeviennent visibles au
        stock individuel dès que le regroupement est défait.

        ``func.trim`` des deux côtés : même convention de comparaison que
        ``stock_bundles``, les numéros de série pouvant porter des espaces.
        """
        return ~exists(
            select(1)
            .select_from(BundleItem)
            .where(func.trim(BundleItem.product_serial) == func.trim(Product.serial))
        )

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
                    # v1.41.0 : les produits déjà regroupés s'expédient par leur bundle.
                    self._not_bundled_criterion(),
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
        """Produits disponibles en stock (Emplacement = Stock) pour la Logistique.

        Ne contient QUE les produits libres : ceux déjà regroupés en bundle sont
        exclus (cf. ``_not_bundled_criterion``) et s'expédient par leur bundle.
        """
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
                # v1.41.0 : exclut les produits regroupés en bundle (cf. count_stock).
                self._not_bundled_criterion(),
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
                "order_number": product.order_number,
                "facture": bool(product.facture),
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

    def list_for_invoicing(
        self,
        order_number: str | None = None,
        ordre_fabrication: str | None = None,
    ) -> list[dict[str, Any]]:
        """Liste des produits pour la vue Facturation (#4).

        - filtre ``order_number`` (n° de commande) : produits de cette commande ;
        - filtre ``ordre_fabrication`` (OF) : TOUS les produits de cet OF (expédiés
          ou non) ;
        - sans filtre : produits « facturables » = ceux qui portent un n° de
          commande (stampé à l'expédition), pour éviter une liste géante/vide.
        Colonnes enrichies (famille / sous-ensemble / référence) pour l'affichage.
        """
        stmt = (
            select(
                Product,
                Category.nom.label("category_name"),
                ProductFamily.name.label("family_name"),
                Reference.code.label("reference_code"),
                Reference.designation.label("reference_designation"),
            )
            .outerjoin(Category, Product.sous_ensemble_id == Category.id)
            .outerjoin(ProductFamily, Product.product_family_id == ProductFamily.id)
            .outerjoin(Reference, Product.reference_id == Reference.id)
            .where(Product.deleted_at.is_(None))
        )
        clean_order = str(order_number or "").strip()
        clean_of = str(ordre_fabrication or "").strip()
        if clean_order:
            stmt = stmt.where(Product.order_number == clean_order)
        if clean_of:
            stmt = stmt.where(Product.ordre_fabrication == clean_of)
        if not clean_order and not clean_of:
            stmt = stmt.where(Product.order_number.is_not(None), Product.order_number != "")
        stmt = stmt.order_by(
            Product.order_number, Product.ordre_fabrication, Product.serial
        )
        rows = self.db.execute(stmt).all()
        out: list[dict[str, Any]] = []
        for product, category_name, family_name, reference_code, reference_designation in rows:
            payload = product_dict(product) or {}
            payload["product_family"] = family_name or ""
            payload["produit"] = category_name or product.produit
            payload["reference_code"] = reference_code or ""
            payload["reference_designation"] = reference_designation or ""
            out.append(payload)
        return out

    def invoicing_filter_values(self) -> dict[str, list[str]]:
        """Valeurs distinctes pour les filtres de la vue Facturation : numéros de
        commande et ordres de fabrication présents sur des produits actifs."""
        orders = self.db.scalars(
            select(Product.order_number)
            .where(
                Product.deleted_at.is_(None),
                Product.order_number.is_not(None),
                Product.order_number != "",
            )
            .distinct()
            .order_by(Product.order_number)
        ).all()
        ofs = self.db.scalars(
            select(Product.ordre_fabrication)
            .where(
                Product.deleted_at.is_(None),
                Product.ordre_fabrication.is_not(None),
                Product.ordre_fabrication != "",
            )
            .distinct()
            .order_by(Product.ordre_fabrication)
        ).all()
        return {
            "order_numbers": [str(o) for o in orders if o],
            "ordres_fabrication": [str(o) for o in ofs if o],
        }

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
