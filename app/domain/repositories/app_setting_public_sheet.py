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
        # Bons de livraison publiés au miroir (Lot 3) : OPT-IN explicite — vide
        # par défaut, rien ne fuit sans décision du superadmin. Liste blanche vide
        # (aucune colonne d'en-tête/ligne + aucun champ logistique) = tables
        # miroir BL vides (cf. ``MirrorSyncService._sync_public_delivery_notes``).
        "delivery_note_fields": [],
        "delivery_note_custom_field_ids": [],
        # Mission Sync SQL gouvernance publication : par défaut ACTIVÉS (R1/R2 —
        # une install existante sans ces clés en JSON doit publier EXACTEMENT
        # comme avant, aucune fiche publique ne change au déploiement).
        "publish_reference": True,
        "publish_sav_contact": True,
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
        delivery_note_fields = settings.get("delivery_note_fields", [])
        if isinstance(delivery_note_fields, list):
            settings["delivery_note_fields"] = [
                str(value or "").strip()[:80]
                for value in delivery_note_fields
                if str(value or "").strip()
            ]
        else:
            settings["delivery_note_fields"] = []
        dn_custom_ids = settings.get("delivery_note_custom_field_ids", [])
        clean_dn_custom_ids: list[int] = []
        if isinstance(dn_custom_ids, list):
            for value in dn_custom_ids:
                try:
                    field_id = int(str(value or "0").strip() or "0")
                except ValueError:
                    field_id = 0
                if field_id > 0 and field_id not in clean_dn_custom_ids:
                    clean_dn_custom_ids.append(field_id)
        settings["delivery_note_custom_field_ids"] = clean_dn_custom_ids
        # R2 : clé absente du JSON existant (installs pré-mission) → défaut True
        # via ``settings.get(key, True)`` — jamais False par accident de lecture.
        settings["publish_reference"] = bool(settings.get("publish_reference", True))
        settings["publish_sav_contact"] = bool(settings.get("publish_sav_contact", True))
        return settings

    def set_public_product_sheet_settings(
        self,
        fields: list[str],
        custom_field_ids: list[int],
        bundle_fields: list[str],
        user: User,
        bundle_show_order_number: bool = True,
        delivery_note_fields: list[str] | None = None,
        delivery_note_custom_field_ids: list[int] | None = None,
        publish_reference: bool = True,
        publish_sav_contact: bool = True,
    ) -> None:
        clean_custom_ids = self._clean_field_ids(custom_field_ids)
        clean_dn_custom_ids = self._clean_field_ids(delivery_note_custom_field_ids or [])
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
            "delivery_note_fields": [
                str(value or "").strip()[:80]
                for value in (delivery_note_fields or [])
                if str(value or "").strip()
            ],
            "delivery_note_custom_field_ids": clean_dn_custom_ids,
            "publish_reference": bool(publish_reference),
            "publish_sav_contact": bool(publish_sav_contact),
        }
        self.set(self.PUBLIC_PRODUCT_SHEET_SETTINGS, json.dumps(clean, ensure_ascii=False), user)

    @staticmethod
    def _clean_field_ids(field_ids: list[int]) -> list[int]:
        clean: list[int] = []
        for value in field_ids:
            try:
                field_id = int(str(value or "0").strip() or "0")
            except ValueError:
                field_id = 0
            if field_id > 0 and field_id not in clean:
                clean.append(field_id)
        return clean
