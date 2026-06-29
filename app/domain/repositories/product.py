"""Repositories produits, champs personnalises et alertes."""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Iterator
from typing import Any

from sqlalchemy import case, delete, func, or_, select, update
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.orm import Session, aliased

from app.domain.repositories.category import CategoryRepository
from app.domain.repositories.base import (
    AbstractProductAlertRepository,
    AbstractProductFieldRepository,
    AbstractProductRepository,
)
from app.domain.constants import (
    FINISHED_MANUFACTURING_STATUS,
    MISSING_ARTICLE_CHOICE,
    MISSING_ARTICLE_SENTINEL,
    QUALITY_OK,
    QUALITY_IN_PROGRESS_STATUS,
    SHIPPED_LOCATION,
    SHIPPED_STATUS,
    STOCK_LOCATION,
    UNASSIGNED_PRODUCT,
    UNASSIGNED_STATUS,
    is_missing_article_choice,
)
from app.domain.models import (
    Category,
    Product,
    ProductAlert,
    ProductCustomField,
    ProductCustomFieldValue,
    ProductFamily,
    ProductLog,
    QualityControl,
    User,
    utc_now,
)

def product_dict(product: Product | None) -> dict[str, Any] | None:
    if product is None:
        return None
    return {
        "id": product.id,
        "serial": product.serial,
        "product_family_id": product.product_family_id,
        "sous_ensemble_id": product.sous_ensemble_id,
        "produit": product.produit,
        "statut": product.statut,
        "emplacement": product.emplacement,
        "client": product.client,
        "date_fab": product.date_fab,
        "ordre_fabrication": product.ordre_fabrication,
        "commentaire": product.commentaire,
        "updated_by": product.updated_by,
        "created_by_user_id": product.created_by_user_id,
        "updated_by_user_id": product.updated_by_user_id,
        "created_at": product.created_at,
        "updated_at": product.updated_at,
        "deleted_at": product.deleted_at,
    }


class ProductFieldRepository(AbstractProductFieldRepository):
    """Champs personnalisables visibles dans la fiche et la liste produits."""

    MAX_LABEL_LENGTH = 100
    MAX_VALUE_LENGTH = 500
    MAX_OPTIONS = 80
    MAX_OPTION_LENGTH = 80
    FIELD_TYPES = {"text", "select"}
    ENTRY_STAGES = {"general", "production", "logistique"}

    def __init__(self, db: Session) -> None:
        self.db = db

    def all_fields(self) -> list[dict[str, Any]]:
        rows = self.db.scalars(
            select(ProductCustomField).order_by(
                ProductCustomField.sort_order.asc(),
                ProductCustomField.label.asc(),
                ProductCustomField.id.asc(),
            )
        ).all()
        return [self._field_dict(row) for row in rows]

    def active_fields(
        self,
        entry_stage: str | None = None,
        category_id: int | None = None,
    ) -> list[dict[str, Any]]:
        """Champs actifs pour le RENDU d'une fiche.

        Portée (v2.17.0) : ``category_id`` None/0 → champs **globaux** uniquement
        (``category_id IS NULL``) — comportement historique. Un ``category_id``
        renvoie **globaux + spécifiques** à ce sous-ensemble.
        """
        statement = select(ProductCustomField).where(ProductCustomField.is_active.is_(True))
        if entry_stage:
            statement = statement.where(
                ProductCustomField.entry_stage == self._clean_entry_stage(entry_stage)
            )
        if category_id:
            statement = statement.where(
                or_(
                    ProductCustomField.category_id.is_(None),
                    ProductCustomField.category_id == int(category_id),
                )
            )
        else:
            statement = statement.where(ProductCustomField.category_id.is_(None))
        rows = self.db.scalars(
            statement
            .order_by(
                ProductCustomField.sort_order.asc(),
                ProductCustomField.label.asc(),
                ProductCustomField.id.asc(),
            )
        ).all()
        return [self._field_dict(row) for row in rows]

    def global_fields(self) -> list[dict[str, Any]]:
        """Tous les champs globaux (actifs ou non) — configuration bloc standard."""
        rows = self.db.scalars(
            select(ProductCustomField)
            .where(ProductCustomField.category_id.is_(None))
            .order_by(
                ProductCustomField.sort_order.asc(),
                ProductCustomField.label.asc(),
                ProductCustomField.id.asc(),
            )
        ).all()
        return [self._field_dict(row) for row in rows]

    def fields_for_category(self, category_id: int) -> list[dict[str, Any]]:
        """Champs spécifiques (actifs ou non) d'un sous-ensemble — configuration."""
        clean_id = int(category_id or 0)
        if not clean_id:
            return []
        rows = self.db.scalars(
            select(ProductCustomField)
            .where(ProductCustomField.category_id == clean_id)
            .order_by(
                ProductCustomField.sort_order.asc(),
                ProductCustomField.label.asc(),
                ProductCustomField.id.asc(),
            )
        ).all()
        return [self._field_dict(row) for row in rows]

    def table_fields(self) -> list[dict[str, Any]]:
        rows = self.db.scalars(
            select(ProductCustomField)
            .where(
                ProductCustomField.is_active.is_(True),
                ProductCustomField.category_id.is_(None),
            )
            .order_by(
                ProductCustomField.sort_order.asc(),
                ProductCustomField.label.asc(),
                ProductCustomField.id.asc(),
            )
        ).all()
        return [self._field_dict(row) for row in rows]

    def add(
        self,
        label: str,
        sort_order: int,
        user: User,
        field_type: str = "text",
        options_text: str = "",
        is_active: bool = True,
        show_in_table: bool = True,
        entry_stage: str = "general",
        category_id: int | None = None,
    ) -> ProductCustomField | None:
        clean_label = label.strip()[: self.MAX_LABEL_LENGTH]
        if not clean_label:
            return None
        clean_type = self._clean_field_type(field_type)
        options = self._clean_options(options_text) if clean_type == "select" else []
        field = ProductCustomField(
            field_key=self._unique_field_key(clean_label),
            label=clean_label,
            field_type=clean_type,
            field_options=self._dump_options(options),
            sort_order=sort_order,
            is_active=is_active,
            show_in_table=show_in_table,
            entry_stage=self._clean_entry_stage(entry_stage),
            category_id=int(category_id) if category_id else None,
            created_by_user_id=user.id,
            created_at=utc_now(),
        )
        self.db.add(field)
        return field

    def usage_count(self, field_id: int) -> int:
        return int(
            self.db.scalar(
                select(func.count())
                .select_from(ProductCustomFieldValue)
                .where(ProductCustomFieldValue.field_id == field_id)
            )
            or 0
        )

    def delete_unused(self, field_id: int) -> tuple[bool, str, int]:
        field = self.db.get(ProductCustomField, field_id)
        if field is None:
            return False, "", 0
        count = self.usage_count(field_id)
        if count:
            return False, field.label, count
        label = field.label
        self.db.delete(field)
        return True, label, 0

    def update_fields(self, updates: list[dict[str, Any]]) -> int:
        changed = 0
        for item in updates:
            field = self.db.get(ProductCustomField, int(item["id"]))
            if field is None:
                continue
            label = str(item.get("label", "")).strip()[: self.MAX_LABEL_LENGTH]
            if not label:
                continue
            clean_type = self._clean_field_type(str(item.get("field_type", "text")))
            options = self._clean_options(str(item.get("options_text", ""))) if clean_type == "select" else []
            field.label = label
            field.field_type = clean_type
            field.field_options = self._dump_options(options)
            field.sort_order = int(item.get("sort_order") or 0)
            field.is_active = bool(item.get("is_active"))
            field.show_in_table = bool(item.get("show_in_table"))
            field.entry_stage = self._clean_entry_stage(str(item.get("entry_stage", "general")))
            field.updated_at = utc_now()
            changed += 1
        return changed

    def values_for_product(self, product_id: int | None) -> dict[int, str]:
        if not product_id:
            return {}
        rows = self.db.scalars(
            select(ProductCustomFieldValue).where(ProductCustomFieldValue.product_id == product_id)
        ).all()
        return {row.field_id: row.value or "" for row in rows}

    def values_for_products(self, product_ids: list[int]) -> dict[int, dict[int, str]]:
        if not product_ids:
            return {}
        rows = self.db.scalars(
            select(ProductCustomFieldValue).where(ProductCustomFieldValue.product_id.in_(product_ids))
        ).all()
        values: dict[int, dict[int, str]] = {}
        for row in rows:
            values.setdefault(row.product_id, {})[row.field_id] = row.value or ""
        return values

    def save_values(
        self,
        product_id: int,
        values: dict[int, str],
        user: User,
    ) -> tuple[dict[int, str], dict[int, str], bool]:
        old_values = self.values_for_product(product_id)
        fields = {
            field.id: field
            for field in self.db.scalars(
                select(ProductCustomField).where(ProductCustomField.id.in_(list(values.keys())))
            ).all()
        }
        for field_id, raw_value in values.items():
            field = fields.get(field_id)
            if field is None:
                continue
            value = self._clean_value_for_field(field, raw_value)
            if value:
                stmt = mysql_insert(ProductCustomFieldValue).values(
                    product_id=product_id,
                    field_id=field_id,
                    value=value,
                    updated_by_user_id=user.id,
                    updated_at=func.now(),
                )
                stmt = stmt.on_duplicate_key_update(
                    value=stmt.inserted.value,
                    updated_by_user_id=stmt.inserted.updated_by_user_id,
                    updated_at=func.now(),
                )
                self.db.execute(stmt)
            else:
                self.db.execute(
                    delete(ProductCustomFieldValue).where(
                        ProductCustomFieldValue.product_id == product_id,
                        ProductCustomFieldValue.field_id == field_id,
                    )
                )
        self.db.flush()
        new_values = self.values_for_product(product_id)
        return old_values, new_values, old_values != new_values

    def required_fields(
        self, entry_stage: str, category_id: int | None = None
    ) -> list[dict[str, Any]]:
        """Champs OBLIGATOIRES pour valider une etape de saisie (v2.2.0).

        Regle metier : tout champ actif (= affiche sur la fiche interne) rattache
        a l'etape "logistique" ou "production" (fin de fabrication) doit etre rempli
        pour pouvoir valider cette etape, cote web comme cote mobile. L'etape
        "general" n'impose aucun blocage. Un champ masque (is_active=False) n'est
        ni affiche ni exige.

        Portee (v2.19.0) : ``category_id`` None/0 → champs globaux uniquement
        (comportement historique). Un ``category_id`` ajoute les champs
        **specifiques** au sous-ensemble du produit (saisis sur la fiche), qui
        deviennent donc eux aussi obligatoires a leur etape.
        """
        if self._clean_entry_stage(entry_stage) not in ("logistique", "production"):
            return []
        return self.active_fields(entry_stage, category_id)

    def missing_required_labels(
        self,
        entry_stage: str,
        submitted: dict[int, str],
        existing: dict[int, str] | None = None,
        category_id: int | None = None,
    ) -> list[str]:
        """Libelles des champs obligatoires encore vides pour cette etape.

        Un champ est satisfait si une valeur non vide est soumise dans la requete
        courante OU si une valeur a deja ete enregistree pour ce produit.
        """
        stored = existing or {}
        missing: list[str] = []
        for field in self.required_fields(entry_stage, category_id):
            field_id = int(field["id"])
            value = (
                str(submitted.get(field_id) or "").strip()
                or str(stored.get(field_id) or "").strip()
            )
            if not value:
                missing.append(field["label"])
        return missing

    def _unique_field_key(self, label: str) -> str:
        base = self._slug(label)[:72] or "champ"
        candidate = base
        suffix = 2
        while self.db.scalar(
            select(ProductCustomField.id).where(ProductCustomField.field_key == candidate).limit(1)
        ):
            candidate = f"{base[:72]}_{suffix}"
            suffix += 1
        return candidate[:80]

    @staticmethod
    def _slug(value: str) -> str:
        normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
        slug = re.sub(r"[^a-zA-Z0-9]+", "_", normalized).strip("_").lower()
        if slug and not slug[0].isalpha():
            slug = f"champ_{slug}"
        return slug

    def _clean_field_type(self, value: str) -> str:
        candidate = value.strip().lower()
        return candidate if candidate in self.FIELD_TYPES else "text"

    def _clean_entry_stage(self, value: str) -> str:
        candidate = str(value or "").strip().lower()
        return candidate if candidate in self.ENTRY_STAGES else "general"

    def _clean_value_for_field(self, field: ProductCustomField, value: str) -> str:
        clean_value = str(value or "").strip()[: self.MAX_VALUE_LENGTH]
        if not clean_value:
            return ""
        return clean_value

    def _clean_options(self, raw_options: str) -> list[str]:
        chunks = re.split(r"[\n,;]+", str(raw_options or ""))
        options: list[str] = []
        seen: set[str] = set()
        for chunk in chunks:
            option = chunk.strip()[: self.MAX_OPTION_LENGTH]
            key = option.casefold()
            if option and key not in seen:
                options.append(option)
                seen.add(key)
            if len(options) >= self.MAX_OPTIONS:
                break
        return options

    @staticmethod
    def _dump_options(options: list[str]) -> str:
        return json.dumps(options, ensure_ascii=False)

    def _options_for_field(self, field: ProductCustomField) -> list[str]:
        raw_options = field.field_options or ""
        if not raw_options:
            return []
        try:
            parsed = json.loads(raw_options)
        except json.JSONDecodeError:
            return self._clean_options(raw_options)
        if not isinstance(parsed, list):
            return []
        return self._clean_options("\n".join(str(item) for item in parsed))

    @staticmethod
    def _field_dict(field: ProductCustomField) -> dict[str, Any]:
        raw_options = field.field_options or ""
        try:
            parsed_options = json.loads(raw_options) if raw_options else []
        except json.JSONDecodeError:
            parsed_options = [item.strip() for item in re.split(r"[\n,;]+", raw_options) if item.strip()]
        options = [str(item) for item in parsed_options if str(item).strip()]
        return {
            "id": field.id,
            "field_key": field.field_key,
            "label": field.label,
            "field_type": field.field_type or "text",
            "options": options,
            "options_text": "\n".join(options),
            "is_active": bool(field.is_active),
            "show_in_table": bool(field.show_in_table),
            "entry_stage": field.entry_stage or "general",
            "sort_order": field.sort_order,
            "category_id": field.category_id,
            "created_at": field.created_at,
            "updated_at": field.updated_at,
        }


class ProductRepository(AbstractProductRepository):
    """Lecture et mutation des fiches QR."""

    def __init__(self, db: Session) -> None:
        self.db = db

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
        category = self._resolve_category(category_id, str(data.get("produit", "")).strip())
        if category:
            family_id = int(category.get("family_id") or 0) or None
            return {
                "produit": str(category["nom"]),
                "sous_ensemble_id": int(category["id"]),
                "product_family_id": family_id,
            }
        return {
            "produit": str(data.get("produit", "")).strip() or UNASSIGNED_PRODUCT,
            "sous_ensemble_id": None,
            "product_family_id": int(data.get("product_family_id") or 0) or None,
        }

    def find_active_by_serial(self, serial: str) -> Product | None:
        return self.db.scalar(
            select(Product)
            .where(Product.serial == serial, Product.deleted_at.is_(None))
            .limit(1)
        )

    def find_any_by_serial(self, serial: str) -> Product | None:
        return self.db.scalar(select(Product).where(Product.serial == serial).limit(1))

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
            "corbeille": int(row.corbeille or 0),
        }

    def count_active(self) -> int:
        return self._count(Product.deleted_at.is_(None))

    def count_trash(self) -> int:
        return self._count(Product.deleted_at.is_not(None))

    @staticmethod
    def _active_search_criteria(
        search: str = "",
        product_type: str | int = "",
        product_family_id: int = 0,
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
        return criteria

    def count_active_filtered(
        self,
        search: str = "",
        product_type: str | int = "",
        product_family_id: int = 0,
    ) -> int:
        return int(
            self.db.scalar(
                select(func.count())
                .select_from(Product)
                .where(*self._active_search_criteria(search, product_type, product_family_id))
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
            .where(*self._active_search_criteria(search, product_type, product_family_id))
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
    ) -> int:
        return int(
            self.db.scalar(
                select(func.count())
                .select_from(Product)
                .where(
                    *self._active_search_criteria(search, product_type, product_family_id),
                    Product.emplacement == STOCK_LOCATION,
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
                *self._active_search_criteria(search, product_type, product_family_id),
                Product.emplacement == STOCK_LOCATION,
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

    def ship(self, serials: list[str], user: User) -> int:
        """Expedie des produits : statut ``Expédié`` ET emplacement ``Client``.

        Avant v2.23.x l'expedition ne touchait que l'emplacement (``Expedie``) ;
        le statut reste desormais coherent avec l'etape logistique. Applique a la
        liste de numeros de serie actifs en une seule mise a jour.
        """
        clean = [str(s or "").strip() for s in serials if str(s or "").strip()]
        if not clean:
            return 0
        result = self.db.execute(
            update(Product)
            .where(Product.serial.in_(clean), Product.deleted_at.is_(None))
            .values(
                statut=SHIPPED_STATUS,
                emplacement=SHIPPED_LOCATION,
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
            )
            .outerjoin(created_user, Product.created_by_user_id == created_user.id)
            .outerjoin(updated_user, Product.updated_by_user_id == updated_user.id)
            .outerjoin(Category, Product.sous_ensemble_id == Category.id)
            .outerjoin(ProductFamily, Product.product_family_id == ProductFamily.id)
            .where(Product.serial == serial, Product.deleted_at.is_(None))
            .limit(1)
        ).first()
        if row is None:
            return None
        product, created_by_username, updated_by_username, category_id, category_name, family_name, family_id = row
        payload = product_dict(product) or {}
        payload["product_family"] = family_name or ""
        payload["product_family_id"] = family_id
        payload["sous_ensemble_id"] = category_id
        payload["produit"] = category_name or product.produit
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
    ) -> int:
        return int(
            self.db.scalar(
                self._quality_join(select(func.count()).select_from(Product)).where(
                    *self._quality_list_criteria(search, product_type, product_family_id),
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
                *self._quality_list_criteria(search, product_type, product_family_id),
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
    ) -> int:
        return int(
            self.db.scalar(
                select(func.count())
                .select_from(Product)
                .outerjoin(Category, Product.sous_ensemble_id == Category.id)
                .outerjoin(ProductFamily, Product.product_family_id == ProductFamily.id)
                .join(QualityControl, Product.serial == QualityControl.serial)
                .where(
                    *self._quality_list_criteria(search, product_type, product_family_id),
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
                *self._quality_list_criteria(search, product_type, product_family_id),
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

    def count_manufacturing_sheet_candidates(
        self,
        search: str = "",
        product_type: str | int = "",
        product_family_id: int = 0,
    ) -> int:
        return int(
            self.db.scalar(
                select(func.count())
                .select_from(Product)
                .outerjoin(Category, Product.sous_ensemble_id == Category.id)
                .outerjoin(ProductFamily, Product.product_family_id == ProductFamily.id)
                .join(QualityControl, Product.serial == QualityControl.serial)
                .where(
                    *self._quality_list_criteria(search, product_type, product_family_id),
                    QualityControl.resultat == QUALITY_OK,
                    Product.statut != FINISHED_MANUFACTURING_STATUS,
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
                *self._quality_list_criteria(search, product_type, product_family_id),
                QualityControl.resultat == QUALITY_OK,
                Product.statut != FINISHED_MANUFACTURING_STATUS,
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
    ) -> int:
        return int(
            self.db.scalar(
                select(func.count())
                .select_from(Product)
                .outerjoin(Category, Product.sous_ensemble_id == Category.id)
                .outerjoin(ProductFamily, Product.product_family_id == ProductFamily.id)
                .join(QualityControl, Product.serial == QualityControl.serial)
                .where(
                    *self._quality_list_criteria(search, product_type, product_family_id),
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
                *self._quality_list_criteria(search, product_type, product_family_id),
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

    def insert_generated(self, serial: str, user: User) -> None:
        unassigned = CategoryRepository(self.db).category_by_name(UNASSIGNED_PRODUCT)
        unassigned_family_id = int(unassigned.get("family_id") or 0) if unassigned else 0
        unassigned_category_id = int(unassigned.get("id") or 0) if unassigned else 0
        self.db.execute(
            mysql_insert(Product).values(
                serial=serial,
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
        assignment = self._assignment_values(data)
        stmt = mysql_insert(Product).values(
            serial=data["serial"],
            product_family_id=assignment["product_family_id"],
            sous_ensemble_id=assignment["sous_ensemble_id"],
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

    def soft_delete_by_serial(self, serial: str, user: User) -> int:
        result = self.db.execute(
            update(Product)
            .where(Product.serial == serial, Product.deleted_at.is_(None))
            .values(
                deleted_at=func.now(),
                updated_by=user.username,
                updated_by_user_id=user.id,
                updated_at=func.now(),
            )
        )
        return int(result.rowcount or 0)

    def soft_delete_by_prefix(self, prefix: str, user: User) -> int:
        result = self.db.execute(
            update(Product)
            .where(Product.serial.like(f"{prefix}%"), Product.deleted_at.is_(None))
            .values(
                deleted_at=func.now(),
                updated_by=user.username,
                updated_by_user_id=user.id,
                updated_at=func.now(),
            )
        )
        return int(result.rowcount or 0)

    def soft_delete_by_category(self, category: str | int, user: User) -> int:
        assignment = self._assignment_values({"sous_ensemble_id": category})
        category_id = assignment.get("sous_ensemble_id")
        criteria = Product.sous_ensemble_id == category_id if category_id else Product.produit == str(category)
        result = self.db.execute(
            update(Product)
            .where(criteria, Product.deleted_at.is_(None))
            .values(
                deleted_at=func.now(),
                updated_by=user.username,
                updated_by_user_id=user.id,
                updated_at=func.now(),
            )
        )
        return int(result.rowcount or 0)

    def soft_delete_by_serials(self, serials: list[str], user: User) -> int:
        if not serials:
            return 0
        result = self.db.execute(
            update(Product)
            .where(Product.serial.in_(serials), Product.deleted_at.is_(None))
            .values(
                deleted_at=func.now(),
                updated_by=user.username,
                updated_by_user_id=user.id,
                updated_at=func.now(),
            )
        )
        return int(result.rowcount or 0)

    def restore_serial(self, serial: str, user: User) -> int:
        result = self.db.execute(
            update(Product)
            .where(Product.serial == serial, Product.deleted_at.is_not(None))
            .values(
                deleted_at=None,
                updated_by=user.username,
                updated_by_user_id=user.id,
                updated_at=func.now(),
            )
        )
        return int(result.rowcount or 0)

    def restore_all(self, user: User) -> int:
        result = self.db.execute(
            update(Product)
            .where(Product.deleted_at.is_not(None))
            .values(
                deleted_at=None,
                updated_by=user.username,
                updated_by_user_id=user.id,
                updated_at=func.now(),
            )
        )
        return int(result.rowcount or 0)

    def empty_trash(self) -> int:
        result = self.db.execute(delete(Product).where(Product.deleted_at.is_not(None)))
        return int(result.rowcount or 0)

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


class ProductAlertRepository(AbstractProductAlertRepository):
    """Alertes d'exploitation visibles par les admins."""

    MISSING_ARTICLE = "missing_article"

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_missing_article(
        self,
        serial: str,
        user: User,
        requested_value: str = "",
        message: str = "",
    ) -> ProductAlert:
        clean_serial = str(serial or "").strip()[:100]
        existing = self.db.scalar(
            select(ProductAlert)
            .where(
                ProductAlert.serial == clean_serial,
                ProductAlert.alert_type == self.MISSING_ARTICLE,
                ProductAlert.status == "open",
            )
            .limit(1)
        )
        if existing:
            return existing
        alert = ProductAlert(
            serial=clean_serial,
            alert_type=self.MISSING_ARTICLE,
            requested_value=(requested_value or MISSING_ARTICLE_CHOICE)[:150],
            message=message[:1000] if message else None,
            status="open",
            created_by_user_id=user.id,
            created_by_username=user.username,
            created_at=utc_now(),
        )
        self.db.add(alert)
        return alert

    def open_missing_article_alerts(self, limit: int = 20) -> list[dict[str, Any]]:
        rows = self.db.scalars(
            select(ProductAlert)
            .where(
                ProductAlert.alert_type == self.MISSING_ARTICLE,
                ProductAlert.status == "open",
            )
            .order_by(ProductAlert.created_at.desc(), ProductAlert.id.desc())
            .limit(max(1, min(int(limit or 20), 100)))
        ).all()
        return [
            {
                "id": row.id,
                "serial": row.serial,
                "requested_value": row.requested_value,
                "message": row.message,
                "created_by_username": row.created_by_username,
                "created_at": row.created_at,
            }
            for row in rows
        ]

    def resolve(self, alert_id: int, user: User) -> tuple[bool, str]:
        alert = self.db.get(ProductAlert, int(alert_id))
        if alert is None or alert.status != "open":
            return False, ""
        alert.status = "resolved"
        alert.resolved_by_user_id = user.id
        alert.resolved_at = utc_now()
        return True, alert.serial
