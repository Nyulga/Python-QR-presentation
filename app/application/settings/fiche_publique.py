"""Cas d'usage : fiche produit publique (réglages).

Couche : application. Module métier : réglages — fiche publique.
Portent la transaction de l'URL publique, de l'identité de plaque signalétique
et des éléments (assets) de la fiche publique. La lecture async des fichiers
uploadés et la validation de la famille restent en présentation (route) ;
ici on reçoit les données déjà lues.

Lot P5 : l'ex-cas d'usage ``enregistrer_sync_miroir`` (9 paramètres, un écran
fourre-tout) est ÉCLATÉ par écran — ``sync_miroir.py`` (infrastructure),
``reglages_sav.py`` (SAV), ``reglages_logistique.py`` (documents logistique).

Effets de bord : écritures BD (réglages, journal), écriture de fichiers
d'assets ; commit.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.domain.public_assets import PublicAssetManager
from app.domain.repositories import AppSettingRepository, NameplateRepository, ProductLogger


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


def enregistrer_specs_plaque_commerciale(
    db: Session, form, user, commercial_reference_id: int
) -> int:
    """Remplace les lignes « Conformité » de plaque d'une référence COMMERCIALE (#6).

    v1.2.0 : la plaque est publique, ses specs suivent la référence commerciale
    (section déménagée de la carte article vers la fenêtre « Références
    commerciales » ; les anciennes lignes article restent en base, lecture
    abandonnée). ``form`` porte des listes parallèles ``spec_label[]`` /
    ``spec_value[]`` (une entrée par ligne, dans l'ordre d'affichage voulu). Les
    lignes sans libellé sont ignorées. Retour : nombre de lignes conservées.
    Commit en fin de cas d'usage.
    """
    labels = form.getlist("spec_label[]")
    values = form.getlist("spec_value[]")
    rows = [
        {"label": str(label), "value": str(values[i]) if i < len(values) else ""}
        for i, label in enumerate(labels)
    ]
    repo = NameplateRepository(db)
    kept = repo.replace_commercial_specs(commercial_reference_id, rows)
    ProductLogger(db).log(
        user,
        "*",
        "commercial_nameplate_specs_updated",
        None,
        {"commercial_reference_id": commercial_reference_id, "count": kept},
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
