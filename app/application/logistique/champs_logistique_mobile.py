"""Champs logistique (canal MOBILE) : application des valeurs saisies + validation.

Couche : application. Module métier : logistique (API mobile).
Équivalent mobile de ``champs_logistique.appliquer_et_valider_champs_logistique`` :
l'application mobile envoie des ``items`` JSON (valeurs par lot dans ``data`` +
valeurs par produit dans chaque ``item``) au lieu d'un formulaire web à clés plates.
Les définitions de champs (système/personnalisés) et la règle « tous les champs
affichés sont obligatoires » sont MUTUALISÉES avec le canal web (module
``champs_logistique``) : mêmes clés, mêmes libellés, même détection des manquants.

Ces helpers ont été extraits de la présentation
(``app/api/routes/mobile/payload_fields.py``) car ils écrivent en base et portent
un ``rollback`` (SKILL §10 : ni ORM métier ni décision transactionnelle en route).

Effets de bord : écritures BD (champs système/personnalisés, journal), ``flush`` ;
``rollback`` si un champ obligatoire manque. Le ``commit`` final appartient au cas
d'usage d'expédition appelant (``finaliser_bon_livraison``).
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.application.logistique.champs_logistique import (
    ValidationChamps,
    _missing_all_logistique_fields,
    logistique_displayed_custom_fields,
    logistique_system_fields,
)
from app.domain.models import User
from app.domain.repositories import (
    ProductFieldRepository,
    ProductLogger,
    ProductRepository,
)


def _dict_payload(value: object) -> dict[object, object]:
    return value if isinstance(value, dict) else {}


def _field_payload_value(payload: dict[object, object], key: str | int) -> str:
    return str(payload.get(str(key), payload.get(key, "")) or "").strip()


def _mobile_items_by_serial(data: dict[str, object]) -> dict[str, dict[str, object]]:
    """Indexe les ``items`` du corps mobile par numéro de série normalisé."""
    from app.core.security import normalize_serial

    items = data.get("items")
    if not isinstance(items, list):
        return {}
    result: dict[str, dict[str, object]] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        serial = normalize_serial(item.get("serial", ""))
        if serial:
            result[serial] = item
    return result


def _mobile_system_value(data: dict[str, object], item: dict[str, object], key: str) -> str:
    """Valeur d'un champ fixe mobile : valeur de lot prioritaire, puis valeur ligne."""
    batch_fields = _dict_payload(data.get("system_fields"))
    row_fields = _dict_payload(item.get("system_fields"))
    value = _field_payload_value(batch_fields, key) or _field_payload_value(row_fields, key)
    if not value and key == "client":
        value = str(data.get("client") or item.get("client") or "").strip()
    return value[:500]


def _mobile_custom_values(
    data: dict[str, object],
    item: dict[str, object],
    fields: list[dict[str, object]],
) -> dict[int, str]:
    """Valeurs personnalisées envoyées par le mobile, en conservant l'existant si absent."""
    batch_fields = _dict_payload(data.get("custom_fields"))
    row_fields = _dict_payload(item.get("custom_fields"))
    values: dict[int, str] = {}
    for field in fields:
        field_id = int(field["id"])
        value = (
            _field_payload_value(batch_fields, field_id)
            or _field_payload_value(row_fields, field_id)
            or str(data.get(f"custom_field_{field_id}", "") or "").strip()
            or str(item.get(f"custom_field_{field_id}", "") or "").strip()
        )
        if value:
            values[field_id] = value
    return values


def _logistique_custom_fields_for_product(
    field_repo: ProductFieldRepository,
    base_fields: list[dict[str, object]],
    product: dict[str, object],
) -> list[dict[str, object]]:
    """Champs custom logistique à enregistrer pour CE produit.

    Globaux affichés (``base_fields``) + champs **spécifiques** (étape logistique)
    du sous-ensemble + référence du produit. Parité avec la fin de fabrication :
    sans cela, une valeur de champ spécifique logistique saisie ne serait pas
    enregistrée à cette étape, provoquant un blocage de la validation qui les exige.
    """
    specific = field_repo.active_specific_fields(
        product.get("sous_ensemble_id"),
        "logistique",
        reference_id=int(product.get("reference_id") or 0) or None,
    )
    return list(base_fields) + specific


def _apply_mobile_logistique_fields(
    data: dict[str, object],
    serials: list[str],
    db: Session,
    products: ProductRepository,
    user,  # type: ignore[no-untyped-def]
) -> None:
    """Applique les champs logistique reçus (système + personnalisés) avant validation.

    Écrit les valeurs soumises sur chaque produit (sans committer). Les définitions
    de champs sont celles mutualisées du canal web (``logistique_system_fields`` /
    ``logistique_displayed_custom_fields``) : mêmes clés/libellés que le mobile
    d'origine — les options du menu « client » ne servent pas ici (lecture par clé).
    """
    items_by_serial = _mobile_items_by_serial(data)
    system_fields = logistique_system_fields(db)
    custom_fields = logistique_displayed_custom_fields(db)
    field_repo = ProductFieldRepository(db)
    logger = ProductLogger(db)
    rows_by_serial = {row["serial"]: row for row in products.active_by_serials(serials)}

    for serial in serials:
        item = items_by_serial.get(serial, {})
        for field in system_fields:
            key = str(field["key"])
            value = _mobile_system_value(data, item, key)
            if value:
                products.set_system_field(serial, key, value, user)

        product = rows_by_serial.get(serial)
        if not product:
            continue
        product_fields = _logistique_custom_fields_for_product(field_repo, custom_fields, product)
        values = _mobile_custom_values(data, item, product_fields)
        if not values:
            continue
        old, new, changed = field_repo.save_values(int(product["id"]), values, user)
        if changed:
            logger.log(user, serial, "custom_fields_updated", old, new)


def appliquer_et_valider_champs_logistique_mobile(
    db: Session, data: dict[str, object], user: User, serials: list[str]
) -> ValidationChamps:
    """Applique les champs logistique mobiles puis valide que TOUT est rempli.

    Tronc commun de l'expédition mobile. En cas de champ manquant, ANNULE la
    transaction (``rollback``) pour ne rien persister ; sinon laisse les écritures
    en attente — le cas d'usage d'expédition appelant portera le ``commit`` atomique.

    Retour : ``ValidationChamps`` (``ok`` ; sinon ``missing_labels`` triés +
    ``missing_serials`` dans l'ordre de traitement, pour le message de la route).
    Effets de bord : écritures BD (champs), ``flush`` ; ``rollback`` si champ manquant.
    """
    products = ProductRepository(db)
    _apply_mobile_logistique_fields(data, serials, db, products, user)
    db.flush()
    missing = _missing_all_logistique_fields(db, serials, products)
    if missing:
        db.rollback()
        labels = sorted({label for values in missing.values() for label in values})
        return ValidationChamps(ok=False, missing_labels=labels, missing_serials=list(missing.keys()))
    return ValidationChamps(ok=True)
