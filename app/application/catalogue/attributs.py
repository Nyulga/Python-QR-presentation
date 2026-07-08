"""Cas d'usage : attributs produit (classes de champs + champs système « standard »).

Couche : application. Module métier : catalogue — attributs.
Portent la transaction de l'enregistrement/suppression des classes d'attributs
(colonnes du tableau produits) et des options/étapes des champs système natifs
(client, emplacement…) du bloc « Informations standard ».

Effets de bord : écritures BD (champs, réglages système, journal) + commit/rollback.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.domain.repositories import (
    AppSettingRepository,
    CategoryRepository,
    ProductFieldRepository,
    ProductLogger,
)
from app.domain.services import ProductCatalogService


def _catalog(db: Session) -> ProductCatalogService:
    return ProductCatalogService(
        CategoryRepository(db),
        ProductFieldRepository(db),
        ProductLogger(db),
    )


def _apply_system_attributes(form, db: Session, user) -> None:  # type: ignore[no-untyped-def]
    """Enregistre les options + étapes des champs natifs (client, emplacement…).

    Partagé par /products/system-attributes et par /products/classes : le bloc
    « Informations standard » de la page de perso est UN SEUL formulaire (champs
    natifs + champs perso globaux). Le marqueur ``save_system_fields`` indique que
    ce formulaire porte aussi les champs natifs. N'effectue PAS le commit (le cas
    d'usage appelant le porte).
    """
    options: dict[str, list[str]] = {}
    for key in AppSettingRepository.SYSTEM_ATTRIBUTE_KEYS:
        values = [str(value or "").strip() for value in form.getlist(f"system_option_{key}[]")]
        new_value = str(form.get(f"system_new_option_{key}", "")).strip()
        if new_value:
            values.append(new_value)
        options[key] = values
    stages = {
        key: str(form.get(f"system_field_stage_{key}", "")).strip()
        for key in AppSettingRepository.SYSTEM_ATTRIBUTE_KEYS
    }
    settings_repo = AppSettingRepository(db)
    settings_repo.set_product_system_field_options(options, user)
    settings_repo.set_product_system_field_stages(stages, user)
    ProductLogger(db).log(user, "*", "product_system_attributes_updated", None, options)


def enregistrer_classes_attributs(db: Session, form, user) -> int:  # type: ignore[no-untyped-def]
    """Enregistre les classes d'attributs (colonnes du tableau) + éventuellement les
    champs système du bloc unifié « Informations standard ». Retour : nb de modifications."""
    changed = _catalog(db).save_attribute_classes(form, user)
    # Le bloc « Informations standard » unifié poste aussi les champs natifs.
    if form.get("save_system_fields"):
        _apply_system_attributes(form, db, user)
    db.commit()
    return changed


def supprimer_classe_attribut(db: Session, form, user) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    """Supprime une classe d'attribut ; commit si supprimée, rollback sinon (utilisée)."""
    result = _catalog(db).delete_attribute_class(
        ProductCatalogService._to_int(form.get("field_id", "0")),
        user,
    )
    if result["deleted"]:
        db.commit()
    else:
        db.rollback()
    return result


def enregistrer_attributs_systeme(db: Session, form, user) -> None:  # type: ignore[no-untyped-def]
    """Enregistre uniquement les champs système « standard » (route dédiée), puis commit."""
    _apply_system_attributes(form, db, user)
    db.commit()
