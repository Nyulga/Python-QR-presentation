"""Service du referentiel produit : familles, sous-ensembles, classes d attributs."""

from __future__ import annotations

from typing import Any

from app.domain.models import User
from app.domain.repositories import (
    AbstractCategoryRepository,
    AbstractProductFieldRepository,
    AbstractProductLogger,
    ReferenceRepository,
)


class ProductCatalogService:
    """Gestion des classes metier rattachees aux produits."""

    def __init__(
        self,
        categories: AbstractCategoryRepository,
        fields: AbstractProductFieldRepository,
        logger: AbstractProductLogger,
        references: ReferenceRepository | None = None,
    ) -> None:
        self.categories = categories
        self.fields = fields
        self.logger = logger
        # Optionnel : seul le référentiel (CRUD références) l'injecte ; les autres
        # usages du service catalogue n'en ont pas besoin (rétrocompatible).
        self.references = references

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

    def save_product_references(self, form: Any, user: User) -> dict[str, Any]:
        """Ajoute / renomme des références ARTICLE sous un sous-ensemble (référentiel).

        Formulaire attendu (correctif UI v1.2.1 — 4 champs par carte) :
          - ajout : ``reference_category_id`` + ``new_reference_code`` +
            ``new_reference_designation`` [+ ``new_reference_commercial_code`` +
            ``new_reference_commercial_designation``] ;
          - édition : ``reference_id[]`` + ``reference_code_<id>`` +
            ``reference_designation_<id>`` [+ ``reference_commercial_code_<id>`` +
            ``reference_commercial_designation_<id>``].
        Un code article en doublon (unicité globale) est ignoré silencieusement :
        la référence existante n'est pas écrasée (``add`` renvoie None).

        Champs commerciaux : code saisi → ``get_or_create`` par code (re-liaison,
        partage possible) ; désignation saisie → mise à jour de la désignation de
        la commerciale LIÉE (identité publique commune) ; vides à la création →
        auto-création au même code/désignation que l'article ; vides à l'édition
        → inchangés (le lien obligatoire n'est jamais vidé). Détail des règles :
        ``ReferenceRepository.add`` / ``set_commercial_identity``.
        """
        result: dict[str, Any] = {"new_reference": False, "renamed": 0}
        if self.references is None:
            return result
        for raw_id in form.getlist("reference_id[]"):
            ref_id = self._to_int(raw_id)
            if not ref_id:
                continue
            code = str(form.get(f"reference_code_{ref_id}", "")).strip()
            designation = str(form.get(f"reference_designation_{ref_id}", "")).strip()
            if not code:
                continue
            renamed = self.references.update(ref_id, code, designation)
            commercial_changed = self.references.set_commercial_identity(
                ref_id,
                str(form.get(f"reference_commercial_code_{ref_id}", "")).strip(),
                str(form.get(f"reference_commercial_designation_{ref_id}", "")).strip(),
            )
            if renamed or commercial_changed:
                result["renamed"] += 1
        new_code = str(form.get("new_reference_code", "")).strip()
        category_id = self._to_int(form.get("reference_category_id", "0"))
        if new_code and category_id:
            created = self.references.add(
                category_id,
                new_code,
                str(form.get("new_reference_designation", "")).strip(),
                commercial_code=str(form.get("new_reference_commercial_code", "")).strip(),
                commercial_designation=str(
                    form.get("new_reference_commercial_designation", "")
                ).strip(),
            )
            result["new_reference"] = bool(created)
        self.logger.log(user, "*", "product_references_updated", None, result)
        return result

    def delete_product_reference(self, reference_id: int, user: User) -> dict[str, Any]:
        """Supprime une référence si rien ne la porte (produits / champs / règles QC)."""
        if self.references is None:
            return {"deleted": False, "label": "", "usage_count": 0}
        deleted, code, usage_count = self.references.delete_unused(reference_id)
        result = {"deleted": deleted, "label": code, "usage_count": usage_count}
        if deleted:
            self.logger.log(user, "*", "product_reference_deleted", {"code": code}, None)
        return result

    def set_reference_active(self, reference_id: int, is_active: bool, user: User) -> bool:
        """Archive / réactive une référence (la retire des menus sans perte d'historique)."""
        if self.references is None:
            return False
        changed = self.references.set_active(reference_id, is_active)
        if changed:
            self.logger.log(
                user,
                "*",
                "product_reference_archived" if not is_active else "product_reference_restored",
                None,
                {"reference_id": reference_id, "is_active": is_active},
            )
        return changed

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
                    # Affichage du champ (spécifique) dans le PDF de fin de fabrication —
                    # bascule cachée `field_show_in_sheet_<id>` (1/0). Absent => 0 (opt-in).
                    "show_in_manufacturing_sheet": self._is_truthy(
                        form.get(f"field_show_in_sheet_{field_id}", "0")
                    ),
                    "entry_stage": str(form.get(f"field_entry_stage_{field_id}", "general")).strip(),
                }
            )

        changed = self.fields.update_fields(updates)
        new_label = str(form.get("new_field_label", "")).strip()
        if new_label:
            # BUG-3 (recette prod) : l'éditeur « + valeur » soumet des valeurs
            # individuelles (``new_field_options[]``). On accepte AUSSI l'ancienne
            # saisie « séparées par des virgules » (``new_field_options``) pour la
            # rétro-compatibilité. ``_clean_options`` découpe ensuite sur , ; et
            # retours ligne, et dédoublonne.
            option_parts = [str(value) for value in form.getlist("new_field_options[]")]
            option_parts.append(str(form.get("new_field_options", "")))
            new_options = "\n".join(part for part in option_parts if part.strip())
            # Portée (v2.17.0) : new_field_category_id présent => champ spécifique à
            # ce sous-ensemble ; absent/0 => global. Même logique d'étape dans les
            # deux cas (general / production / logistique).
            new_category_id = self._to_int(form.get("new_field_category_id", "0")) or None
            # Portée référence (v2.33.0) : new_field_reference_id présent => champ
            # PROPRE à cette référence (add() en déduit/valide le sous-ensemble parent).
            new_reference_id = self._to_int(form.get("new_field_reference_id", "0")) or None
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
                reference_id=new_reference_id,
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
