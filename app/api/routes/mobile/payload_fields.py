"""Helpers de présentation partagés par les routes mobiles.

Couche presentation de l'API mobile. Ne restent ici que des utilitaires SANS
écriture ni transaction : parsing des listes de numéros, numéro de commande,
réponse d'erreur HTTP-200 et exposition des champs spécifiques par produit. Toute
la logique d'application/validation des champs logistique (écritures + rollback) a
migré vers ``app/application/logistique/champs_logistique_mobile.py`` (SKILL §10).
"""

from __future__ import annotations

from fastapi import Request

from app.core.security import csrf_token, normalize_serial
from app.domain.repositories import ProductFieldRepository


def _mobile_serials(values: object) -> list[str]:
    if isinstance(values, str):
        raw_values: list[object] = values.replace(";", ",").split(",")
    elif isinstance(values, list):
        raw_values = values
    else:
        raw_values = []
    serials = [normalize_serial(value) for value in raw_values]
    return list(dict.fromkeys(serial for serial in serials if serial))


def _order_number_from_data(data: dict[str, object]) -> str:
    """Numero de commande logistique.

    `label` reste lu en compatibilite avec l'ancienne app mobile.
    """
    return str(data.get("order_number") or data.get("label") or "").strip()[:150]


def _mobile_logistique_error(request: Request, message: str) -> dict[str, object]:
    return {"status": "error", "message": message, "csrf_token": csrf_token(request)}


def _specific_fields_by_serial(
    fields: ProductFieldRepository,
    rows: list[dict[str, object]],
    stage: str,
) -> dict[str, list[dict[str, object]]]:
    """Champs perso SPÉCIFIQUES (étape ``stage``, actifs) du sous-ensemble, par
    numéro de série.

    Clé = serial → liste de champs au format ``_field_dict`` (``id``, ``label``,
    ``field_type`` "text"/"select", ``options`` liste…). Pour un lot **homogène**
    (même sous-ensemble), tous les serials pointent la MÊME liste → l'APK n'en
    montre qu'un seul jeu. Additif : l'ancienne APK ignore ces clés.
    """
    # Deux niveaux (v2.33.0) : communs du sous-ensemble + propres à la référence
    # du produit → cache par (sous-ensemble, référence).
    cache: dict[tuple[int, int], list[dict[str, object]]] = {}
    out: dict[str, list[dict[str, object]]] = {}
    for row in rows:
        cat = int(row.get("sous_ensemble_id") or 0)
        if not cat:
            continue
        ref = int(row.get("reference_id") or 0)
        key = (cat, ref)
        if key not in cache:
            cache[key] = fields.active_specific_fields(cat, stage, reference_id=ref or None)
        if cache[key]:
            out[str(row["serial"])] = cache[key]
    return out
