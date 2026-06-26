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
    QUALITY_OK,
    SCAN_ROLES,
    STOCK_STATUS,
)
from app.domain.repositories import (
    AppSettingRepository,
    BundleRepository,
    CategoryRepository,
    ManufacturingSheetRepository,
    ProductFieldRepository,
    ProductLogger,
    ProductRepository,
    QualityControlRepository,
    product_dict,
)

from app.api.routes.helpers import (
    mobile_base_payload,
    require_mobile_role,
    mobile_product_payload,
    request_data,
)

router = APIRouter()
settings = get_settings()


def _bundle_public_url(db: Session, bundle_serial: str) -> str:
    base = AppSettingRepository(db).public_base_url(settings.mirror_base_url) or settings.base_url
    return f"{str(base or '').rstrip('/')}/bundle?sn={bundle_serial}"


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


def _serials_without_client(serials: list[str], products: ProductRepository) -> list[str]:
    rows = {row["serial"]: row for row in products.active_by_serials(serials)}
    return [serial for serial in serials if not str(rows.get(serial, {}).get("client") or "").strip()]


def _serials_missing_logistique_fields(
    serials: list[str], products: ProductRepository, db: Session
) -> list[str]:
    """Numeros dont un champ obligatoire de l'etape "logistique" est vide (v2.2.0).

    Meme blocage que la web app (expedition / bundle) : on s'appuie sur la valeur
    deja enregistree pour le produit.
    """
    field_repo = ProductFieldRepository(db)
    rows = {row["serial"]: row for row in products.active_by_serials(serials)}
    missing: list[str] = []
    for serial in serials:
        product_id = rows.get(serial, {}).get("id")
        existing = field_repo.values_for_product(int(product_id)) if product_id else {}
        if field_repo.missing_required_labels("logistique", {}, existing):
            missing.append(serial)
    return missing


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
            and row.get("statut") not in {FINISHED_MANUFACTURING_STATUS, STOCK_STATUS}
        ]
        ready_stock_rows = [
            row for row in rows
            if (quality_by_serial.get(row["serial"]) or {}).get("resultat") == QUALITY_OK
            and row.get("statut") == FINISHED_MANUFACTURING_STATUS
            and row.get("emplacement") != STOCK_STATUS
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

    payload = mobile_base_payload(request, user, CategoryRepository(db))
    payload.update(
        {
            "message": message,
            "errors": errors or [],
            "pending_products": pending_rows,
            "ready_stock_products": ready_stock_rows,
            "production_fields": fields.active_fields("production"),
            "logistique_fields": fields.active_fields("logistique"),
            "custom_values": values_by_serial,
            "finished_manufacturing_status": FINISHED_MANUFACTURING_STATUS,
            "stock_status": STOCK_STATUS,
        }
    )
    return payload


@router.get("/mobile/dashboard", name="api_mobile_dashboard")
async def mobile_dashboard(request: Request, sn: str = "", db: Session = Depends(get_db)):
    user = require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    return mobile_product_payload(request, user, db, sn)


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
        custom_values = _custom_values_from_item(item, production_fields)
        missing = fields.missing_required_labels(
            "production", custom_values, fields.values_for_product(old_product.id)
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
        field_ids = [int(field["id"]) for field in production_fields]
        entries: list[dict] = []
        for serial, item_date_fab, item_ordre in validated:
            row = enriched.get(serial)
            if not row:
                continue
            final_values = fields.values_for_product(int(row["id"]))
            entries.append(
                {
                    "serial": serial,
                    "product_family": row.get("product_family") or "",
                    "sous_ensemble": row.get("produit") or "",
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

    count = products.set_emplacement(accepted, STOCK_STATUS, user) if accepted else 0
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


@router.post("/mobile/bundle/create", name="api_mobile_bundle_create")
async def mobile_bundle_create(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    serials = [normalize_serial(value) for value in (data.get("serials") or [])]
    serials = list(dict.fromkeys(s for s in serials if s))
    if not serials:
        return {
            "status": "error",
            "message": "Aucun produit selectionne.",
            "csrf_token": csrf_token(request),
        }
    order_number = _order_number_from_data(data)
    if not order_number:
        return {
            "status": "error",
            "message": "Numero de commande obligatoire.",
            "csrf_token": csrf_token(request),
        }
    products = ProductRepository(db)
    missing = _serials_without_client(serials, products)
    if missing:
        return {
            "status": "error",
            "message": f"Client obligatoire pour : {', '.join(missing[:10])}.",
            "csrf_token": csrf_token(request),
        }
    missing_fields = _serials_missing_logistique_fields(serials, products, db)
    if missing_fields:
        return {
            "status": "error",
            "message": f"Champ(s) logistique obligatoire(s) non rempli(s) pour : {', '.join(missing_fields[:10])}.",
            "csrf_token": csrf_token(request),
        }
    bundle = BundleRepository(db).create_bundle(serials, order_number, user)
    if bundle is None:
        return {
            "status": "error",
            "message": "Creation du bundle impossible.",
            "csrf_token": csrf_token(request),
        }
    ProductLogger(db).log(
        user,
        bundle.serial,
        "bundle_created",
        None,
        {"products": serials, "count": len(serials), "order_number": order_number},
    )
    db.commit()
    return {
        "status": "ok",
        "serial": bundle.serial,
        "count": len(serials),
        "public_url": _bundle_public_url(db, bundle.serial),
        "csrf_token": csrf_token(request),
    }


@router.post("/mobile/ship", name="api_mobile_ship")
async def mobile_ship(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    serials = [normalize_serial(value) for value in (data.get("serials") or [])]
    serials = list(dict.fromkeys(s for s in serials if s))
    if not serials:
        return {"status": "error", "message": "Aucun produit selectionne.", "csrf_token": csrf_token(request)}
    order_number = _order_number_from_data(data)
    if not order_number:
        return {"status": "error", "message": "Numero de commande obligatoire.", "csrf_token": csrf_token(request)}
    products = ProductRepository(db)
    missing = _serials_without_client(serials, products)
    if missing:
        return {
            "status": "error",
            "message": f"Client obligatoire pour : {', '.join(missing[:10])}.",
            "csrf_token": csrf_token(request),
        }
    missing_fields = _serials_missing_logistique_fields(serials, products, db)
    if missing_fields:
        return {
            "status": "error",
            "message": f"Champ(s) logistique obligatoire(s) non rempli(s) pour : {', '.join(missing_fields[:10])}.",
            "csrf_token": csrf_token(request),
        }
    count = products.set_emplacement(serials, "Expedie", user)
    if count:
        ProductLogger(db).log(
            user,
            "*",
            "products_shipped",
            None,
            {"serials": serials, "count": count, "order_number": order_number},
        )
    db.commit()
    return {"status": "ok", "shipped": count, "order_number": order_number, "csrf_token": csrf_token(request)}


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
