"""Cas d'usage : réglages Logistique — documents publics (écran Réglages Logistique, lot P5).

Couche : application. Module métier : réglages — logistique.
Reçoit les réglages de DOCUMENTS déménagés depuis l'écran Sync SQL (§14) :

- colonnes publiques des bons de livraison (``delivery_note_fields`` +
  champs logistique cochés — opt-in, cf. ``_sync_public_delivery_notes``) ;
- ``bundle_show_order_number`` : propriété du DOCUMENT bundle public
  (n° de commande en en-tête), PAS de la référence (§13).

Effets de bord : écritures BD (réglages, journal) ; commit.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.domain.mirror_sync import MirrorSyncService
from app.domain.repositories import AppSettingRepository, ProductLogger


def enregistrer_reglages_logistique(db: Session, form, user) -> str:  # type: ignore[no-untyped-def]
    """Enregistre les réglages logistique publics, journalise, commit.

    Même convention de cases que l'écran d'origine (absente du POST = décochée).
    Les colonnes soumises sont re-filtrées par les listes blanches serveur
    (``clean_public_delivery_note_fields`` / ``clean_custom_field_ids``).
    """
    settings = get_settings()
    settings_repo = AppSettingRepository(db)
    service = MirrorSyncService(db, settings)
    selected_delivery_note_fields = service.clean_public_delivery_note_fields(
        [str(value) for value in form.getlist("public_delivery_note_fields[]")]
    )
    selected_delivery_note_custom_ids = service.clean_custom_field_ids(
        [str(value) for value in form.getlist("public_delivery_note_custom_field_ids[]")]
    )
    bundle_show_order_number = str(form.get("bundle_show_order_number", "")).strip() == "1"
    settings_repo.set_public_document_settings(
        user,
        delivery_note_fields=selected_delivery_note_fields,
        delivery_note_custom_field_ids=selected_delivery_note_custom_ids,
        bundle_show_order_number=bundle_show_order_number,
    )
    ProductLogger(db).log(
        user,
        "*",
        "logistique_public_settings_updated",
        None,
        {
            "public_delivery_note_fields": selected_delivery_note_fields,
            "public_delivery_note_custom_field_ids": selected_delivery_note_custom_ids,
            "bundle_show_order_number": bundle_show_order_number,
        },
    )
    db.commit()
    return "Réglages logistique enregistrés."
