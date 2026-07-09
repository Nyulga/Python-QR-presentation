"""Champs et payloads partages par les routes mobiles.

Couche presentation de l'API mobile. Le module centralise le parsing des listes
de numeros, les champs personnalises par sous-ensemble/reference et les regles
de remplissage logistique, sans definir de route HTTP.
"""

from __future__ import annotations

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.security import csrf_token, normalize_serial
from app.domain.repositories import (
    AppSettingRepository,
    ProductFieldRepository,
    ProductLogger,
    ProductRepository,
)


_LOGISTIQUE_SYSTEM_LABELS = frozenset({
    "serial", "numero", "numeroserie", "produit", "soussemble", "sousensemble",
    "ordrefabrication", "client", "statut", "emplacement", "fiche",
})


def _norm_label(value: str) -> str:
    return "".join(char for char in str(value or "").lower() if char.isalnum())


def _mobile_serials(values: object) -> list[str]:
    if isinstance(values, str):
        raw_values: list[object] = values.replace(";", ",").split(",")
    elif isinstance(values, list):
        raw_values = values
    else:
        raw_values = []
    serials = [normalize_serial(value) for value in raw_values]
    return list(dict.fromkeys(serial for serial in serials if serial))


def _custom_values_from_item(item: dict[str, object], fields: list[dict[str, object]]) -> dict[int, str]:
    payload = item.get("custom_fields")
    values: dict[int, str] = {}
    for field in fields:
        field_id = int(field["id"])
        value = ""
        if isinstance(payload, dict):
            value = str(payload.get(str(field_id), payload.get(field_id, ""))).strip()
        if not value:
            value = str(item.get(f"custom_field_{field_id}", "")).strip()
        values[field_id] = value
    return values


def _order_number_from_data(data: dict[str, object]) -> str:
    """Numero de commande logistique.

    `label` reste lu en compatibilite avec l'ancienne app mobile.
    """
    return str(data.get("order_number") or data.get("label") or "").strip()[:150]


def _logistique_system_fields(
    settings_repo: AppSettingRepository, client_names: list[str] | None = None
) -> list[dict[str, object]]:
    """Champs fixes a remplir dans l'etape logistique, comme sur l'interface web.

    Le champ « client » est un menu deroulant strict alimente par le registre
    Fiche Client (``client_names``) : l'APK propose ces choix a l'operateur.
    """
    options = settings_repo.product_system_field_options()
    stages = settings_repo.product_system_field_stages()
    labels = settings_repo.product_field_labels()
    fields: list[dict[str, object]] = []
    for key in AppSettingRepository.SYSTEM_ATTRIBUTE_KEYS:
        if key != "client" and stages.get(key) != "logistique":
            continue
        field_options = (
            list(client_names) if (key == "client" and client_names is not None) else options.get(key, [])
        )
        fields.append({"key": key, "label": labels.get(key, key), "options": field_options})
    return fields


def _logistique_displayed_custom_fields(db: Session) -> list[dict[str, object]]:
    """Champs personnalises logistique affiches : les doublons de champs fixes sont exclus."""
    return [
        field for field in ProductFieldRepository(db).active_fields("logistique")
        if _norm_label(str(field.get("label", ""))) not in _LOGISTIQUE_SYSTEM_LABELS
    ]


def _dict_payload(value: object) -> dict[object, object]:
    return value if isinstance(value, dict) else {}


def _field_payload_value(payload: dict[object, object], key: str | int) -> str:
    return str(payload.get(str(key), payload.get(key, "")) or "").strip()


def _mobile_items_by_serial(data: dict[str, object]) -> dict[str, dict[str, object]]:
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


def _mobile_system_value(
    data: dict[str, object],
    item: dict[str, object],
    key: str,
) -> str:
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
    """Valeurs personnalisees envoyees par le mobile, en conservant l'existant si absent."""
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
    du sous-ensemble du produit. Parité avec la fin de fabrication, qui collecte
    déjà ses spécifiques : sans cela, une valeur de champ spécifique logistique
    saisie (par lot homogène ou par produit) ne serait pas enregistrée à cette
    étape (le save n'itérait que les globaux), provoquant un blocage de la
    validation qui, elle, les exige déjà.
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
    user,
) -> None:
    """Applique les champs logistique recus avant validation expedition/bundle."""
    items_by_serial = _mobile_items_by_serial(data)
    system_fields = _logistique_system_fields(AppSettingRepository(db))
    custom_fields = _logistique_displayed_custom_fields(db)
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


def _missing_all_logistique_fields(
    db: Session,
    serials: list[str],
    products: ProductRepository,
) -> dict[str, list[str]]:
    """Champs logistique encore vides apres application : tous sont obligatoires."""
    settings_repo = AppSettingRepository(db)
    sys_fields = _logistique_system_fields(settings_repo)
    custom_fields = _logistique_displayed_custom_fields(db)
    field_repo = ProductFieldRepository(db)
    rows = {row["serial"]: row for row in products.active_by_serials(serials)}
    result: dict[str, list[str]] = {}
    for serial in serials:
        row = rows.get(serial, {})
        missing: list[str] = []
        for field in sys_fields:
            if not str(row.get(str(field["key"])) or "").strip():
                missing.append(str(field["label"]))
        existing: dict[int, str] | None = None
        if custom_fields and row.get("id"):
            existing = field_repo.values_for_product(int(row["id"]))
            for field in custom_fields:
                if not str(existing.get(int(field["id"])) or "").strip():
                    missing.append(str(field["label"]))
        # v2.19.0 : champs spécifiques (logistique) du sous-ensemble du produit,
        # saisis sur la fiche → obligatoires avant expédition/bundle.
        # v2.33.0 : deux niveaux → communs + propres à la référence du produit.
        sous_id = row.get("sous_ensemble_id")
        if sous_id and row.get("id"):
            if existing is None:
                existing = field_repo.values_for_product(int(row["id"]))
            ref_id = int(row.get("reference_id") or 0) or None
            for field in field_repo.active_specific_fields(
                int(sous_id), "logistique", reference_id=ref_id
            ):
                if not str(existing.get(int(field["id"])) or "").strip():
                    missing.append(str(field["label"]))
        if missing:
            result[serial] = missing
    return result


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
