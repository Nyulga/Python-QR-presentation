"""Parametres des DOCUMENTS publics (bons de livraison, en-tete bundle).

Lot P5 (gouvernance publication par reference) : la selection GLOBALE de champs
fiche/bundle (``fields``, ``custom_field_ids``, ``bundle_fields``,
``publish_reference``, ``publish_sav_contact``) est OBSOLETE — l'autorite est
passee aux politiques PAR REFERENCE (lots P1-P3). Ces cles ne sont PLUS ecrites.
La lecture reste TOLERANTE : les vieux JSON en base peuvent encore les porter,
elles sont simplement ignorees (jamais une erreur, jamais de purge en base).

Restent EFFECTIVES ici : les colonnes publiques des bons de livraison
(``delivery_note_fields`` + champs logistique) et la propriete du DOCUMENT
bundle ``bundle_show_order_number`` — reglees sur l'ecran Reglages Logistique.
"""

from __future__ import annotations

import json
from typing import Any


from app.domain.models import (
    User,
)


class PublicSheetSettingsMixin:
    """Parametres des documents publics (bons de livraison, en-tete bundle)."""

    PUBLIC_PRODUCT_SHEET_SETTINGS = "public_product_sheet_settings"

    # Cles ENCORE effectives de ``public_product_sheet_settings``. Toute cle du
    # JSON stocke absente d'ici est ignoree a la lecture (lecture tolerante des
    # installs pre-P5) et n'est jamais reecrite.
    DEFAULT_PUBLIC_PRODUCT_SHEET_SETTINGS = {
        "bundle_show_order_number": True,
        # Bons de livraison publies au miroir (Lot 3) : OPT-IN explicite — vide
        # par defaut, rien ne fuit sans decision du superadmin. Liste blanche vide
        # (aucune colonne d'en-tete/ligne + aucun champ logistique) = tables
        # miroir BL vides (cf. ``MirrorSyncService._sync_public_delivery_notes``).
        "delivery_note_fields": [],
        "delivery_note_custom_field_ids": [],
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
                # Lecture TOLERANTE (lot P5) : seules les cles encore effectives
                # sont relues. Les cles obsolètes d'un JSON pre-P5 (``fields``,
                # ``custom_field_ids``, ``bundle_fields``, ``publish_reference``,
                # ``publish_sav_contact``) restent en base mais ne sortent pas d'ici.
                for key in self.DEFAULT_PUBLIC_PRODUCT_SHEET_SETTINGS:
                    if key in parsed:
                        settings[key] = parsed[key]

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
        settings["delivery_note_custom_field_ids"] = self._clean_field_ids(
            settings.get("delivery_note_custom_field_ids", [])
        )
        return settings

    def set_public_document_settings(
        self,
        user: User,
        *,
        delivery_note_fields: list[str] | None = None,
        delivery_note_custom_field_ids: list[int] | None = None,
        bundle_show_order_number: bool = True,
    ) -> None:
        """Ecrit les reglages de documents publics (ecran Reglages Logistique).

        N'ecrit QUE les cles effectives : un JSON pre-P5 relu puis reenregistre
        perd ses cles obsolètes — assume et documente (elles ne gouvernent plus
        rien depuis les lots P2/P3).
        """
        clean = {
            "bundle_show_order_number": bool(bundle_show_order_number),
            "delivery_note_fields": [
                str(value or "").strip()[:80]
                for value in (delivery_note_fields or [])
                if str(value or "").strip()
            ],
            "delivery_note_custom_field_ids": self._clean_field_ids(
                delivery_note_custom_field_ids or []
            ),
        }
        self.set(self.PUBLIC_PRODUCT_SHEET_SETTINGS, json.dumps(clean, ensure_ascii=False), user)

    @staticmethod
    def _clean_field_ids(field_ids: Any) -> list[int]:
        if not isinstance(field_ids, list):
            return []
        clean: list[int] = []
        for value in field_ids:
            try:
                field_id = int(str(value or "0").strip() or "0")
            except ValueError:
                field_id = 0
            if field_id > 0 and field_id not in clean:
                clean.append(field_id)
        return clean
