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

from app.application.settings.portal_auto_grant import apply_auto_grant_after_mirror_sync
from app.core.config import get_settings
from app.domain.mirror_sync import MirrorSyncService
from app.domain.public_assets import PublicAssetManager
from app.domain.repositories import AppSettingRepository, NameplateRepository, ProductLogger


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
    # Bons de livraison publiés au miroir (Lot 3) : colonnes d'en-tête/ligne +
    # champs logistique cochés (opt-in, cf. _sync_public_delivery_notes).
    selected_delivery_note_fields = service.clean_public_delivery_note_fields(
        [str(value) for value in form.getlist("public_delivery_note_fields[]")]
    )
    selected_delivery_note_custom_ids = service.clean_custom_field_ids(
        [str(value) for value in form.getlist("public_delivery_note_custom_field_ids[]")]
    )
    # Mission Sync SQL gouvernance publication : 2 cases cochables. Absentes du
    # form = décochées (comme ``bundle_show_order_number`` ci-dessus) — reflète
    # toujours l'état réel soumis par l'utilisateur sur CE formulaire (le défaut
    # True ne joue que quand la clé est absente du JSON stocké, cf. R2).
    publish_reference = str(form.get("publish_reference", "")).strip() == "1"
    publish_sav_contact = str(form.get("publish_sav_contact", "")).strip() == "1"
    # Consultation client SAV (lot S5) : interrupteur maître + champs optionnels
    # cochés. Même convention que les cases ci-dessus (absente du POST =
    # décochée). Les champs sont re-filtrés par la LISTE BLANCHE EN DUR côté
    # repository (``clean_rma_public_fields``) : ce qui arrive du formulaire
    # n'est pas plus digne de confiance que ce qui traîne en base.
    rma_public_enabled = str(form.get("rma_public_enabled", "")).strip() == "1"
    rma_public_fields = [str(value) for value in form.getlist("rma_public_fields[]")]
    # R-2 (lot G) : surface publique du formulaire de demande ``/sav``. INTERRUPTEUR
    # DISTINCT de ``rma_public_enabled`` ci-dessus — celui-là gouverne la COPIE des
    # dossiers vers le miroir, celui-ci l'accès ANONYME au formulaire d'entrée.
    # Même convention de case (absente du POST = décochée) : la case rendue porte
    # la valeur EFFECTIVE, donc enregistrer la page sans y toucher conserve le
    # comportement en cours au lieu de le refermer par surprise.
    public_sav_enabled = str(form.get("public_sav_enabled", "")).strip() == "1"
    datasets = ["public_product_sheet"]
    settings_repo.set_public_product_sheet_settings(
        selected_fields,
        selected_custom_ids,
        selected_bundle_fields,
        user,
        bundle_show_order_number=bundle_show_order_number,
        delivery_note_fields=selected_delivery_note_fields,
        delivery_note_custom_field_ids=selected_delivery_note_custom_ids,
        publish_reference=publish_reference,
        publish_sav_contact=publish_sav_contact,
    )
    saved_sync = settings_repo.set_mirror_sync_settings(
        enabled,
        datasets,
        user,
        rma_public_enabled=rma_public_enabled,
        rma_public_fields=rma_public_fields,
    )
    # À partir de cette écriture, la base PRIME sur ``APSYS_PUBLIC_SAV_ENABLED``
    # pour cette surface (règle documentée dans ``public_sav_enabled``).
    settings_repo.set_public_sav_enabled(public_sav_enabled, user)
    message = "Configuration de synchronisation enregistree."
    if str(form.get("run_now", "")).strip() == "1":
        result = service.run(datasets)
        settings_repo.set_mirror_sync_result(
            str(result["status"]),
            str(result["message"]),
            result.get("counts") if isinstance(result.get("counts"), dict) else {},
            user,
        )
        # Rattachement portail (mission « rattachement ») : pose les droits
        # d'accès portail manquants après une synchro RÉUSSIE. Best-effort —
        # ne modifie ni le message ni le flux de synchro.
        apply_auto_grant_after_mirror_sync(result)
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
            "public_delivery_note_fields": selected_delivery_note_fields,
            "public_delivery_note_custom_field_ids": selected_delivery_note_custom_ids,
            "publish_reference": publish_reference,
            "publish_sav_contact": publish_sav_contact,
            "rma_public_enabled": rma_public_enabled,
            # Journalise les champs RETENUS (après liste blanche), pas la saisie
            # brute : c'est ce qui sortira réellement au miroir.
            "rma_public_fields": saved_sync["rma_public_fields"],
            "public_sav_enabled": public_sav_enabled,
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


def enregistrer_identite_plaque(  # type: ignore[no-untyped-def]
    db: Session, form, user, *, can_edit_mandatory: bool = True
) -> None:
    """Enregistre l'identité fabricant GLOBALE de la plaque signalétique (#6), puis commit.

    Portée globale (une seule identité pour toute l'application) : Fabricant,
    Adresse, Téléphone, Contact, Made-in-France, activation de la plaque sur la
    fiche publique. Les specs « Conformité » (par référence) sont gérées ailleurs
    (``enregistrer_specs_plaque_reference``).

    ``can_edit_mandatory`` (mission fiche-plaque unique, D3) : l'appelant (route)
    y injecte le fait que l'utilisateur détient ``reglages.systeme``. Quand
    ``False``, ``set_template`` gèle la structure des lignes « affichage
    obligatoire » (l'utilisateur édite le contenu mais ne peut jamais dénouer
    une obligation). Décision d'autorisation prise côté présentation, appliquée
    côté domaine.
    """
    import json as _json

    repo = NameplateRepository(db)
    sections: list = []
    raw = str(form.get("template_json", "") or "").strip()
    if raw:
        try:
            parsed = _json.loads(raw)
            if isinstance(parsed, list):
                sections = parsed
        except (ValueError, TypeError):
            sections = []
    values = {
        "enabled": str(form.get("nameplate_enabled", "")).strip() == "1",
        "made_in_france": str(form.get("nameplate_made_in_france", "")).strip() == "1",
        "sections": sections,
    }
    repo.set_template(values, user, can_edit_mandatory=can_edit_mandatory)
    ProductLogger(db).log(
        user,
        "*",
        "nameplate_template_updated",
        None,
        {"enabled": values["enabled"], "section_count": len(sections)},
    )
    db.commit()


def enregistrer_specs_plaque_reference(db: Session, form, user, reference_id: int) -> int:
    """Remplace les lignes « Conformité » de plaque signalétique d'une référence (#6).

    ``form`` porte des listes parallèles ``spec_label[]`` / ``spec_value[]`` (une
    entrée par ligne, dans l'ordre d'affichage voulu). Les lignes sans libellé
    sont ignorées. Retour : nombre de lignes conservées. Commit en fin de cas d'usage.
    """
    labels = form.getlist("spec_label[]")
    values = form.getlist("spec_value[]")
    rows = [
        {"label": str(label), "value": str(values[i]) if i < len(values) else ""}
        for i, label in enumerate(labels)
    ]
    repo = NameplateRepository(db)
    kept = repo.replace_specs(reference_id, rows)
    ProductLogger(db).log(
        user, "*", "nameplate_specs_updated", None, {"reference_id": reference_id, "count": kept}
    )
    db.commit()
    return kept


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
