"""Service du referentiel produit : familles, sous-ensembles, classes d attributs."""

from __future__ import annotations

from typing import Any

from app.domain.models import User
from app.domain.repositories import (
    AbstractCategoryRepository,
    AbstractProductFieldRepository,
    AbstractProductLogger,
)


class ProductCatalogService:
    """Gestion des classes metier rattachees aux produits."""

    def __init__(
        self,
        categories: AbstractCategoryRepository,
        fields: AbstractProductFieldRepository,
        logger: AbstractProductLogger,
    ) -> None:
        self.categories = categories
        self.fields = fields
        self.logger = logger

    def save_product_categories(self, form: Any, user: User) -> dict[str, Any]:
        result: dict[str, Any] = {
            "new_family": False,
            "renamed_families": 0,
            "renamed_products": 0,
            "new_category": False,
            "deleted": 0,
            "blocked": [],
        }
        for raw_id in form.getlist("family_id[]"):
            family_id = self._to_int(raw_id)
            if not family_id:
                continue
            if self.categories.rename_family(
                family_id,
                str(form.get(f"family_name_{family_id}", "")).strip(),
            ):
                result["renamed_families"] += 1

        new_family = str(form.get("new_family_name", "")).strip()
        if new_family:
            self.categories.add_family(new_family)
            result["new_family"] = True

        for raw_id in form.getlist("category_id[]"):
            category_id = self._to_int(raw_id)
            if not category_id:
                continue
            result["renamed_products"] += self.categories.rename(
                category_id,
                str(form.get(f"category_name_{category_id}", "")).strip(),
                self._to_int(form.get(f"category_family_id_{category_id}", "0")),
            )

        new_category = str(form.get("new_category_name", "")).strip()
        if new_category:
            self.categories.add(
                new_category,
                self._to_int(form.get("new_category_family_id", "0")),
            )
            result["new_category"] = True

        # Ajout contextuel par Produit : chaque volet du referentiel poste un champ
        # new_category_name_{family_id}, qui cree le sous-ensemble directement
        # rattache au Produit selectionne (les champs vides des autres volets sont ignores).
        for family in self.categories.family_rows():
            family_id = self._to_int(family.get("id"))
            if not family_id:
                continue
            pane_new = str(form.get(f"new_category_name_{family_id}", "")).strip()
            if pane_new:
                self.categories.add(pane_new, family_id)
                result["new_category"] = True

        self.logger.log(user, "*", "product_categories_updated", None, result)
        return result

    def delete_product_family(self, family_id: int, user: User) -> dict[str, Any]:
        deleted, family_name, usage_count = self.categories.delete_family_unused(family_id)
        result = {
            "deleted": deleted,
            "label": family_name,
            "usage_count": usage_count,
        }
        if deleted:
            self.logger.log(
                user,
                "*",
                "product_family_deleted",
                {"family": family_name},
                None,
            )
        return result

    def delete_product_category(self, category_id: int, user: User) -> dict[str, Any]:
        deleted, category_name, usage_count = self.categories.delete_unused(category_id)
        result = {
            "deleted": deleted,
            "label": category_name,
            "usage_count": usage_count,
        }
        if deleted:
            self.logger.log(
                user,
                "*",
                "product_category_deleted",
                {"category": category_name},
                None,
            )
        return result

    def save_attribute_classes(self, form: Any, user: User) -> int:
        updates: list[dict[str, Any]] = []
        for raw_id in form.getlist("field_id[]"):
            field_id = self._to_int(raw_id)
            if not field_id:
                continue
            updates.append(
                {
                    "id": field_id,
                    "label": str(form.get(f"field_label_{field_id}", "")).strip(),
                    "field_type": "select",
                    "options_text": self._options_text(form, field_id),
                    "sort_order": self._to_int(form.get(f"field_order_{field_id}", "0")),
                    # v2.2.0 : la visibilité sur la fiche interne redevient un choix
                    # (bascule de la maquette). `is_active` = champ affiché sur la fiche
                    # ET exigé aux étapes logistique/fin de fabrication. La bascule est
                    # portée par un input caché `field_active_<id>` (1/0) synchronisé en JS ;
                    # par sécurité, valeur absente => visible (on ne masque pas par accident).
                    # `show_in_table` reste ON : l'affichage des colonnes se règle dans l'onglet Produits.
                    "is_active": self._is_truthy(form.get(f"field_active_{field_id}", "1")),
                    "show_in_table": True,
                    "entry_stage": str(form.get(f"field_entry_stage_{field_id}", "general")).strip(),
                }
            )

        changed = self.fields.update_fields(updates)
        new_label = str(form.get("new_field_label", "")).strip()
        if new_label:
            new_options = str(form.get("new_field_options", "")).strip()
            # Portée (v2.17.0) : new_field_category_id présent => champ spécifique à
            # ce sous-ensemble ; absent/0 => global. Même logique d'étape dans les
            # deux cas (general / production / logistique).
            new_category_id = self._to_int(form.get("new_field_category_id", "0")) or None
            self.fields.add(
                new_label,
                self._to_int(form.get("new_field_order", "0")),
                user,
                "select",
                new_options,
                # v2.2.0 : visibilité fiche interne (is_active) choisie à la création
                # via `new_field_active` (par défaut visible). show_in_table reste ON
                # (colonnes gérées dans l'onglet Produits).
                self._is_truthy(form.get("new_field_active", "1")),
                True,
                str(form.get("new_field_entry_stage", "general")).strip(),
                new_category_id,
            )
            changed += 1

        self.logger.log(
            user,
            "*",
            "product_classes_updated",
            None,
            {"changed": changed, "new_class": bool(new_label)},
        )
        return changed

    def delete_attribute_class(self, field_id: int, user: User) -> dict[str, Any]:
        deleted, label, usage_count = self.fields.delete_unused(field_id)
        result = {
            "deleted": deleted,
            "label": label,
            "usage_count": usage_count,
        }
        if deleted:
            self.logger.log(
                user,
                "*",
                "product_class_deleted",
                {"field_id": field_id, "label": label},
                None,
            )
        return result

    @staticmethod
    def _to_int(value: Any) -> int:
        try:
            return int(str(value or "0").strip() or "0")
        except ValueError:
            return 0

    @staticmethod
    def _is_truthy(value: Any) -> bool:
        """Interprète une bascule de formulaire (input caché 1/0)."""
        return str(value or "").strip().lower() not in ("", "0", "false", "off", "no")

    @staticmethod
    def _options_text(form: Any, field_id: int) -> str:
        options: list[str] = []
        for raw_value in form.getlist(f"field_option_{field_id}[]"):
            value = str(raw_value or "").strip()
            if value:
                options.append(value)
        new_value = str(form.get(f"field_new_option_{field_id}", "")).strip()
        if new_value:
            options.append(new_value)
        return "\n".join(options)
