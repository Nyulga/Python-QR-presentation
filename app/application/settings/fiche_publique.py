"""Cas d'usage : synchronisation miroir + fiche produit publique (réglages).

Couche : application. Module métier : réglages — miroir/public.
Portent la transaction des réglages de synchronisation SQL miroir, de l'URL
publique et des éléments (assets) de la fiche publique. La lecture async des
fichiers uploadés et la validation de la famille restent en présentation (route) ;
ici on reçoit les données déjà lues.

Effets de bord : écritures BD (réglages, journal), éventuelle exécution de la
synchronisation miroir, écriture de fichiers d'assets ; commit.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.domain.mirror_sync import MirrorSyncService
from app.domain.public_assets import PublicAssetManager
from app.domain.repositories import AppSettingRepository, ProductLogger


def enregistrer_sync_miroir(db: Session, form, user) -> str:  # type: ignore[no-untyped-def]
    """Enregistre la config de synchronisation miroir + fiche publique, lance la
    synchro si demandé (``run_now``), journalise, commit. Retour : message à afficher."""
    settings = get_settings()
    enabled = str(form.get("enabled", "")).strip() == "1"
    settings_repo = AppSettingRepository(db)
    service = MirrorSyncService(db, settings)
    selected_fields = service.clean_public_fields([str(value) for value in form.getlist("public_fields[]")])
    selected_custom_ids = service.clean_custom_field_ids([str(value) for value in form.getlist("public_custom_field_ids[]")])
    selected_bundle_fields = service.clean_public_bundle_fields(
        [str(value) for value in form.getlist("public_bundle_fields[]")]
    )
    bundle_show_order_number = str(form.get("bundle_show_order_number", "")).strip() == "1"
    datasets = ["public_product_sheet"]
    settings_repo.set_public_product_sheet_settings(
        selected_fields,
        selected_custom_ids,
        selected_bundle_fields,
        user,
        bundle_show_order_number=bundle_show_order_number,
    )
    settings_repo.set_mirror_sync_settings(enabled, datasets, user)
    message = "Configuration de synchronisation enregistree."
    if str(form.get("run_now", "")).strip() == "1":
        result = service.run(datasets)
        settings_repo.set_mirror_sync_result(
            str(result["status"]),
            str(result["message"]),
            result.get("counts") if isinstance(result.get("counts"), dict) else {},
            user,
        )
        message = str(result["message"])
    ProductLogger(db).log(
        user,
        "*",
        "mirror_sync_settings_updated",
        None,
        {
            "enabled": enabled,
            "datasets": datasets,
            "public_fields": selected_fields,
            "public_custom_field_ids": selected_custom_ids,
            "public_bundle_fields": selected_bundle_fields,
            "bundle_show_order_number": bundle_show_order_number,
        },
    )
    db.commit()
    return message


def enregistrer_url_publique(db: Session, form, user) -> None:  # type: ignore[no-untyped-def]
    """Enregistre l'URL publique de base (encodée dans les nouveaux QR) puis commit."""
    settings_repo = AppSettingRepository(db)
    value = str(form.get("public_base_url", "")).strip()
    settings_repo.set_public_base_url(value, user)
    ProductLogger(db).log(user, "*", "public_base_url_updated", None, {"value": value})
    db.commit()


def enregistrer_assets_fiche_publique(
    db: Session, user, product_family_id: int, asset_updates: dict[str, Any]
) -> tuple[bool, str]:
    """Enregistre les éléments (assets) de la fiche publique d'une famille.

    ``asset_updates`` est déjà lu (fichiers) par la route. Retour : ``(ok, message)`` ;
    en cas d'échec de sauvegarde des assets, aucune écriture BD n'est validée.
    Effets : écriture de fichiers (assets) ; si ok, journal + commit.
    """
    assets_ok, assets_message = PublicAssetManager(get_settings()).save(asset_updates, product_family_id)
    if not assets_ok:
        return False, assets_message
    ProductLogger(db).log(
        user,
        "*",
        "public_product_sheet_assets_updated",
        None,
        {
            "product_family_id": product_family_id,
            "public_assets": [
                key
                for key, values in asset_updates.items()
                if values.get("enabled")
            ],
        },
    )
    db.commit()
    return True, assets_message
