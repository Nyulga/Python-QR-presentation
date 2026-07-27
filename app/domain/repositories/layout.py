"""Repositories des layouts de pages et tableaux."""

from __future__ import annotations

import json
from collections.abc import Collection
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.orm import Session

from app.domain.models import (
    UserDashboardLayout,
)
from app.domain.repositories.base import _bounded_int

class PageModuleLayoutRepository:
    """Disposition des modules d'une page, validee par page et liste blanche."""

    PAGE_PREFIX = "page_modules_v3:"
    COLUMNS = 12
    MAX_Y = 120
    MAX_H = 24
    MAX_MODULES = 30
    ALLOWED_MODULES: dict[str, dict[str, dict[str, Any]]] = {
        "admin": {
            "admin_nav": {"x": 0, "y": 0, "w": 12, "h": 3},
            "admin_stats": {"x": 0, "y": 3, "w": 12, "h": 2},
            "admin_product_progress": {"x": 0, "y": 5, "w": 7, "h": 5},
            "admin_activity": {"x": 7, "y": 5, "w": 5, "h": 5},
            "admin_search": {"x": 0, "y": 10, "w": 7, "h": 3},
            "admin_product_alerts": {"x": 7, "y": 10, "w": 5, "h": 4},
            "admin_quality_alerts": {"x": 0, "y": 14, "w": 7, "h": 4},
        },
        "dashboard": {
            "module_stock": {"x": 0, "y": 0, "w": 3, "h": 3},
            "module_qc": {"x": 3, "y": 0, "w": 3, "h": 3},
            "module_alerts": {"x": 6, "y": 0, "w": 3, "h": 3},
            "module_stats": {"x": 9, "y": 0, "w": 3, "h": 3},
            "module_recent_products": {"x": 0, "y": 3, "w": 5, "h": 4},
        },
        "catalog": {
            "catalog_products": {"x": 0, "y": 0, "w": 5, "h": 6},
            "catalog_system_attributes": {"x": 5, "y": 0, "w": 4, "h": 6},
            "catalog_attribute_classes": {"x": 0, "y": 6, "w": 7, "h": 7},
        },
        "product_sheet": {
            "product_form": {"x": 0, "y": 0, "w": 7, "h": 6},
            "product_traceability": {"x": 7, "y": 0, "w": 5, "h": 4},
            "product_logs": {"x": 7, "y": 4, "w": 5, "h": 4},
        },
        "quality": {
            "quality_header": {"x": 0, "y": 0, "w": 12, "h": 2},
            "quality_sheet": {"x": 0, "y": 2, "w": 12, "h": 7},
        },
        "manufacturing_finish": {
            "manufacturing_pending": {"x": 0, "y": 0, "w": 12, "h": 7},
            "manufacturing_stock": {"x": 0, "y": 7, "w": 12, "h": 6},
        },
        "quality_settings": {
            "quality_settings_header": {"x": 0, "y": 0, "w": 12, "h": 2},
            "quality_settings_rules": {"x": 0, "y": 2, "w": 12, "h": 8},
        },
        "logistique": {
            "logistique_stock": {"x": 0, "y": 0, "w": 8, "h": 8},
            "logistique_bundles": {"x": 8, "y": 0, "w": 4, "h": 8},
        },
        "bundle_detail": {
            "bundle_summary": {"x": 0, "y": 0, "w": 5, "h": 5},
            "bundle_products": {"x": 5, "y": 0, "w": 7, "h": 5},
        },
        "serial_generate": {
            "serial_header": {"x": 0, "y": 0, "w": 12, "h": 2},
            "serial_form": {"x": 0, "y": 2, "w": 5, "h": 3},
            "serial_result": {"x": 5, "y": 2, "w": 7, "h": 4},
            "serial_errors": {"x": 0, "y": 5, "w": 5, "h": 3},
        },
        "serial_manage": {
            "serial_manage_header": {"x": 0, "y": 0, "w": 12, "h": 2},
            "serial_trash_actions": {"x": 0, "y": 2, "w": 7, "h": 6},
            "serial_restore_actions": {"x": 7, "y": 2, "w": 5, "h": 6},
        },
        "users": {
            "users_form": {"x": 0, "y": 0, "w": 4, "h": 5},
            "users_list": {"x": 4, "y": 0, "w": 8, "h": 5},
        },
        "password": {
            "password_form": {"x": 0, "y": 0, "w": 5, "h": 4},
        },
    }

    # Restrictions par PERMISSION — clé absente = aucune restriction (tout
    # utilisateur connecté). Miroir des gardes réelles des routes cibles.
    #
    # Avant 1.42.0 cette carte listait des NOMS DE RÔLE (``ADMIN_ROLES``) : un
    # rôle sur mesure, même correctement habilité, ne voyait aucun de ces
    # widgets — c'est le même défaut de promesse que l'entrée de menu
    # « Générer ». Les permissions retenues reproduisent EXACTEMENT le verdict
    # d'``ADMIN_ROLES``/``superadmin`` pour les 3 rôles système (admin les
    # détient toutes, l'opérateur aucune ; ``utilisateurs.gerer`` n'est semée
    # à aucun rôle, donc superadmin seul), et deviennent enfin justes pour un
    # rôle personnalisé.
    MODULE_REQUIRED_PERMISSIONS: dict[str, dict[str, str]] = {
        "catalog": {
            "catalog_products": "produits.creer",
            "catalog_system_attributes": "produits.modifier",
            "catalog_attribute_classes": "produits.modifier",
        },
        "serial_generate": {
            "serial_header": "series.generer",
            "serial_form": "series.generer",
            "serial_result": "series.generer",
            "serial_errors": "series.generer",
        },
        # Corbeille (1.42.0) : les widgets suivent les mêmes permissions que les
        # blocs de ``/serials/manage`` — la mise en corbeille et la restauration
        # relèvent de ``produits.corbeille``, PAS du droit de générer des séries.
        "serial_manage": {
            "serial_manage_header": "produits.corbeille",
            "serial_trash_actions": "produits.corbeille",
            "serial_restore_actions": "produits.corbeille",
        },
        "quality_settings": {
            "quality_settings_header": "qc.administrer",
            "quality_settings_rules": "qc.administrer",
        },
        "users": {
            "users_form": "utilisateurs.gerer",
            "users_list": "utilisateurs.gerer",
        },
    }

    def __init__(self, db: Session) -> None:
        self.db = db

    @classmethod
    def _page_name(cls, page_name: str) -> str:
        clean_page = str(page_name or "").strip()[:60]
        if clean_page not in cls.ALLOWED_MODULES:
            clean_page = "admin"
        return f"{cls.PAGE_PREFIX}{clean_page}"

    @classmethod
    def allowed_for_page(cls, page_name: str) -> dict[str, dict[str, Any]]:
        return cls.ALLOWED_MODULES.get(str(page_name or "").strip()[:60], {})

    @classmethod
    def allowed_for_permissions(
        cls, page_name: str, permissions: Collection[str] | None
    ) -> dict[str, dict[str, Any]]:
        """Modules accessibles pour cette page et cet ensemble de permissions.

        Un module absent de ``MODULE_REQUIRED_PERMISSIONS`` est accessible à tout
        utilisateur connecté. ``permissions`` à ``None`` signifie « pas de
        filtrage » (appels internes sans contexte utilisateur) — un ensemble VIDE,
        lui, filtre bien tout ce qui est restreint : ne pas confondre les deux.
        """
        all_modules = cls.allowed_for_page(page_name)
        if permissions is None:
            return all_modules
        page_restrictions = cls.MODULE_REQUIRED_PERMISSIONS.get(
            str(page_name or "").strip()[:60], {}
        )
        if not page_restrictions:
            return all_modules
        held = frozenset(permissions)
        return {
            mid: defaults
            for mid, defaults in all_modules.items()
            if mid not in page_restrictions or page_restrictions[mid] in held
        }

    @classmethod
    def default_layout(
        cls, page_name: str, permissions: Collection[str] | None = None
    ) -> list[dict[str, Any]]:
        return cls._pack_layout([
            {"id": module_id, **defaults, "visible": True}
            for module_id, defaults in cls.allowed_for_permissions(page_name, permissions).items()
        ])

    @classmethod
    def _pack_layout(cls, layout: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Range les modules dans une grille de 12 colonnes sans chevauchement."""

        packed: list[dict[str, Any]] = []
        hidden: list[dict[str, Any]] = []
        x = 0
        y = 0
        for item in sorted(
            layout,
            key=lambda raw: (
                _bounded_int(raw.get("y"), 0, cls.MAX_Y, 0),
                _bounded_int(raw.get("x"), 0, cls.COLUMNS - 1, 0),
                str(raw.get("id", "")),
            ),
        ):
            w = _bounded_int(item.get("w"), 1, cls.COLUMNS, cls.COLUMNS)
            if item.get("visible") is False:
                hidden.append(
                    {
                        "id": str(item.get("id", "")),
                        "x": _bounded_int(item.get("x"), 0, cls.COLUMNS - 1, 0),
                        "y": _bounded_int(item.get("y"), 0, cls.MAX_Y, 0),
                        "w": w,
                        "h": _bounded_int(item.get("h"), 1, cls.MAX_H, 2),
                        "visible": False,
                    }
                )
                continue
            if x + w > cls.COLUMNS:
                x = 0
                y += 1
            packed.append(
                {
                    "id": str(item.get("id", "")),
                    "x": x,
                    "y": min(y, cls.MAX_Y),
                    "w": w,
                    "h": _bounded_int(item.get("h"), 1, cls.MAX_H, 2),
                    "visible": bool(item.get("visible", True)),
                }
            )
            x += w
            if x >= cls.COLUMNS:
                x = 0
                y += 1
        return packed + hidden

    @classmethod
    def validate_layout(
        cls, page_name: str, raw_layout: Any, permissions: Collection[str] | None = None
    ) -> tuple[list[dict[str, Any]], list[str]]:
        """Valide et nettoie un layout.

        Les modules inconnus ou non permis sont silencieusement ignorés (pas
        d'erreur) — ils ne peuvent donc pas provoquer une remise à zéro complète
        du layout personnalisé de l'utilisateur.
        Seuls les problèmes de format (pas une liste) restent des erreurs fatales.
        """
        # "Page non personnalisable" = la page n'existe pas du tout dans le registre.
        # Si la page existe mais que l'utilisateur n'a droit à aucun module, on
        # retourne une liste vide sans erreur (accès silencieusement restreint).
        if not cls.allowed_for_page(page_name):
            return [], ["Page non personnalisable."]
        allowed = cls.allowed_for_permissions(page_name, permissions)
        if not allowed:
            return [], []
        defaults = cls.default_layout(page_name, permissions)
        defaults_by_id = {item["id"]: item for item in defaults}
        if not isinstance(raw_layout, list):
            return defaults, ["Format de disposition invalide."]

        errors: list[str] = []
        cleaned: list[dict[str, Any]] = []
        seen: set[str] = set()
        for raw_item in raw_layout[: cls.MAX_MODULES]:
            if not isinstance(raw_item, dict):
                continue  # item malformé — ignoré silencieusement
            module_id = str(raw_item.get("id", "")).strip()
            if module_id not in allowed:
                continue  # module inconnu ou non permis — ignoré
            if module_id in seen:
                continue  # doublon — ignoré
            seen.add(module_id)
            default = defaults_by_id[module_id]
            w = _bounded_int(raw_item.get("w"), 1, cls.COLUMNS, int(default["w"]))
            x = _bounded_int(raw_item.get("x"), 0, cls.COLUMNS - 1, int(default["x"]))
            if x + w > cls.COLUMNS:
                x = max(0, cls.COLUMNS - w)
            cleaned.append(
                {
                    "id": module_id,
                    "x": x,
                    "y": _bounded_int(raw_item.get("y"), 0, cls.MAX_Y, int(default["y"])),
                    "w": w,
                    "h": _bounded_int(raw_item.get("h"), 1, cls.MAX_H, int(default["h"])),
                    "visible": bool(raw_item.get("visible", True)),
                }
            )

        for default in defaults:
            if default["id"] not in seen:
                cleaned.append(dict(default))
        return cls._pack_layout(cleaned), errors

    def get_layout(
        self, user_id: int, page_name: str, permissions: Collection[str] | None = None
    ) -> list[dict[str, Any]]:
        row = self.db.scalar(
            select(UserDashboardLayout)
            .where(
                UserDashboardLayout.user_id == user_id,
                UserDashboardLayout.page_name == self._page_name(page_name),
            )
            .limit(1)
        )
        if row is None:
            return self.default_layout(page_name, permissions)
        try:
            raw_layout = json.loads(row.layout_json)
        except json.JSONDecodeError:
            return self.default_layout(page_name, permissions)
        layout, errors = self.validate_layout(page_name, raw_layout, permissions)
        return self.default_layout(page_name, permissions) if errors else layout

    def save_layout(
        self,
        user_id: int,
        page_name: str,
        raw_layout: Any,
        permissions: Collection[str] | None = None,
    ) -> tuple[list[dict[str, Any]], list[str]]:
        layout, errors = self.validate_layout(page_name, raw_layout, permissions)
        if errors:
            return layout, errors
        stmt = mysql_insert(UserDashboardLayout).values(
            user_id=user_id,
            page_name=self._page_name(page_name),
            layout_json=json.dumps(layout, ensure_ascii=False),
            updated_at=func.now(),
        )
        stmt = stmt.on_duplicate_key_update(
            layout_json=stmt.inserted.layout_json,
            updated_at=func.now(),
        )
        self.db.execute(stmt)
        return layout, []

    def reset_layout(self, user_id: int, page_name: str) -> None:
        self.db.execute(
            delete(UserDashboardLayout).where(
                UserDashboardLayout.user_id == user_id,
                UserDashboardLayout.page_name == self._page_name(page_name),
            )
        )


class TableColumnLayoutRepository:
    """Ordre personnel des colonnes de tableaux, sans HTML utilisateur."""

    PAGE_PREFIX = "table_columns:"
    TABLE_PRODUCTS = "products"
    TABLE_BUNDLE_PRODUCTS = "bundle_products"
    MAX_COLUMNS = 80

    def __init__(self, db: Session) -> None:
        self.db = db

    @classmethod
    def product_columns(
        cls,
        product_labels: dict[str, str],
        custom_fields: list[dict[str, Any]],
        ui_texts: dict[str, str] | None = None,
    ) -> list[dict[str, Any]]:
        texts = ui_texts or {}
        columns: list[dict[str, Any]] = [
            {
                "id": "serial",
                "kind": "serial",
                "ui_key": "products.column_serial",
                "label": texts.get("products.column_serial")
                or product_labels.get("serial", "Serial"),
                "required": True,
            },
            {
                "id": "product_family",
                "kind": "product_family",
                "ui_key": "products.column_family",
                "label": texts.get("products.column_family")
                or product_labels.get("product_family", "Produit"),
                # v2.34.0 : la famille (« Produit ») n'est plus qu'un tri auto-dérivé
                # du sous-ensemble → masquée par défaut, réactivable dans le
                # personnalisateur de colonnes.
                "default_visible": False,
            },
            {
                "id": "produit",
                "kind": "produit",
                "ui_key": "products.column_product",
                "label": texts.get("products.column_product")
                or product_labels.get("produit", "Sous-ensemble"),
            },
            {
                "id": "reference_code",
                "kind": "reference_code",
                "ui_key": "products.column_reference",
                "label": texts.get("products.column_reference") or "Réf",
            },
            {
                "id": "reference_designation",
                "kind": "reference_designation",
                "ui_key": "products.column_designation",
                "label": texts.get("products.column_designation") or "Désignation",
            },
            {
                "id": "statut",
                "kind": "statut",
                "ui_key": "products.column_status",
                "label": texts.get("products.column_status")
                or product_labels.get("statut", "Statut"),
            },
            {
                "id": "emplacement",
                "kind": "emplacement",
                "ui_key": "products.column_emplacement",
                "label": texts.get("products.column_emplacement")
                or product_labels.get("emplacement", "Emplacement"),
            },
            {
                "id": "client",
                "kind": "client",
                "ui_key": "products.column_client",
                "label": texts.get("products.column_client")
                or product_labels.get("client", "Client"),
            },
            {
                "id": "date_fab",
                "kind": "date_fab",
                "ui_key": "products.column_date",
                "label": texts.get("products.column_date")
                or product_labels.get("date_fab", "Date"),
            },
            {
                "id": "ordre_fabrication",
                "kind": "ordre_fabrication",
                "ui_key": "settings.fields.ordre_fabrication",
                "label": texts.get("settings.fields.ordre_fabrication")
                or product_labels.get("ordre_fabrication", "Ordre de fabrication"),
            },
            {
                # #4 facturation : colonnes optionnelles (masquées par défaut,
                # activables dans le personnalisateur de colonnes).
                "id": "order_number",
                "kind": "order_number",
                "ui_key": "facturation.order_number",
                "label": texts.get("facturation.order_number") or "N° de commande",
                "default_visible": False,
            },
            {
                "id": "facture",
                "kind": "facture",
                "ui_key": "facturation.invoiced",
                "label": texts.get("facturation.invoiced") or "Facturé",
                "default_visible": False,
            },
        ]
        for field in custom_fields:
            field_id = int(field["id"])
            columns.append(
                {
                    "id": f"custom_{field_id}",
                    "kind": "custom",
                    "field_id": field_id,
                    "ui_key": "",
                    "label": str(field.get("label") or "").strip()[:120] or f"Champ {field_id}",
                    "default_visible": bool(field.get("show_in_table", True)),
                }
            )
        columns.extend(
            [
                {
                    "id": "updated_by",
                    "kind": "updated_by",
                    "ui_key": "products.column_updated_by",
                    "label": texts.get("products.column_updated_by")
                    or product_labels.get("updated_by", "Derniere modif par"),
                    # v2.34.0 : métadonnées masquées par défaut (réactivables dans le
                    # personnalisateur) — la vue par défaut suit la liste demandée PO.
                    "default_visible": False,
                },
                {
                    "id": "updated_at",
                    "kind": "updated_at",
                    "ui_key": "products.column_updated_at",
                    "label": texts.get("products.column_updated_at")
                    or product_labels.get("updated_at", "Derniere modif le"),
                    "default_visible": False,
                },
                {
                    "id": "action",
                    "kind": "action",
                    "ui_key": "products.column_action",
                    "label": texts.get("products.column_action")
                    or product_labels.get("action", "Action"),
                    "required": True,
                },
            ]
        )
        return columns

    @classmethod
    def bundle_product_columns(cls, ui_texts: dict[str, str] | None = None) -> list[dict[str, Any]]:
        texts = ui_texts or {}
        return [
            {
                "id": "serial",
                "kind": "serial",
                "ui_key": "quality.serial",
                "label": texts.get("quality.serial", "Numero"),
                "required": True,
            },
            {
                "id": "product_family",
                "kind": "product_family",
                "ui_key": "products.family_filter",
                "label": texts.get("products.family_filter", "Produit"),
            },
            {
                "id": "produit",
                "kind": "produit",
                "ui_key": "quality.article_type",
                "label": texts.get("quality.article_type", "Sous-ensemble"),
            },
            {
                "id": "ordre_fabrication",
                "kind": "ordre_fabrication",
                "ui_key": "settings.fields.ordre_fabrication",
                "label": texts.get("settings.fields.ordre_fabrication", "Ordre de fabrication"),
            },
            {
                "id": "statut",
                "kind": "statut",
                "ui_key": "dashboard.status_label",
                "label": texts.get("dashboard.status_label", "Statut"),
            },
            {
                "id": "emplacement",
                "kind": "emplacement",
                "ui_key": "products.column_emplacement",
                "label": texts.get("products.column_emplacement", "Emplacement"),
            },
            {
                "id": "date_fab",
                "kind": "date_fab",
                "ui_key": "products.column_date",
                "label": texts.get("products.column_date", "Date fabrication"),
            },
            {
                "id": "fiche",
                "kind": "fiche",
                "ui_key": "dashboard.history",
                "label": texts.get("dashboard.history", "Fiche"),
                "required": True,
            },
        ]

    @classmethod
    def _page_name(cls, table_name: str) -> str:
        clean_table = str(table_name or cls.TABLE_PRODUCTS).strip()[:60] or cls.TABLE_PRODUCTS
        return f"{cls.PAGE_PREFIX}{clean_table}"

    @classmethod
    def validate_columns(
        cls,
        raw_columns: Any,
        default_columns: list[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], list[str]]:
        allowed = {str(column["id"]): column for column in default_columns}
        default_order = [str(column["id"]) for column in default_columns]
        if not isinstance(raw_columns, list):
            return [
                {
                    "id": column_id,
                    "visible": bool(allowed[column_id].get("default_visible", True)),
                }
                for column_id in default_order
            ], [
                "Format de colonnes invalide."
            ]

        errors: list[str] = []
        cleaned: list[dict[str, Any]] = []
        seen: set[str] = set()
        for raw_item in raw_columns[: cls.MAX_COLUMNS]:
            if isinstance(raw_item, str):
                column_id = raw_item.strip()
                visible = True
            elif isinstance(raw_item, dict):
                column_id = str(raw_item.get("id", "")).strip()
                visible = bool(raw_item.get("visible", True))
            else:
                errors.append("Une colonne est invalide.")
                continue
            if column_id not in allowed:
                errors.append(f"Colonne inconnue refusee : {column_id or 'vide'}.")
                continue
            if column_id in seen:
                errors.append(f"Colonne en doublon refusee : {column_id}.")
                continue
            seen.add(column_id)
            if allowed[column_id].get("required"):
                visible = True
            cleaned.append({"id": column_id, "visible": visible})

        for column_id in default_order:
            if column_id not in seen:
                cleaned.append(
                    {
                        "id": column_id,
                        "visible": bool(allowed[column_id].get("default_visible", True)),
                    }
                )

        return cleaned, errors

    def get_columns(
        self,
        user_id: int,
        table_name: str,
        default_columns: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        return [
            column for column in self.get_column_preferences(user_id, table_name, default_columns)
            if column.get("visible")
        ]

    def get_column_preferences(
        self,
        user_id: int,
        table_name: str,
        default_columns: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        page_name = self._page_name(table_name)
        row = self.db.scalar(
            select(UserDashboardLayout)
            .where(
                UserDashboardLayout.user_id == user_id,
                UserDashboardLayout.page_name == page_name,
            )
            .limit(1)
        )
        if row is None:
            layout = [
                {"id": column["id"], "visible": bool(column.get("default_visible", True))}
                for column in default_columns
            ]
        else:
            try:
                raw_layout = json.loads(row.layout_json)
            except json.JSONDecodeError:
                raw_layout = []
            layout, errors = self.validate_columns(raw_layout, default_columns)
            if errors:
                layout = [
                    {"id": column["id"], "visible": bool(column.get("default_visible", True))}
                    for column in default_columns
                ]

        defaults_by_id = {str(column["id"]): column for column in default_columns}
        resolved: list[dict[str, Any]] = []
        for item in layout:
            column = defaults_by_id.get(str(item["id"]))
            if column:
                resolved.append({**column, "visible": bool(item.get("visible", True))})
        return resolved

    def save_columns(
        self,
        user_id: int,
        table_name: str,
        raw_columns: Any,
        default_columns: list[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], list[str]]:
        layout, errors = self.validate_columns(raw_columns, default_columns)
        if errors:
            return layout, errors
        stmt = mysql_insert(UserDashboardLayout).values(
            user_id=user_id,
            page_name=self._page_name(table_name),
            layout_json=json.dumps(layout, ensure_ascii=False),
            updated_at=func.now(),
        )
        stmt = stmt.on_duplicate_key_update(
            layout_json=stmt.inserted.layout_json,
            updated_at=func.now(),
        )
        self.db.execute(stmt)
        return layout, []

    def reset_columns(self, user_id: int, table_name: str) -> None:
        self.db.execute(
            delete(UserDashboardLayout).where(
                UserDashboardLayout.user_id == user_id,
                UserDashboardLayout.page_name == self._page_name(table_name),
            )
        )
