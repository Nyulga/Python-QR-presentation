"""API JSON : controle qualite mobile."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import Response

from app.core.auth import require_api_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    ApiError,
    csrf_token,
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
    QUALITY_KO,
    QUALITY_OK,
    QUALITY_PENDING,
    QUALITY_RESULT_LABELS,
    SCAN_ROLES,
    STOCK_LOCATION,
    UNASSIGNED_PRODUCT,
    is_missing_article_choice,
)
from app.domain.repositories import (
    CategoryRepository,
    ProductAlertRepository,
    ProductLogger,
    ProductRepository,
    QualityControlRepository,
    QualityControlRuleRepository,
    product_dict,
)
from app.domain.quality_details import (
    legacy_quality_columns as _legacy_quality_columns,
    quality_overwrite_reason,
    quality_value as _quality_value,
)

from app.api.routes.mobile_payloads import (
    _selected_category,
    mobile_base_payload,
    require_mobile_role,
)
from app.api.routes.request_parsing import request_data

router = APIRouter()
settings = get_settings()

def _quality_details_from_item(
    item: dict[str, Any],
    rules: list[dict[str, Any]],
    step_order: int = 1,
) -> list[dict[str, Any]]:
    raw_checks = item.get("checks")
    submitted: dict[str, str] = {}
    if isinstance(raw_checks, list):
        for check in raw_checks:
            if not isinstance(check, dict):
                continue
            key = str(check.get("rule_id") or check.get("label") or "").strip()
            if key:
                submitted[key] = _quality_value(check.get("value"))
    elif isinstance(raw_checks, dict):
        submitted = {str(key): _quality_value(value) for key, value in raw_checks.items()}

    details: list[dict[str, Any]] = []
    for index, rule in enumerate(rules):
        rule_id = str(rule.get("id") or "")
        label = str(rule.get("label") or "")
        fallback_key = f"default_{index}"
        value = (
            submitted.get(rule_id)
            or submitted.get(label)
            or submitted.get(fallback_key)
            or QUALITY_PENDING
        )
        rule_step_order = QualityControlRuleRepository._step_order(rule.get("step_order") or step_order)
        details.append(
            {
                "rule_id": rule_id,
                "label": label,
                "step_order": rule_step_order,
                "step_name": QualityControlRuleRepository._step_name(rule.get("step_name"), rule_step_order),
                "is_blocking": bool(rule.get("is_blocking", True)),
                "value": _quality_value(value),
            }
        )
    return details


@router.get("/mobile/quality", name="api_mobile_quality")
async def mobile_quality(
    request: Request,
    sn: str = "",
    sns: str = "",
    db: Session = Depends(get_db),
):
    user = require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    products = ProductRepository(db)
    quality_controls = QualityControlRepository(db)
    quality_rules = QualityControlRuleRepository(db)
    logger = ProductLogger(db)
    serial = normalize_serial(sn)
    batch_serials = [
        normalize_serial(value)
        for value in str(sns or "").replace(";", ",").split(",")
        if normalize_serial(value)
    ]
    if batch_serials:
        rows = products.active_by_serials(list(dict.fromkeys(batch_serials)))
    elif serial:
        rows = products.active_by_serials([serial])
    else:
        rows = products.quality_candidates(50)
    serials = [row["serial"] for row in rows]
    quality_by_serial = quality_controls.find_by_serials(serials)
    quality_rules_by_product = quality_rules.active_by_product_ids(rows)
    quality_plan_by_serial = {
        row["serial"]: QualityControlRuleRepository.quality_plan(
            quality_rules_by_product.get(row.get("sous_ensemble_id") or row["produit"], []),
            quality_by_serial.get(row["serial"]),
        )
        for row in rows
    }
    payload = mobile_base_payload(request, user, CategoryRepository(db))
    payload.update(
        {
            "products": rows,
            "quality_by_serial": quality_by_serial,
            "quality_rules_by_product": quality_rules_by_product,
            "quality_plan_by_serial": quality_plan_by_serial,
            "latest_logs": logger.latest_by_serials(serials),
            "quality_labels": QUALITY_RESULT_LABELS,
            "quality_pending": QUALITY_PENDING,
            "quality_ok": QUALITY_OK,
            "stock_status": STOCK_LOCATION,
            "manufacturing_sheet_status": MANUFACTURING_SHEET_STATUS,
        }
    )
    return payload


@router.get("/mobile/quality/procedure/{rule_id}.pdf", name="api_mobile_quality_procedure")
async def mobile_quality_procedure(rule_id: int, request: Request, db: Session = Depends(get_db)):
    """PDF de procédure d'un point de contrôle, pour l'opérateur mobile.

    Le contexte ``/mobile/quality`` expose ``help_text`` et ``has_procedure_pdf``
    par règle ; l'APK récupère le PDF ici avec l'auth API (id de la règle).
    """
    require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    pdf = QualityControlRuleRepository(db).get_procedure_pdf(rule_id)
    if pdf is None:
        raise ApiError(404, "Procedure introuvable.")
    return Response(
        content=pdf["content"],
        media_type=pdf["content_type"],
        headers={"Content-Disposition": f'inline; filename="{pdf["filename"]}"'},
    )


@router.post("/mobile/quality/save", name="api_mobile_quality_save")
async def mobile_quality_save(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    items = data.get("items")
    if not isinstance(items, list):
        raise ApiError(400, "Liste de controles manquante.")

    products = ProductRepository(db)
    quality_controls = QualityControlRepository(db)
    quality_rules = QualityControlRuleRepository(db)
    logger = ProductLogger(db)
    saved = 0
    alerted = 0
    errors: list[str] = []
    attention_serials: list[str] = []

    for item in items:
        if not isinstance(item, dict):
            continue
        serial = normalize_serial(item.get("serial", ""))
        if not serial:
            continue
        product = products.find_active_by_serial(serial)
        if not product:
            errors.append(f"{serial} : produit actif introuvable.")
            attention_serials.append(serial)
            continue
        product_select = str(
            item.get("sous_ensemble_id")
            or item.get("product_category_id")
            or item.get("category_id")
            or item.get("produit")
            or item.get("product")
            or ""
        ).strip()
        product_new = str(item.get("produit_new") or "").strip()
        product_name, product_category_id = _selected_category(
            CategoryRepository(db),
            product_select,
            product_new if user.role in ADMIN_ROLES else "",
        )
        if is_missing_article_choice(product_name):
            ProductAlertRepository(db).create_missing_article(
                serial,
                user,
                MISSING_ARTICLE_CHOICE,
                str(item.get("commentaire") or ""),
            )
            logger.log(
                user,
                serial,
                "missing_article_alert",
                product_dict(product),
                {"requested": MISSING_ARTICLE_CHOICE},
            )
            alerted += 1
            continue
        if product_name and product_name != UNASSIGNED_PRODUCT and product_name != product.produit:
            old_product_snapshot = product_dict(product)
            assignment_action = "assigned" if product.produit == UNASSIGNED_PRODUCT else "updated"
            products.assign_category(serial, product_name, user, product_category_id)
            quality_controls.reset_for_serial(serial, user)
            db.flush()
            db.expire_all()
            logger.log(
                user,
                serial,
                assignment_action,
                old_product_snapshot,
                products.find_active_by_serial(serial),
            )
            product = products.find_active_by_serial(serial)
        if not product or product.produit == UNASSIGNED_PRODUCT:
            errors.append(f"{serial} : choisis le sous-ensemble avant d'enregistrer le controle.")
            attention_serials.append(serial)
            continue

        rules = quality_rules.active_for_product_ids(
            product.sous_ensemble_id,
            product.product_family_id,
            product.produit,
        )
        old = quality_controls.find_by_serial(serial)
        # v2.30.0 : réécriture d'un contrôle déjà validé (QC existant ou statut
        # avancé) → on ne bloque pas, mais on tracera l'événement pour le rendre
        # consultable dans l'historique produit. Calcul AVANT toute mutation.
        overwrite_reason = quality_overwrite_reason(product.statut, old, product.emplacement)
        old_plan = QualityControlRuleRepository.quality_plan(rules, old)
        step_order = QualityControlRuleRepository._step_order(
            item.get("quality_step") or item.get("step_order") or old_plan["current_step"]
        )
        current_rules = [
            rule
            for rule in rules
            if QualityControlRuleRepository._step_order(rule.get("step_order")) == step_order
        ]
        details = _quality_details_from_item(item, current_rules, step_order)
        if not item.get("checks"):
            details = [
                {"rule_id": "", "label": "Controle visuel", "step_order": step_order, "step_name": f"Etape {step_order}", "is_blocking": True, "value": _quality_value(item.get("controle_visuel"))},
                {"rule_id": "", "label": "Controle fonctionnel", "step_order": step_order, "step_name": f"Etape {step_order}", "is_blocking": True, "value": _quality_value(item.get("controle_fonctionnel"))},
                {"rule_id": "", "label": "Controle etiquette", "step_order": step_order, "step_name": f"Etape {step_order}", "is_blocking": True, "value": _quality_value(item.get("controle_etiquette"))},
            ]
        merged_details = QualityControlRuleRepository.merge_step_details(
            old.get("checks") if old else [],
            details,
            step_order,
        )
        next_plan = QualityControlRuleRepository.quality_plan(rules, {"checks": merged_details})
        resultat = QualityControlRuleRepository.result_from_plan(next_plan)
        controle_visuel, controle_fonctionnel, controle_etiquette = _legacy_quality_columns(merged_details)

        quality_controls.upsert(
            {
                "serial": serial,
                "resultat": resultat,
                "controle_visuel": controle_visuel,
                "controle_fonctionnel": controle_fonctionnel,
                "controle_etiquette": controle_etiquette,
                "checks": merged_details,
                "current_step": next_plan["current_step"] or 1,
                "total_steps": next_plan["total_steps"],
                "completed_steps": next_plan["completed_steps"],
                "commentaire": str(item.get("commentaire") or ""),
                "updated_by": user.username,
            }
        )
        db.flush()
        new = quality_controls.find_by_serial(serial)
        logger.log(user, serial, "controle_qualite", old, new)
        if overwrite_reason:
            # Trace dédiée : réécriture d'un contrôle/produit déjà renseigné.
            logger.log(user, serial, "controle_qualite_reecriture", old, new)
        saved += 1
        if resultat == QUALITY_KO:
            old_product_snapshot = product_dict(products.find_active_by_serial(serial))
            products.update_status(serial, NON_CONFORMING_STATUS, user)
            db.flush()
            logger.log(
                user,
                serial,
                "status_changed",
                old_product_snapshot,
                products.find_active_by_serial(serial),
            )
            attention_serials.append(serial)
        elif resultat == QUALITY_OK:
            old_product_snapshot = product_dict(products.find_active_by_serial(serial))
            current_product = products.find_active_by_serial(serial)
            current_status = current_product.statut if current_product else ""
            if current_status not in {FINISHED_MANUFACTURING_STATUS, MANUFACTURING_SHEET_STATUS}:
                products.update_status(serial, MANUFACTURING_SHEET_STATUS, user)
                db.flush()
                logger.log(
                    user,
                    serial,
                    "status_changed",
                    old_product_snapshot,
                    products.find_active_by_serial(serial),
                )
        elif resultat != QUALITY_OK:
            old_product_snapshot = product_dict(products.find_active_by_serial(serial))
            next_step = next_plan.get("current_step") or 1
            products.update_status(serial, f"{QUALITY_IN_PROGRESS_STATUS} etape {next_step}", user)
            db.flush()
            logger.log(
                user,
                serial,
                "status_changed",
                old_product_snapshot,
                products.find_active_by_serial(serial),
            )
            attention_serials.append(serial)

    db.commit()
    payload = await mobile_quality(request, db=db)
    alert_suffix = f" {alerted} alerte(s) sous-ensemble a creer envoyee(s)." if alerted else ""
    payload["message"] = (
        f"{saved} controle(s) qualite enregistre(s). "
        "Les produits OK passent en fiche fin fabrication avant stock."
        f"{alert_suffix}"
    )
    payload["errors"] = errors
    payload["attention_serials"] = attention_serials
    payload["csrf_token"] = csrf_token(request)
    return payload
