"""Parametres de la fiche produit publique (champs exposes, bundle)."""

from __future__ import annotations

import json
from typing import Any


from app.domain.models import (
    User,
)


class PublicSheetSettingsMixin:
    """Parametres de la fiche produit publique (champs exposes, bundle)."""

    PUBLIC_PRODUCT_SHEET_SETTINGS = "public_product_sheet_settings"

    DEFAULT_PUBLIC_PRODUCT_SHEET_SETTINGS = {
        "fields": ["serial", "product_family", "sous_ensemble", "statut"],
        "custom_field_ids": [],
        "bundle_fields": [
            "product_serial",
            "product_family",
            "sous_ensemble",
            "ordre_fabrication",
            "statut",
            "emplacement",
            "date_fab",
        ],
        "bundle_show_order_number": True,
    }

    def public_product_sheet_settings(self) -> dict[str, Any]:
        settings = dict(self.DEFAULT_PUBLIC_PRODUCT_SHEET_SETTINGS)
        raw = self.get(self.PUBLIC_PRODUCT_SHEET_SETTINGS, "")
        if raw:
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = {}
            if isinstance(parsed, dict):
                settings.update(parsed)

        fields = settings.get("fields", [])
        if isinstance(fields, list):
            settings["fields"] = [
                str(value or "").strip()[:80]
                for value in fields
                if str(value or "").strip()
            ]
        else:
            settings["fields"] = list(self.DEFAULT_PUBLIC_PRODUCT_SHEET_SETTINGS["fields"])

        custom_ids = settings.get("custom_field_ids", [])
        clean_custom_ids: list[int] = []
        if isinstance(custom_ids, list):
            for value in custom_ids:
                try:
                    field_id = int(str(value or "0").strip() or "0")
                except ValueError:
                    field_id = 0
                if field_id > 0 and field_id not in clean_custom_ids:
                    clean_custom_ids.append(field_id)
        settings["custom_field_ids"] = clean_custom_ids
        bundle_fields = settings.get("bundle_fields", [])
        if isinstance(bundle_fields, list):
            settings["bundle_fields"] = [
                str(value or "").strip()[:80]
                for value in bundle_fields
                if str(value or "").strip()
            ]
        else:
            settings["bundle_fields"] = list(
                self.DEFAULT_PUBLIC_PRODUCT_SHEET_SETTINGS["bundle_fields"]
            )
        settings["bundle_show_order_number"] = bool(
            settings.get("bundle_show_order_number", True)
        )
        return settings

    def set_public_product_sheet_settings(
        self,
        fields: list[str],
        custom_field_ids: list[int],
        bundle_fields: list[str],
        user: User,
        bundle_show_order_number: bool = True,
    ) -> None:
        clean_custom_ids: list[int] = []
        for value in custom_field_ids:
            try:
                field_id = int(str(value or "0").strip() or "0")
            except ValueError:
                field_id = 0
            if field_id > 0 and field_id not in clean_custom_ids:
                clean_custom_ids.append(field_id)
        clean = {
            "fields": [
                str(value or "").strip()[:80]
                for value in fields
                if str(value or "").strip()
            ],
            "custom_field_ids": clean_custom_ids,
            "bundle_fields": [
                str(value or "").strip()[:80]
                for value in bundle_fields
                if str(value or "").strip()
            ],
            "bundle_show_order_number": bool(bundle_show_order_number),
        }
        self.set(self.PUBLIC_PRODUCT_SHEET_SETTINGS, json.dumps(clean, ensure_ascii=False), user)
