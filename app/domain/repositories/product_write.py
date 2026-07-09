"""Creation et mutation des fiches produit : upsert, statut, emplacement, expedition."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.mysql import insert as mysql_insert

from app.domain.repositories.category import CategoryRepository
from app.domain.constants import (
    FINISHED_MANUFACTURING_STATUS,
    MISSING_ARTICLE_CHOICE,
    QUALITY_OK,
    QUALITY_IN_PROGRESS_STATUS,
    SHIPPED_LOCATION,
    SHIPPED_STATUS,
    STOCK_LOCATION,
    UNASSIGNED_PRODUCT,
    UNASSIGNED_STATUS,
)
from app.domain.models import (
    Product,
    ProductLog,
    QualityControl,
    User,
)

# NB : ``generate_public_token`` est importé PARESSEUSEMENT dans les méthodes
# d'insertion ci-dessous. Un import au niveau module passerait par
# ``app.domain.services.__init__`` (qui réimporte ``app.domain.repositories``)
# pendant l'initialisation du package repositories → import circulaire.


class ProductWriteMixin:
    """Creation et mutation des fiches produit : upsert, statut, emplacement, expedition."""

    def _resolve_category(
        self,
        category_id: int | None = None,
        category_name: str = "",
    ) -> dict[str, Any] | None:
        return CategoryRepository(self.db).resolve_category(category_id, category_name)

    def _assignment_values(self, data: dict[str, Any]) -> dict[str, Any]:
        raw_category_id = (
            data.get("sous_ensemble_id")
            or data.get("product_category_id")
            or data.get("category_id")
            or 0
        )
        try:
            category_id = int(str(raw_category_id or "0").strip() or "0")
        except ValueError:
            category_id = 0
        reference_id = int(str(data.get("reference_id") or "0").strip() or "0") or None
        category = self._resolve_category(category_id, str(data.get("produit", "")).strip())
        if category:
            family_id = int(category.get("family_id") or 0) or None
            return {
                "produit": str(category["nom"]),
                "sous_ensemble_id": int(category["id"]),
                "product_family_id": family_id,
                "reference_id": reference_id,
            }
        return {
            "produit": str(data.get("produit", "")).strip() or UNASSIGNED_PRODUCT,
            "sous_ensemble_id": None,
            "product_family_id": int(data.get("product_family_id") or 0) or None,
            "reference_id": reference_id,
        }

    def set_emplacement(self, serials: list[str], emplacement: str, user: User) -> int:
        """Affecte un emplacement (ex: Stock) a une liste de numeros de serie actifs.

        Entree en stock : emplacement ``Stock`` n'est applique qu'aux produits au
        statut ``Produit fabriqué`` (fiche de fin de fab validee). L'expedition
        passe par ``ship`` qui pose AUSSI le statut ``Expédié``.
        """
        clean = [str(s or "").strip() for s in serials if str(s or "").strip()]
        if not clean:
            return 0
        criteria = [Product.serial.in_(clean), Product.deleted_at.is_(None)]
        if str(emplacement or "").strip() == STOCK_LOCATION:
            criteria.append(Product.statut == FINISHED_MANUFACTURING_STATUS)
        result = self.db.execute(
            update(Product)
            .where(*criteria)
            .values(emplacement=emplacement, updated_by=user.username, updated_by_user_id=user.id, updated_at=func.now())
        )
        return int(result.rowcount or 0)

    def ship(self, serials: list[str], user: User, order_number: str | None = None) -> int:
        """Expedie des produits : statut ``Expédié`` ET emplacement ``Client``.

        Avant v2.23.x l'expedition ne touchait que l'emplacement (``Expedie``) ;
        le statut reste desormais coherent avec l'etape logistique. Applique a la
        liste de numeros de serie actifs en une seule mise a jour.

        v2.66.0 (#4 facturation) : si ``order_number`` est fourni, il est recopie
        sur les produits expedies (``Product.order_number``) pour permettre le
        regroupement / la facturation par commande. Absent/vide => inchange
        (comportement historique).
        """
        clean = [str(s or "").strip() for s in serials if str(s or "").strip()]
        if not clean:
            return 0
        values: dict = {
            "statut": SHIPPED_STATUS,
            "emplacement": SHIPPED_LOCATION,
            "updated_by": user.username,
            "updated_by_user_id": user.id,
            "updated_at": func.now(),
        }
        clean_order = str(order_number or "").strip()
        if clean_order:
            values["order_number"] = clean_order[:150]
        result = self.db.execute(
            update(Product)
            .where(Product.serial.in_(clean), Product.deleted_at.is_(None))
            .values(**values)
        )
        return int(result.rowcount or 0)

    def set_invoiced(
        self, serials: list[str], user: User, invoiced: bool, invoice_date: str | None = None
    ) -> int:
        """Marque (ou démarque) des produits comme « Facturé » — statut INDÉPENDANT
        de l'emplacement (#4). ``invoice_date`` : date de facturation (rempli si
        ``invoiced`` True, effacé sinon). Retour : nombre de produits mis à jour."""
        clean = [str(s or "").strip() for s in serials if str(s or "").strip()]
        if not clean:
            return 0
        result = self.db.execute(
            update(Product)
            .where(Product.serial.in_(clean), Product.deleted_at.is_(None))
            .values(
                facture=bool(invoiced),
                date_facturation=(str(invoice_date or "").strip() or None) if invoiced else None,
                updated_by=user.username,
                updated_by_user_id=user.id,
                updated_at=func.now(),
            )
        )
        return int(result.rowcount or 0)

    _SYSTEM_FIELD_COLUMNS = ("client", "emplacement", "date_fab", "ordre_fabrication")

    def set_system_field(self, serial: str, key: str, value: str, user: User) -> int:
        """Affecte un champ fixe (client, emplacement, date_fab, ordre_fabrication)
        a un numero de serie actif. Utilise par l'assignation logistique."""
        clean_serial = str(serial or "").strip()
        clean_value = str(value or "").strip()
        if not clean_serial or not clean_value or key not in self._SYSTEM_FIELD_COLUMNS:
            return 0
        result = self.db.execute(
            update(Product)
            .where(Product.serial == clean_serial, Product.deleted_at.is_(None))
            .values(
                **{key: clean_value},
                updated_by=user.username,
                updated_by_user_id=user.id,
                updated_at=func.now(),
            )
        )
        return int(result.rowcount or 0)

    def insert_generated(self, serial: str, user: User) -> None:
        from app.domain.services.public_token import generate_public_token

        unassigned = CategoryRepository(self.db).category_by_name(UNASSIGNED_PRODUCT)
        unassigned_family_id = int(unassigned.get("family_id") or 0) if unassigned else 0
        unassigned_category_id = int(unassigned.get("id") or 0) if unassigned else 0
        self.db.execute(
            mysql_insert(Product).values(
                serial=serial,
                # LOT 4 : jeton opaque attribué dès la création (clé d'accès QR
                # publique, jamais le numéro de série).
                public_token=generate_public_token(),
                product_family_id=unassigned_family_id or None,
                sous_ensemble_id=unassigned_category_id or None,
                produit=UNASSIGNED_PRODUCT,
                statut=UNASSIGNED_STATUS,
                updated_by=user.username,
                created_by_user_id=user.id,
                updated_by_user_id=user.id,
                updated_at=func.now(),
                deleted_at=None,
            )
        )

    def assign_category(
        self,
        serial: str,
        product_name: str,
        user: User,
        category_id: int | None = None,
    ) -> int:
        assignment = self._assignment_values(
            {"produit": product_name, "sous_ensemble_id": category_id}
        )
        result = self.db.execute(
            update(Product)
            .where(Product.serial == serial, Product.deleted_at.is_(None))
            .values(
                product_family_id=assignment["product_family_id"],
                sous_ensemble_id=assignment["sous_ensemble_id"],
                produit=assignment["produit"],
                statut=QUALITY_IN_PROGRESS_STATUS,
                updated_by=user.username,
                updated_by_user_id=user.id,
                updated_at=func.now(),
            )
        )
        return int(result.rowcount or 0)

    def update_status(self, serial: str, status: str, user: User) -> int:
        clean_status = str(status or "").strip()
        if not clean_status:
            return 0
        result = self.db.execute(
            update(Product)
            .where(Product.serial == serial, Product.deleted_at.is_(None))
            .values(
                statut=clean_status,
                updated_by=user.username,
                updated_by_user_id=user.id,
                updated_at=func.now(),
            )
        )
        return int(result.rowcount or 0)

    def finalize_manufacturing_sheet(
        self,
        serial: str,
        date_fab: str,
        ordre_fabrication: str,
        user: User,
    ) -> int:
        clean_date = str(date_fab or "").strip()[:50]
        clean_order = str(ordre_fabrication or "").strip()[:150]
        if not clean_date or not clean_order:
            return 0
        quality_ok_serials = select(QualityControl.serial).where(
            QualityControl.serial == serial,
            QualityControl.resultat == QUALITY_OK,
        )
        result = self.db.execute(
            update(Product)
            .where(
                Product.serial == serial,
                Product.deleted_at.is_(None),
                Product.serial.in_(quality_ok_serials),
            )
            .values(
                statut=FINISHED_MANUFACTURING_STATUS,
                date_fab=clean_date,
                ordre_fabrication=clean_order,
                updated_by=user.username,
                updated_by_user_id=user.id,
                updated_at=func.now(),
            )
        )
        return int(result.rowcount or 0)

    def reset_all_quality_statuses(self, user: User) -> int:
        quality_serials = select(QualityControl.serial)
        quality_log_serials = select(ProductLog.serial).where(ProductLog.action == "controle_qualite")
        result = self.db.execute(
            update(Product)
            .where(
                Product.deleted_at.is_(None),
                Product.produit != UNASSIGNED_PRODUCT,
                Product.produit != MISSING_ARTICLE_CHOICE,
                Product.produit.notlike("Article non cr%"),
                Product.produit.notlike("Sous-ensemble non cr%"),
                or_(Product.serial.in_(quality_serials), Product.serial.in_(quality_log_serials)),
            )
            .values(
                statut=QUALITY_IN_PROGRESS_STATUS,
                updated_by=user.username,
                updated_by_user_id=user.id,
                updated_at=func.now(),
            )
        )
        return int(result.rowcount or 0)

    def _upsert_product(self, data: dict[str, Any]) -> None:
        """Insert/maj d'un produit par sériel (INSERT ... ON DUPLICATE KEY UPDATE).

        A09/A16 : tronc commun de ``upsert_admin`` / ``upsert_operator``, dont la
        requête était identique. Les règles propres aux rôles (champs autorisés,
        produit non affecté, etc.) restent appliquées en amont par les routes.
        """
        from app.domain.services.public_token import generate_public_token

        assignment = self._assignment_values(data)
        stmt = mysql_insert(Product).values(
            serial=data["serial"],
            # LOT 4 : jeton opaque posé À L'INSERT uniquement. Il est volontairement
            # ABSENT du on_duplicate_key_update ci-dessous → sur une mise à jour
            # (serial déjà présent), le jeton existant est préservé.
            public_token=generate_public_token(),
            product_family_id=assignment["product_family_id"],
            sous_ensemble_id=assignment["sous_ensemble_id"],
            reference_id=assignment["reference_id"],
            produit=assignment["produit"],
            statut=data["statut"],
            emplacement=data.get("emplacement") or None,
            client=data.get("client") or None,
            date_fab=data.get("date_fab") or None,
            ordre_fabrication=data.get("ordre_fabrication") or None,
            commentaire=data.get("commentaire") or None,
            updated_by=data.get("updated_by"),
            created_by_user_id=data.get("user_id"),
            updated_by_user_id=data.get("user_id"),
            updated_at=func.now(),
            deleted_at=None,
        )
        stmt = stmt.on_duplicate_key_update(
            product_family_id=stmt.inserted.product_family_id,
            sous_ensemble_id=stmt.inserted.sous_ensemble_id,
            reference_id=stmt.inserted.reference_id,
            produit=stmt.inserted.produit,
            statut=stmt.inserted.statut,
            emplacement=stmt.inserted.emplacement,
            client=stmt.inserted.client,
            date_fab=stmt.inserted.date_fab,
            ordre_fabrication=stmt.inserted.ordre_fabrication,
            commentaire=stmt.inserted.commentaire,
            updated_by=stmt.inserted.updated_by,
            updated_by_user_id=stmt.inserted.updated_by_user_id,
            updated_at=func.now(),
            deleted_at=None,
        )
        self.db.execute(stmt)

    def upsert_admin(self, data: dict[str, Any]) -> None:
        self._upsert_product(data)

    def upsert_operator(self, data: dict[str, Any]) -> None:
        self._upsert_product(data)
