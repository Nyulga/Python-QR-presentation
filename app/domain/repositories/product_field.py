"""Repository des champs personnalises de la fiche produit interne.

Couche : infrastructure (acces MySQL). Configuration des champs personnalisables
(product_custom_fields) et leurs valeurs par produit. Re-exporte par le package.
"""

from __future__ import annotations

import json
import re
import unicodedata
from typing import Any

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.orm import Session

from app.domain.repositories.base import (
    AbstractProductFieldRepository,
)
from app.domain.models import (
    ProductCustomField,
    ProductCustomFieldValue,
    Reference,
    User,
    utc_now,
)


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

    @staticmethod
    def _reference_branch(reference_id: int | None):
        """Condition SQL de portée référence pour les champs d'un sous-ensemble.

        Sans référence courante → uniquement les champs de sous-ensemble
        (``reference_id IS NULL``). Avec référence → ceux du sous-ensemble PLUS
        ceux spécifiques à cette référence (un champ scopé référence porte aussi
        son ``category_id`` parent, cf. modèle ``ProductCustomField``).
        """
        clean_ref = int(reference_id or 0)
        if not clean_ref:
            return ProductCustomField.reference_id.is_(None)
        return or_(
            ProductCustomField.reference_id.is_(None),
            ProductCustomField.reference_id == clean_ref,
        )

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
        reference_id: int | None = None,
    ) -> list[dict[str, Any]]:
        """Champs actifs pour le RENDU d'une fiche.

        Portée (v2.17.0) : ``category_id`` None/0 → champs **globaux** uniquement
        (``category_id IS NULL``) — comportement historique. Un ``category_id``
        renvoie **globaux + spécifiques** à ce sous-ensemble.

        Portée référence (v2.31.0) : avec un ``reference_id``, les champs
        spécifiques à cette référence s'ajoutent (ceux du sous-ensemble restent
        inclus). Sans référence, les champs scopés référence sont exclus.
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
                    and_(
                        ProductCustomField.category_id == int(category_id),
                        self._reference_branch(reference_id),
                    ),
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

    def active_specific_fields(
        self,
        category_id: int | None,
        entry_stage: str | None = None,
        reference_id: int | None = None,
    ) -> list[dict[str, Any]]:
        """Champs ACTIFS *spécifiques* à un sous-ensemble (``category_id`` non NULL).

        Pour le RENDU des champs propres à un sous-ensemble à une étape donnée
        (fin de fab / logistique) : renvoie uniquement les spécifiques (les globaux
        sont déjà fournis par ``active_fields``). Vide si pas de sous-ensemble.

        Portée référence (v2.31.0) : sans ``reference_id``, seuls les champs de
        sous-ensemble (``reference_id IS NULL``) ; avec, ceux de la référence
        s'ajoutent.
        """
        clean_id = int(category_id or 0)
        if not clean_id:
            return []
        statement = select(ProductCustomField).where(
            ProductCustomField.is_active.is_(True),
            ProductCustomField.category_id == clean_id,
            self._reference_branch(reference_id),
        )
        if entry_stage:
            statement = statement.where(
                ProductCustomField.entry_stage == self._clean_entry_stage(entry_stage)
            )
        rows = self.db.scalars(
            statement.order_by(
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
        reference_id: int | None = None,
        show_in_manufacturing_sheet: bool = False,
    ) -> ProductCustomField | None:
        clean_label = label.strip()[: self.MAX_LABEL_LENGTH]
        if not clean_label:
            return None
        clean_type = self._clean_field_type(field_type)
        options = self._clean_options(options_text) if clean_type == "select" else []
        clean_reference_id = int(reference_id) if reference_id else None
        clean_category_id = int(category_id) if category_id else None
        # Invariant : un champ scopé référence porte AUSSI son sous-ensemble parent
        # (déduit de la référence) → les vues globales category_id IS NULL restent
        # propres.
        if clean_reference_id and not clean_category_id:
            clean_category_id = self.db.scalar(
                select(Reference.sous_ensemble_id).where(Reference.id == clean_reference_id)
            )
        field = ProductCustomField(
            field_key=self._unique_field_key(clean_label),
            label=clean_label,
            field_type=clean_type,
            field_options=self._dump_options(options),
            sort_order=sort_order,
            is_active=is_active,
            show_in_table=show_in_table,
            show_in_manufacturing_sheet=show_in_manufacturing_sheet,
            entry_stage=self._clean_entry_stage(entry_stage),
            category_id=clean_category_id,
            reference_id=clean_reference_id,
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
            field.show_in_manufacturing_sheet = bool(item.get("show_in_manufacturing_sheet"))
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
        self, entry_stage: str, category_id: int | None = None, reference_id: int | None = None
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
        return self.active_fields(entry_stage, category_id, reference_id)

    def missing_required_labels(
        self,
        entry_stage: str,
        submitted: dict[int, str],
        existing: dict[int, str] | None = None,
        category_id: int | None = None,
        reference_id: int | None = None,
    ) -> list[str]:
        """Libelles des champs obligatoires encore vides pour cette etape.

        Un champ est satisfait si une valeur non vide est soumise dans la requete
        courante OU si une valeur a deja ete enregistree pour ce produit.
        """
        stored = existing or {}
        missing: list[str] = []
        for field in self.required_fields(entry_stage, category_id, reference_id):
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
            "show_in_manufacturing_sheet": bool(field.show_in_manufacturing_sheet),
            "entry_stage": field.entry_stage or "general",
            "sort_order": field.sort_order,
            "category_id": field.category_id,
            "reference_id": field.reference_id,
            "created_at": field.created_at,
            "updated_at": field.updated_at,
        }
