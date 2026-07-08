"""API JSON : dashboard et logistique mobile (bundles, expedition)."""

from __future__ import annotations


from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.auth import require_api_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import ApiError, csrf_token, normalize_serial, verify_api_csrf
from app.domain.constants import (
    FINISHED_MANUFACTURING_STATUS,
    MANUFACTURING_SHEET_STATUS,
    QUALITY_OK,
    SCAN_ROLES,
    STOCK_LOCATION,
)
from app.domain.repositories import (
    AppSettingRepository,
    BundleRepository,
    ClientRepository,
    CategoryRepository,
    DeliveryNoteRepository,
    ManufacturingSheetRepository,
    ProductFieldRepository,
    ProductLogger,
    ProductRepository,
    QualityControlRepository,
    ReferenceRepository,
    product_dict,
)

from app.api.routes.helpers import (
    mobile_base_payload,
    require_mobile_role,
    mobile_product_payload,
    request_data,
)
from app.domain.services.public_token import is_valid_public_token

router = APIRouter()
settings = get_settings()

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


def _logistique_context_payload(
    request: Request,
    user,
    db: Session,
    serials: list[str],
) -> dict[str, object]:
    products = ProductRepository(db)
    fields = ProductFieldRepository(db)
    rows = products.active_by_serials(serials) if serials else []
    values_by_product = fields.values_for_products([int(row["id"]) for row in rows])
    payload = mobile_base_payload(request, user, CategoryRepository(db))
    payload.update(
        {
            "products": rows,
            # Bundles expédiables (v2.53.0) : sélecteur du bon de livraison mobile.
            "stock_bundles": BundleRepository(db).stock_bundles(),
            "logistique_fields": _logistique_displayed_custom_fields(db),
            "logistique_system_fields": _logistique_system_fields(
                AppSettingRepository(db), ClientRepository(db).names()
            ),
            # LOT champs spécifiques par lot : expose aussi les spécifiques d'étape
            # logistique pour que l'APK les affiche (le save les enregistre déjà).
            "specific_logistique_fields_by_serial": _specific_fields_by_serial(
                fields, rows, "logistique"
            ),
            "custom_values": {
                row["serial"]: {
                    str(field_id): value
                    for field_id, value in values_by_product.get(int(row["id"]), {}).items()
                }
                for row in rows
            },
        }
    )
    return payload


def _manufacturing_payload(
    request: Request,
    user,
    db: Session,
    *,
    serials: list[str] | None = None,
    message: str = "",
    errors: list[str] | None = None,
) -> dict[str, object]:
    products = ProductRepository(db)
    fields = ProductFieldRepository(db)
    quality = QualityControlRepository(db)
    clean_serials = serials or []

    if clean_serials:
        rows = products.active_by_serials(clean_serials)
        quality_by_serial = quality.find_by_serials([row["serial"] for row in rows])
        pending_rows = [
            row for row in rows
            if (quality_by_serial.get(row["serial"]) or {}).get("resultat") == QUALITY_OK
            and row.get("statut") == MANUFACTURING_SHEET_STATUS
        ]
        ready_stock_rows = [
            row for row in rows
            if (quality_by_serial.get(row["serial"]) or {}).get("resultat") == QUALITY_OK
            and row.get("statut") == FINISHED_MANUFACTURING_STATUS
            and row.get("emplacement") != STOCK_LOCATION
        ]
    else:
        pending_rows = products.manufacturing_sheet_candidates_filtered(limit=80)
        ready_stock_rows = products.ready_for_stock_filtered(limit=80)

    all_rows = pending_rows + ready_stock_rows
    values_by_product = fields.values_for_products([int(row["id"]) for row in all_rows])
    values_by_serial = {
        row["serial"]: {
            str(field_id): value
            for field_id, value in values_by_product.get(int(row["id"]), {}).items()
        }
        for row in all_rows
    }

    # Champs perso SPECIFIQUES au sous-ensemble, par numero de serie (v2.23.4).
    # Additif : l'ancienne APK ignore ces cles ; la nouvelle (cf CANAL Codex) les
    # rend par produit. Les champs globaux restent dans production/logistique_fields.
    payload = mobile_base_payload(request, user, CategoryRepository(db))
    payload.update(
        {
            "message": message,
            "errors": errors or [],
            "pending_products": pending_rows,
            "ready_stock_products": ready_stock_rows,
            "production_fields": fields.active_fields("production"),
            "logistique_fields": fields.active_fields("logistique"),
            "specific_production_fields_by_serial": _specific_fields_by_serial(
                fields, pending_rows, "production"
            ),
            "specific_logistique_fields_by_serial": _specific_fields_by_serial(
                fields, ready_stock_rows, "logistique"
            ),
            "custom_values": values_by_serial,
            "finished_manufacturing_status": FINISHED_MANUFACTURING_STATUS,
            "stock_status": STOCK_LOCATION,
        }
    )
    return payload


@router.get("/mobile/dashboard", name="api_mobile_dashboard")
async def mobile_dashboard(request: Request, sn: str = "", db: Session = Depends(get_db)):
    user = require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    return mobile_product_payload(request, user, db, sn)


@router.get("/mobile/resolve-token", name="api_mobile_resolve_token")
async def mobile_resolve_token(request: Request, token: str = "", db: Session = Depends(get_db)):
    """Résout un jeton opaque de QR (LOT 4) → numéro de série, pour l'app mobile.

    L'ouvrier scanne une nouvelle étiquette ``/p/{token}`` : l'APK extrait le
    jeton et appelle cet endpoint AUTHENTIFIÉ pour retrouver le numéro de série,
    puis poursuit son flux habituel (fiche, contrôle, logistique). Les anciennes
    étiquettes ``?sn=`` restent lisibles directement côté APK (rétrocompatibilité,
    sans énumération possible car l'accès mobile est authentifié).

    Réponses : 400 jeton malformé, 404 jeton inconnu, sinon ``{serial, ...}``.
    """
    user = require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    clean = str(token or "").strip()
    if not is_valid_public_token(clean):
        raise ApiError(400, "Jeton invalide.")
    serial = ProductRepository(db).serial_for_public_token(clean)
    if not serial:
        raise ApiError(404, "Jeton inconnu.")
    payload = mobile_base_payload(request, user, CategoryRepository(db))
    payload.update({"serial": serial})
    return payload


@router.get("/mobile/manufacturing", name="api_mobile_manufacturing")
async def mobile_manufacturing(request: Request, sns: str = "", db: Session = Depends(get_db)):
    user = require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    return _manufacturing_payload(
        request,
        user,
        db,
        serials=_mobile_serials(sns),
    )


@router.post("/mobile/manufacturing/save", name="api_mobile_manufacturing_save")
async def mobile_manufacturing_save(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    items = data.get("items")
    if not isinstance(items, list):
        raise ApiError(400, "Liste de fiches fin fabrication manquante.")

    products = ProductRepository(db)
    fields = ProductFieldRepository(db)
    logger = ProductLogger(db)
    production_fields = fields.active_fields("production")
    saved = 0
    errors: list[str] = []
    serials: list[str] = []
    validated: list[tuple[str, str, str]] = []

    for item in items:
        if not isinstance(item, dict):
            continue
        serial = normalize_serial(item.get("serial", ""))
        if not serial:
            continue
        serials.append(serial)
        date_fab = str(item.get("date_fab") or "").strip()[:50]
        ordre_fabrication = str(item.get("ordre_fabrication") or "").strip()[:150]
        if not date_fab or not ordre_fabrication:
            errors.append(f"{serial} : date fabrication et ordre fabrication obligatoires.")
            continue

        old_product = products.find_active_by_serial(serial)
        if old_product is None:
            errors.append(f"{serial} : produit introuvable.")
            continue
        old_snapshot = product_dict(old_product)
        # v2.2.0 : meme blocage que la web app — un champ obligatoire (etape
        # "fin de fabrication") vide empeche la validation de la fiche.
        # v2.23.4 : on collecte AUSSI les champs spécifiques au sous-ensemble (en
        # plus des globaux) pour qu'ils soient enregistrés ET satisfassent le
        # blocage ci-dessous (sinon un champ spécifique obligatoire = deadlock).
        # v2.33.0 : deux niveaux → + champs propres à la référence du produit.
        product_production_fields = production_fields + fields.active_specific_fields(
            old_product.sous_ensemble_id, "production", reference_id=old_product.reference_id
        )
        custom_values = _custom_values_from_item(item, product_production_fields)
        # v2.19.0 : champs spécifiques (production) du sous-ensemble aussi exigés.
        missing = fields.missing_required_labels(
            "production",
            custom_values,
            fields.values_for_product(old_product.id),
            category_id=old_product.sous_ensemble_id,
            reference_id=old_product.reference_id,
        )
        if missing:
            errors.append(f"{serial} : champ(s) obligatoire(s) a remplir : {', '.join(missing)}.")
            continue
        changed = products.finalize_manufacturing_sheet(serial, date_fab, ordre_fabrication, user)
        if not changed:
            errors.append(f"{serial} : fiche refusee, controle qualite OK obligatoire.")
            continue

        db.flush()
        product = products.find_active_by_serial(serial)
        custom_old, custom_new, custom_changed = (
            fields.save_values(product.id, custom_values, user)
            if product and custom_values
            else ({}, {}, False)
        )
        logger.log(
            user,
            serial,
            "manufacturing_sheet_completed",
            old_snapshot,
            products.find_active_by_serial(serial),
        )
        if custom_changed:
            logger.log(user, serial, "custom_fields_updated", custom_old, custom_new)
        validated.append((serial, date_fab, ordre_fabrication))
        saved += 1

    # v2.6.0 : parite avec la web app — la validation cree aussi la fiche de fin
    # de fabrication persistee (snapshot du lot reellement valide).
    sheet_serial = ""
    if validated:
        enriched = {
            row["serial"]: row
            for row in products.active_by_serials([serial for serial, _, _ in validated])
        }
        # Réf + Désignation (colonnes obligatoires du PDF, parité web) : résolution
        # groupée code + désignation à partir du reference_id des lignes.
        ref_map = ReferenceRepository(db).codes_by_ids(
            [row.get("reference_id") for row in enriched.values()]
        )
        field_ids = [int(field["id"]) for field in production_fields]
        entries: list[dict] = []
        for serial, item_date_fab, item_ordre in validated:
            row = enriched.get(serial)
            if not row:
                continue
            final_values = fields.values_for_product(int(row["id"]))
            ref_info = ref_map.get(row.get("reference_id")) or {}
            entries.append(
                {
                    "serial": serial,
                    "product_family": row.get("product_family") or "",
                    "sous_ensemble": row.get("produit") or "",
                    "reference_code": ref_info.get("code", ""),
                    "reference_designation": ref_info.get("designation", ""),
                    "date_fab": item_date_fab,
                    "ordre_fabrication": item_ordre,
                    "values": {str(fid): str(final_values.get(fid, "") or "") for fid in field_ids},
                }
            )
        if entries:
            sheet = ManufacturingSheetRepository(db).create_from_entries(
                fields=production_fields, entries=entries, user=user
            )
            if sheet is not None:
                sheet_serial = sheet.serial
                logger.log(
                    user, sheet_serial, "manufacturing_sheet_created", None, {"count": len(entries)}
                )

    db.commit()
    message = f"{saved} fiche(s) fin de fabrication validee(s)."
    if sheet_serial:
        message += f" Fiche {sheet_serial} creee."
    return _manufacturing_payload(
        request,
        user,
        db,
        serials=list(dict.fromkeys(serials)),
        message=message,
        errors=errors,
    )


@router.post("/mobile/manufacturing/stock", name="api_mobile_manufacturing_stock")
async def mobile_manufacturing_stock(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    items = data.get("items")
    if not isinstance(items, list):
        raise ApiError(400, "Liste de produits a mettre en stock manquante.")

    products = ProductRepository(db)
    fields = ProductFieldRepository(db)
    logger = ProductLogger(db)
    logistique_fields = fields.active_fields("logistique")
    serials: list[str] = []
    accepted: list[str] = []
    errors: list[str] = []

    for item in items:
        if not isinstance(item, dict):
            continue
        serial = normalize_serial(item.get("serial", ""))
        if not serial:
            continue
        serials.append(serial)
        product = products.find_active_by_serial(serial)
        row = product_dict(product) if product else None
        if product is None or row is None:
            errors.append(f"{serial} : produit introuvable.")
            continue
        if row.get("statut") != FINISHED_MANUFACTURING_STATUS:
            errors.append(f"{serial} : statut fin de fabrication requis.")
            continue
        if not row.get("date_fab") or not row.get("ordre_fabrication"):
            errors.append(f"{serial} : fiche fin fabrication incomplete.")
            continue

        custom_values = _custom_values_from_item(item, logistique_fields)
        # NB v2.2.0 : voir web manufacturing_stock_save — les champs obligatoires
        # "logistique" sont exiges a l'expedition/au bundle, pas a l'entree en stock.
        custom_old, custom_new, custom_changed = (
            fields.save_values(product.id, custom_values, user) if custom_values else ({}, {}, False)
        )
        if custom_changed:
            logger.log(user, serial, "custom_fields_updated", custom_old, custom_new)
        accepted.append(serial)

    count = products.set_emplacement(accepted, STOCK_LOCATION, user) if accepted else 0
    if count:
        logger.log(user, "*", "stock_entry", None, {"serials": accepted, "count": count})
    db.commit()
    message = f"{count} produit(s) mis en stock."
    return _manufacturing_payload(
        request,
        user,
        db,
        serials=list(dict.fromkeys(serials)),
        message=message,
        errors=errors,
    )


@router.post("/mobile/manufacturing/bundle", name="api_mobile_manufacturing_bundle")
async def mobile_manufacturing_bundle(request: Request, db: Session = Depends(get_db)):
    """Regroupe des produits validés en bundle **et** les met en stock (v2.53.0).

    Parité mobile de la Fin de fabrication web (``/fin-fabrication/bundle``) :
    mêmes pré-requis que l'entrée en stock (statut « Produit fabriqué » + date/ordre
    fab), plus un ``label`` libre. **N'expédie pas** : les produits partent en stock,
    groupés. L'expédition se fait ensuite via un bon de livraison (``/mobile/ship``).
    """
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    items = data.get("items")
    if not isinstance(items, list):
        raise ApiError(400, "Liste de produits a regrouper manquante.")
    label = str(data.get("label") or "").strip()[:150]

    products = ProductRepository(db)
    fields = ProductFieldRepository(db)
    logger = ProductLogger(db)
    logistique_fields = fields.active_fields("logistique")
    serials: list[str] = []
    accepted: list[str] = []
    errors: list[str] = []

    for item in items:
        if not isinstance(item, dict):
            continue
        serial = normalize_serial(item.get("serial", ""))
        if not serial:
            continue
        serials.append(serial)
        product = products.find_active_by_serial(serial)
        row = product_dict(product) if product else None
        if product is None or row is None:
            errors.append(f"{serial} : produit introuvable.")
            continue
        if row.get("statut") != FINISHED_MANUFACTURING_STATUS:
            errors.append(f"{serial} : statut fin de fabrication requis.")
            continue
        if not row.get("date_fab") or not row.get("ordre_fabrication"):
            errors.append(f"{serial} : fiche fin fabrication incomplete.")
            continue
        custom_values = _custom_values_from_item(item, logistique_fields)
        custom_old, custom_new, custom_changed = (
            fields.save_values(product.id, custom_values, user) if custom_values else ({}, {}, False)
        )
        if custom_changed:
            logger.log(user, serial, "custom_fields_updated", custom_old, custom_new)
        accepted.append(serial)

    if not accepted:
        return _manufacturing_payload(
            request, user, db,
            serials=list(dict.fromkeys(serials)),
            message="Aucun produit valide pour le bundle.",
            errors=errors,
        )

    bundle = BundleRepository(db).create_bundle(accepted, label, user)
    if bundle is None:
        db.rollback()
        raise ApiError(400, "Creation du bundle impossible.")
    # Bundle en fin de fab : GROUPE + met en STOCK, sans expédier.
    count = products.set_emplacement(accepted, STOCK_LOCATION, user)
    logger.log(
        user, bundle.serial, "bundle_created", None,
        {"products": accepted, "count": len(accepted), "label": label, "stocked": count},
    )
    db.commit()
    payload = _manufacturing_payload(
        request, user, db,
        serials=list(dict.fromkeys(serials)),
        message=f"Bundle {bundle.serial} cree — {count} produit(s) en stock.",
        errors=errors,
    )
    payload["bundle_serial"] = bundle.serial
    return payload


@router.get("/mobile/logistique/context", name="api_mobile_logistique_context")
async def mobile_logistique_context(request: Request, sns: str = "", db: Session = Depends(get_db)):
    user = require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    return _logistique_context_payload(request, user, db, _mobile_serials(sns))


@router.post("/mobile/ship", name="api_mobile_ship")
async def mobile_ship(request: Request, db: Session = Depends(get_db)):
    """Expédie des produits et/ou des bundles via un **bon de livraison** (v2.53.0).

    Parité mobile de ``/logistique/delivery-note/create``. Corps JSON :
    ``serials`` (produits libres), ``bundle_serials`` (bundles entiers → dépliés
    en leurs produits expédiables), ``order_number`` (obligatoire) + champs
    logistique (``system_fields`` / ``custom_fields`` par lot ou ``items``).
    Tous les produits sont expédiés et un bon de livraison (BL…) est créé.
    """
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_mobile_role(require_api_user(request, db), SCAN_ROLES)

    products = ProductRepository(db)
    bundle_repo = BundleRepository(db)
    loose = _mobile_serials(data.get("serials"))
    selected_bundles = _mobile_serials(data.get("bundle_serials"))
    serial_bundle: dict[str, str] = {}
    for bundle_serial in selected_bundles:
        for serial in bundle_repo.product_serials(bundle_serial):
            serial_bundle.setdefault(serial, bundle_serial)
    all_serials = list(dict.fromkeys(loose + list(serial_bundle.keys())))
    if not all_serials:
        return _mobile_logistique_error(request, "Aucun produit ou bundle selectionne.")
    order_number = _order_number_from_data(data)
    if not order_number:
        return _mobile_logistique_error(request, "Numero de commande obligatoire.")

    _apply_mobile_logistique_fields(data, all_serials, db, products, user)
    db.flush()
    missing = _missing_all_logistique_fields(db, all_serials, products)
    if missing:
        db.rollback()
        labels = sorted({label for values in missing.values() for label in values})
        return _mobile_logistique_error(
            request,
            (
                "Tous les champs logistique sont obligatoires avant d'expedier. "
                f"Champ(s) manquant(s) : {', '.join(labels[:6])} "
                f"pour {', '.join(list(missing.keys())[:10])}."
            ),
        )

    # Instantané des lignes AVANT expédition (réf + désignation + bundle d'origine).
    field_repo = ProductFieldRepository(db)
    note_fields = _logistique_displayed_custom_fields(db)
    field_ids = [int(f["id"]) for f in note_fields]
    rows_by_serial = {row["serial"]: row for row in products.active_by_serials(all_serials)}
    ref_map = ReferenceRepository(db).codes_by_ids(
        [row.get("reference_id") for row in rows_by_serial.values()]
    )
    entries: list[dict[str, object]] = []
    for serial in all_serials:
        row = rows_by_serial.get(serial)
        if not row:
            continue
        ref_info = ref_map.get(row.get("reference_id")) or {}
        values = field_repo.values_for_product(int(row["id"])) if row.get("id") else {}
        entries.append(
            {
                "serial": serial,
                "product_family": row.get("product_family") or "",
                "sous_ensemble": row.get("produit") or "",
                "reference_code": ref_info.get("code", ""),
                "reference_designation": ref_info.get("designation", ""),
                "bundle_serial": serial_bundle.get(serial, ""),
                "values": {str(fid): str(values.get(fid, "") or "") for fid in field_ids},
            }
        )

    count = products.ship(all_serials, user)

    shipped_bundles = [b for b in selected_bundles if b in set(serial_bundle.values())]
    bundle_counts: dict[str, int] = {}
    for bundle_serial in serial_bundle.values():
        bundle_counts[bundle_serial] = bundle_counts.get(bundle_serial, 0) + 1
    labels_by_bundle = {b["serial"]: b["label"] for b in bundle_repo.stock_bundles(500)}
    bundles_meta = [
        {"serial": b, "label": labels_by_bundle.get(b, ""), "count": bundle_counts.get(b, 0)}
        for b in shipped_bundles
    ]

    note = DeliveryNoteRepository(db).create_from_entries(
        fields=[{"id": int(f["id"]), "label": str(f.get("label") or "")} for f in note_fields],
        entries=entries,
        bundles=bundles_meta,
        user=user,
        order_number=order_number,
    )
    if note is None:
        db.rollback()
        return _mobile_logistique_error(request, "Aucun produit expedie : bon de livraison non cree.")
    ProductLogger(db).log(
        user,
        note.serial,
        "delivery_note_created",
        None,
        {
            "products": all_serials,
            "count": count,
            "bundles": shipped_bundles,
            "order_number": order_number,
        },
    )
    db.commit()
    return {
        "status": "ok",
        "shipped": count,
        "delivery_note_serial": note.serial,
        "bundles": shipped_bundles,
        "order_number": order_number,
        "csrf_token": csrf_token(request),
    }


@router.get("/mobile/bundle/list", name="api_mobile_bundle_list")
async def mobile_bundle_list(request: Request, db: Session = Depends(get_db)):
    require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    bundles = BundleRepository(db).list_bundles(50)
    return {
        "bundles": [
            {"serial": b["serial"], "label": b["label"], "count": b["item_count"]}
            for b in bundles
        ]
    }
