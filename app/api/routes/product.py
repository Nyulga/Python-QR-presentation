"""API JSON : produits, scan QR et import CSV."""

from __future__ import annotations


from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.auth import current_user, require_api_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import RateLimiter
from app.core.security import (
    ApiError,
    csrf_token,
    is_valid_serial,
    normalize_serial,
    verify_api_csrf,
)
from app.domain.constants import (
    ADMIN_ROLES,
    FINISHED_MANUFACTURING_STATUS,
    MANUFACTURING_SHEET_STATUS,
    MISSING_ARTICLE_CHOICE,
    NON_CONFORMING_STATUS,
    QUALITY_IN_PROGRESS_STATUS,
    QUALITY_RESULT_LABELS,
    SCAN_ROLES,
    STOCK_STATUS,
    UNASSIGNED_PRODUCT,
    UNASSIGNED_STATUS,
    is_missing_article_choice,
)
from app.domain.repositories import (
    CategoryRepository,
    ProductAlertRepository,
    ProductFieldRepository,
    ProductLogger,
    ProductRepository,
    QualityControlRepository,
    QualityControlRuleRepository,
    product_dict,
)
from app.domain.services import ProductImportService, RolePolicy, scan_status_payload

from app.api.routes.helpers import (
    request_data,
    require_mobile_role,
    mobile_base_payload,
    mobile_product_payload,
    _selected_category,
)

router = APIRouter()
settings = get_settings()

product_limiter = RateLimiter(
    settings.public_api_attempts_per_window,
    settings.public_api_window_seconds,
)


@router.get("/product", name="api_product")
async def api_product(request: Request, sn: str = "", db: Session = Depends(get_db)):
    # Auth (audit A10) : l'acces anonyme n'est possible QUE si le login est desactive
    # (require_authentication=false) ET le QR public active (public_qr_enabled=true).
    # Dans ce mode vitrine, la reponse n'expose que serial/produit/statut/date_fab,
    # derriere le rate limit + la liste blanche reseau. Defaut sur : login requis.
    if (settings.require_authentication or not settings.public_qr_enabled) and not current_user(request, db):
        raise ApiError(401, "Connexion requise.")

    client_ip = request.client.host if request.client else "unknown"
    if not product_limiter.allow(f"api-product:{client_ip}"):
        raise ApiError(429, "Trop de requetes.")

    serial = normalize_serial(sn)
    if not serial or not is_valid_serial(serial):
        raise ApiError(400, "Aucun numero de serie fourni.")

    product = ProductRepository(db).find_active_by_serial(serial)
    if not product:
        return {"not_found": True, "serial": serial}

    payload = product_dict(product) or {}
    return {
        "serial": payload["serial"],
        "produit": payload["produit"],
        "statut": payload["statut"],
        "date_fab": payload["date_fab"],
    }


@router.get("/admin-scan", name="api_admin_scan")
async def api_admin_scan(request: Request, sn: str = "", db: Session = Depends(get_db)):
    user = require_api_user(request, db)
    serial = normalize_serial(sn)
    if not serial:
        raise ApiError(400, "Aucun numero.")
    product = ProductRepository(db).find_any_by_serial(serial)
    return scan_status_payload(product, serial, user)


@router.get("/mobile/scan/check", name="api_mobile_scan_check")
async def mobile_scan_check(request: Request, sn: str = "", db: Session = Depends(get_db)):
    user = require_api_user(request, db)
    serial = normalize_serial(sn)
    if not serial:
        raise ApiError(400, "Aucun numero.")
    product = ProductRepository(db).find_any_by_serial(serial)
    payload = scan_status_payload(product, serial, user)
    quality = QualityControlRepository(db).find_by_serial(serial)
    payload["quality_control"] = quality
    payload["quality_labels"] = QUALITY_RESULT_LABELS
    payload["needs_product_type"] = bool(
        product and product.deleted_at is None and product.produit == UNASSIGNED_PRODUCT
    )
    if product and product.deleted_at is None and product.produit != UNASSIGNED_PRODUCT:
        rules = QualityControlRuleRepository(db).active_for_product_ids(
            product.sous_ensemble_id,
            product.product_family_id,
            product.produit,
        )
        plan = QualityControlRuleRepository.quality_plan(rules, quality)
        payload["quality_rules"] = plan["current_rules"]
        payload["quality_steps"] = plan["steps"]
        payload["manufacturing_sheet_status"] = MANUFACTURING_SHEET_STATUS
        payload["quality_step"] = {
            "current": plan["current_step"],
            "name": plan["current_step_name"],
            "completed": plan["completed_steps"],
            "total": plan["total_steps"],
        }
        payload["needs_quality_control"] = bool(not plan["all_ok"] and not plan["has_failed"])
        needs_stock_location = product.emplacement != STOCK_STATUS
        payload["needs_manufacturing_sheet"] = bool(
            plan["all_ok"]
            and product.statut not in {FINISHED_MANUFACTURING_STATUS, STOCK_STATUS}
        )
        payload["ready_for_stock"] = bool(
            plan["all_ok"]
            and product.statut in {FINISHED_MANUFACTURING_STATUS, STOCK_STATUS}
            and needs_stock_location
        )
        payload["non_conforming"] = bool(plan["has_failed"] or product.statut == NON_CONFORMING_STATUS)
        if payload["non_conforming"]:
            payload["next_action"] = "non_conforming"
        elif payload["needs_manufacturing_sheet"]:
            payload["next_action"] = "manufacturing_sheet"
        elif payload["ready_for_stock"]:
            payload["next_action"] = "move_to_stock"
        elif payload["needs_quality_control"]:
            payload["next_action"] = "quality_control"
        else:
            payload["next_action"] = "view_product"
    return payload


@router.post("/mobile/scan/save", name="api_mobile_scan_save")
async def mobile_scan_save(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_api_user(request, db)
    items = data.get("items")
    if not isinstance(items, list):
        items = [data]

    service = ProductImportService(
        ProductRepository(db),
        CategoryRepository(db),
        ProductLogger(db),
        ProductAlertRepository(db),
    )
    results = []
    saved = 0
    for item in items:
        if not isinstance(item, dict):
            continue
        result = service.save_scan_item(
            item,
            user,
            "created",
            "assigned",
        )
        results.append(result)
        if result.get("status") == "saved":
            saved += 1
    db.commit()
    return {"saved": saved, "results": results, "csrf_token": csrf_token(request)}


@router.post("/mobile/csv/import", name="api_mobile_csv_import")
async def mobile_csv_import(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_api_user(request, db)
    csv_text = str(data.get("csv", ""))
    if not csv_text.strip():
        raise ApiError(400, "CSV vide.")

    service = ProductImportService(
        ProductRepository(db),
        CategoryRepository(db),
        ProductLogger(db),
        ProductAlertRepository(db),
    )
    items = service.parse_csv(csv_text)
    if not items:
        raise ApiError(400, "Aucune ligne CSV exploitable.")

    summary = service.import_items(
        items,
        user,
        "created",
        "assigned",
    )
    db.commit()
    summary["csrf_token"] = csrf_token(request)
    return summary


@router.post("/mobile/product/save", name="api_mobile_product_save")
async def mobile_product_save(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_mobile_role(require_api_user(request, db), SCAN_ROLES)

    products = ProductRepository(db)
    categories = CategoryRepository(db)
    quality_controls = QualityControlRepository(db)
    logger = ProductLogger(db)
    serial = normalize_serial(data.get("serial", ""))
    if not serial or not is_valid_serial(serial):
        raise ApiError(400, "Numero de serie obligatoire.")
    if products.is_trashed(serial):
        raise ApiError(409, "Ce numero est dans la corbeille. Restaure-le avant modification.")

    old = products.find_active_by_serial(serial)
    old_snapshot = product_dict(old) if old else None
    policy = RolePolicy(user.role)
    if not old and not policy.is_admin:
        raise ApiError(403, "Numero inconnu. Un administrateur doit d'abord generer ou creer ce numero.")

    product_select = str(
        data.get("sous_ensemble_id")
        or data.get("product_category_id")
        or data.get("category_id")
        or data.get("produit_select")
        or data.get("produit")
        or ""
    ).strip()
    product_new = str(data.get("produit_new") or "").strip()
    try:
        requested_family_id = int(str(data.get("product_family_id") or "0") or "0")
    except ValueError:
        requested_family_id = 0
    product_name, product_category_id = _selected_category(
        categories,
        product_select,
        product_new if policy.is_admin else "",
        requested_family_id,
    )
    selected_category = categories.category_by_id(product_category_id)
    if selected_category:
        requested_family_id = requested_family_id or int(selected_category.get("family_id") or 0)
    if not product_name:
        raise ApiError(400, "Sous-ensemble obligatoire.")
    if is_missing_article_choice(product_name):
        ProductAlertRepository(db).create_missing_article(
            serial,
            user,
            MISSING_ARTICLE_CHOICE,
            str(data.get("commentaire") or "").strip(),
        )
        logger.log(
            user,
            serial,
            "missing_article_alert",
            old_snapshot,
            {"requested": MISSING_ARTICLE_CHOICE},
        )
        db.commit()
        return mobile_product_payload(
            request,
            user,
            db,
            serial,
            "Alerte envoyee aux administrateurs. Aucun controle qualite demande.",
        )
    if product_name == UNASSIGNED_PRODUCT:
        raise ApiError(403, "Action refusee pour ce role.")

    status_value = str(data.get("statut") or "").strip() or (old.statut if old else UNASSIGNED_STATUS)
    if (old and old.produit == UNASSIGNED_PRODUCT) or not old:
        status_value = QUALITY_IN_PROGRESS_STATUS
    # Emplacement automatise : on distingue la saisie brute (emplacement_input)
    # de la valeur persistee (emplacement_value). Quand le client mobile ne poste
    # pas l'emplacement, on conserve la valeur existante sans jamais l'ecraser ;
    # mais le portail de mise en stock ne se declenche que sur une intention
    # explicite (statut Stock, ou emplacement Stock reellement envoye), pas sur la
    # valeur conservee — sinon toute re-ecriture d'un produit deja en stock
    # relancerait a tort la validation stock. Aligne sur la fiche web (/admin/save).
    emplacement_input = str(data.get("emplacement") or "").strip()
    emplacement_value = emplacement_input
    if status_value == STOCK_STATUS and not emplacement_value:
        emplacement_value = STOCK_STATUS
    elif not emplacement_value and old:
        emplacement_value = old.emplacement or ""
    client_value = str(data.get("client") or "").strip()
    date_fab_value = str(data.get("date_fab") or "").strip()
    ordre_fabrication_value = str(data.get("ordre_fabrication") or "").strip()

    wants_stock = status_value == STOCK_STATUS or emplacement_input == STOCK_STATUS
    if wants_stock:
        quality = quality_controls.find_by_serial(serial)
        if not QualityControlRuleRepository(db).product_ready_for_stock_ids(
            product_category_id or (old.sous_ensemble_id if old else None),
            requested_family_id or (old.product_family_id if old else None),
            quality,
            product_name,
        ):
            raise ApiError(
                409,
                "Stock refuse : tous les controles qualite doivent etre termines et OK.",
            )
        current_status = old.statut if old else ""
        if current_status not in {FINISHED_MANUFACTURING_STATUS, STOCK_STATUS}:
            raise ApiError(
                409,
                "Stock refuse : la fiche fin de fabrication doit d'abord etre remplie.",
            )
        effective_date_fab = date_fab_value or (old.date_fab if old else "")
        effective_order = ordre_fabrication_value or (old.ordre_fabrication if old else "")
        if not effective_date_fab or not effective_order:
            raise ApiError(
                409,
                "Stock refuse : date de fabrication et ordre de fabrication sont obligatoires.",
            )
        if status_value == STOCK_STATUS:
            status_value = FINISHED_MANUFACTURING_STATUS

    if policy.is_admin:
        products.upsert_admin(
            {
                "serial": serial,
                "produit": product_name,
                "sous_ensemble_id": product_category_id,
                "product_family_id": requested_family_id or None,
                "statut": status_value,
                "emplacement": emplacement_value,
                "client": client_value,
                "date_fab": date_fab_value,
                "ordre_fabrication": ordre_fabrication_value,
                "commentaire": str(data.get("commentaire") or "").strip(),
                "updated_by": user.username,
                "user_id": user.id,
            }
        )
        message = "Produit enregistre."
    else:
        if product_name == UNASSIGNED_PRODUCT:
            raise ApiError(403, "Action refusee pour ce role.")
        products.upsert_operator(
            {
                "serial": serial,
                "produit": product_name,
                "sous_ensemble_id": product_category_id,
                "product_family_id": requested_family_id or None,
                "statut": status_value,
                "emplacement": emplacement_value,
                "client": client_value,
                "date_fab": date_fab_value,
                "ordre_fabrication": ordre_fabrication_value,
                "commentaire": str(data.get("commentaire") or "").strip(),
                "updated_by": user.username,
                "user_id": user.id,
            }
        )
        message = "Produit cree / mis a jour par operateur."

    db.flush()
    db.expire_all()
    new = products.find_active_by_serial(serial)
    product_was_reassigned = bool(old_snapshot and old_snapshot.get("produit") != product_name)
    if old and old_snapshot and old_snapshot.get("produit") == UNASSIGNED_PRODUCT:
        action = "assigned"
    else:
        action = "updated" if old else "created"
    if product_was_reassigned:
        quality_controls.reset_for_serial(serial, user)
    logger.log(user, serial, action, old_snapshot, new)
    field_repo = ProductFieldRepository(db)
    custom_payload = data.get("custom_fields")
    custom_form_values: dict[int, str] = {}
    for field in field_repo.active_fields("general"):
        field_id = int(field["id"])
        value = ""
        if isinstance(custom_payload, dict):
            value = str(custom_payload.get(str(field_id), custom_payload.get(field_id, ""))).strip()
        if not value:
            value = str(data.get(f"custom_field_{field_id}", "")).strip()
        custom_form_values[field_id] = value
    custom_old, custom_new, custom_changed = (
        field_repo.save_values(new.id, custom_form_values, user) if new else ({}, {}, False)
    )
    if custom_changed:
        logger.log(user, serial, "custom_fields_updated", custom_old, custom_new)
    db.commit()
    return mobile_product_payload(request, user, db, serial, message)


@router.get("/mobile/products", name="api_mobile_products")
async def mobile_products(request: Request, db: Session = Depends(get_db)):
    user = require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    products = ProductRepository(db)
    payload = mobile_base_payload(request, user, CategoryRepository(db))
    payload.update({"products": products.active_list(), "stats": products.stats()})
    return payload


@router.post("/mobile/product/trash", name="api_mobile_product_trash")
async def mobile_product_trash(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_mobile_role(require_api_user(request, db), ADMIN_ROLES)
    products = ProductRepository(db)
    logger = ProductLogger(db)
    serial = normalize_serial(data.get("serial", ""))
    if not serial:
        raise ApiError(400, "Numero de serie manquant.")
    old = products.find_active_by_serial(serial)
    old_snapshot = product_dict(old) if old else None
    count = products.soft_delete_by_serial(serial, user)
    if old:
        logger.log(user, serial, "deleted", old_snapshot, {"source": "mobile_products"})
    db.commit()
    payload = mobile_base_payload(request, user, CategoryRepository(db))
    payload.update(
        {
            "message": f"{count} produit deplace dans la corbeille.",
            "products": products.active_list(),
            "stats": products.stats(),
        }
    )
    return payload


@router.get("/mobile/product/history", name="api_mobile_product_history")
async def mobile_product_history(request: Request, sn: str = "", db: Session = Depends(get_db)):
    require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    serial = normalize_serial(sn)
    if not serial or not is_valid_serial(serial):
        raise ApiError(400, "Numero de serie invalide.")
    return {
        "csrf_token": csrf_token(request),
        "serial": serial,
        "product": ProductRepository(db).detail_by_serial(serial),
        "logs": ProductLogger(db).recent_for_serial(serial, 100),
    }
