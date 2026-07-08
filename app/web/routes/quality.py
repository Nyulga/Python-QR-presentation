"""Routes HTML : controle qualite."""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    normalize_serial,
    verify_csrf,
)
from app.core.templating import render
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
    ReferenceRepository,
    product_dict,
)
from app.domain.quality_details import (
    legacy_quality_columns as _legacy_quality_columns,
    quality_value as _quality_value,
)

from app.application.reference_labels import attach_reference_labels
from app.web.routes.access_control import require_web_user
from app.web.routes.category_selection import _selected_category
from app.web.routes.routing import filter_int, redirect_to

router = APIRouter()
settings = get_settings()

def _quality_details_from_form(
    form: Any,
    serial: str,
    rules: list[dict[str, Any]],
    step_order: int,
) -> list[dict[str, Any]]:
    details: list[dict[str, Any]] = []
    for index, rule in enumerate(rules):
        rule_key = str(rule.get("id") or f"default_{index}")
        value = _quality_value(form.get(f"quality_check_{serial}_{rule_key}", ""))
        details.append(
            {
                "rule_id": str(rule.get("id") or ""),
                "label": str(rule.get("label") or ""),
                "step_order": QualityControlRuleRepository._step_order(rule.get("step_order") or step_order),
                "step_name": QualityControlRuleRepository._step_name(
                    rule.get("step_name"),
                    QualityControlRuleRepository._step_order(rule.get("step_order") or step_order),
                ),
                "is_blocking": bool(rule.get("is_blocking", True)),
                "value": value,
            }
        )
    return details


QUALITY_PER_PAGE = 50


@router.get("/quality", name="quality")
async def quality(
    request: Request,
    sn: str = "",
    q: str = "",
    product_family: str = "",
    product_type: str = "",
    reference: str = "",
    page: int = 1,
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    products = ProductRepository(db)
    quality_controls = QualityControlRepository(db)
    categories_repo = CategoryRepository(db)
    serial = normalize_serial(sn)
    search_query = str(q or "").strip()[:100]
    product_family_filter = filter_int(product_family)
    product_type_filter = filter_int(product_type)
    reference_filter = filter_int(reference)

    # Vue ciblee sur un numero precis (depuis la vue rapide ou un scan).
    if serial:
        rows = products.active_by_serials([serial])
        total_candidates = len(rows)
        current_page = 1
        total_pages = 1
    else:
        # Par defaut : tous les produits sans controle qualite valide, filtrables
        # comme l'onglet Produit (recherche + Famille + Sous-ensemble) et pagines.
        total_candidates = products.count_quality_candidates(
            search_query, product_type_filter, product_family_filter, reference_filter
        )
        total_pages = max(1, (total_candidates + QUALITY_PER_PAGE - 1) // QUALITY_PER_PAGE)
        current_page = min(max(int(page or 1), 1), total_pages)
        offset = (current_page - 1) * QUALITY_PER_PAGE
        rows = products.quality_candidates_filtered(
            search_query,
            product_type_filter,
            product_family_filter,
            QUALITY_PER_PAGE,
            offset,
            reference_filter,
        )

    # Colonnes « Réf » / « Désignation » (v2.34.0) : enrichit les lignes avec le
    # code + la désignation de la référence (elles ne portent que reference_id).
    attach_reference_labels(db, rows)
    quality_by_serial = quality_controls.find_by_serials([row["serial"] for row in rows])
    latest_logs = ProductLogger(db).latest_by_serials([row["serial"] for row in rows])
    rules_repo = QualityControlRuleRepository(db)
    quality_rules_by_product = rules_repo.active_by_product_ids(rows)
    quality_plan_by_serial = {
        row["serial"]: QualityControlRuleRepository.quality_plan(
            quality_rules_by_product.get(row.get("sous_ensemble_id") or row["produit"], []),
            quality_by_serial.get(row["serial"]),
        )
        for row in rows
    }
    return render(
        request,
        "quality/index.html",
        {
            "title": "Controle qualite",
            "user": user,
            "role": user.role,
            "products": rows,
            "quality_by_serial": quality_by_serial,
            "quality_rules_by_product": quality_rules_by_product,
            "quality_plan_by_serial": quality_plan_by_serial,
            "latest_logs": latest_logs,
            "quality_labels": QUALITY_RESULT_LABELS,
            "quality_options": list(QUALITY_RESULT_LABELS.items()),
            "quality_pending": QUALITY_PENDING,
            "quality_ok": QUALITY_OK,
            "stock_status": STOCK_LOCATION,
            "categories": categories_repo.category_payload(),
            "operator_categories": categories_repo.category_payload(),
            "is_admin": user.role in ADMIN_ROLES,
            "unassigned_product": UNASSIGNED_PRODUCT,
            "message": request.session.pop("quality_message", ""),
            "errors": request.session.pop("quality_errors", []),
            "single_serial": serial,
            "query": search_query,
            "product_family_filter": product_family_filter,
            "product_type_filter": product_type_filter,
            "reference_filter": reference_filter,
            "reference_tree": ReferenceRepository(db).by_category_map(include_inactive=False),
            "product_family_options": categories_repo.family_rows(),
            "product_categories": categories_repo.category_payload(),
            "page": current_page,
            "per_page": QUALITY_PER_PAGE,
            "total_pages": total_pages,
            "total_candidates": total_candidates,
            "has_previous_page": current_page > 1,
            "has_next_page": current_page < total_pages,
            "previous_page": max(1, current_page - 1),
            "next_page": min(total_pages, current_page + 1),
        },
    )


@router.get("/quality/passed", name="quality_passed")
async def quality_passed(
    request: Request,
    q: str = "",
    product_family: str = "",
    product_type: str = "",
    reference: str = "",
    page: int = 1,
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    products = ProductRepository(db)
    categories_repo = CategoryRepository(db)
    search_query = str(q or "").strip()[:100]
    product_family_filter = filter_int(product_family)
    product_type_filter = filter_int(product_type)
    reference_filter = filter_int(reference)

    total_passed = products.count_quality_passed(
        search_query, product_type_filter, product_family_filter, reference_filter
    )
    total_pages = max(1, (total_passed + QUALITY_PER_PAGE - 1) // QUALITY_PER_PAGE)
    current_page = min(max(int(page or 1), 1), total_pages)
    offset = (current_page - 1) * QUALITY_PER_PAGE
    rows = products.quality_passed_filtered(
        search_query,
        product_type_filter,
        product_family_filter,
        QUALITY_PER_PAGE,
        offset,
        reference_filter,
    )
    return render(
        request,
        "quality/passed.html",
        {
            "title": "Produits controle qualite OK",
            "user": user,
            "role": user.role,
            "is_admin": user.role in ADMIN_ROLES,
            "products": rows,
            "quality_ok": QUALITY_OK,
            "query": search_query,
            "product_family_filter": product_family_filter,
            "product_type_filter": product_type_filter,
            "reference_filter": reference_filter,
            "reference_tree": ReferenceRepository(db).by_category_map(include_inactive=False),
            "product_family_options": categories_repo.family_rows(),
            "product_categories": categories_repo.category_payload(),
            "page": current_page,
            "per_page": QUALITY_PER_PAGE,
            "total_pages": total_pages,
            "total_passed": total_passed,
            "has_previous_page": current_page > 1,
            "has_next_page": current_page < total_pages,
            "previous_page": max(1, current_page - 1),
            "next_page": min(total_pages, current_page + 1),
        },
    )


@router.get("/quality/failed", name="quality_failed")
async def quality_failed(
    request: Request,
    q: str = "",
    product_type: str = "",
    reference: str = "",
    page: int = 1,
    db: Session = Depends(get_db),
):
    """Page dédiée : produits « Non conforme » (contrôle qualité KO)."""
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    products = ProductRepository(db)
    categories_repo = CategoryRepository(db)
    search_query = str(q or "").strip()[:100]
    product_type_filter = filter_int(product_type)
    reference_filter = filter_int(reference)

    total_failed = products.count_non_conforming(search_query, product_type_filter, 0, reference_filter)
    total_pages = max(1, (total_failed + QUALITY_PER_PAGE - 1) // QUALITY_PER_PAGE)
    current_page = min(max(int(page or 1), 1), total_pages)
    offset = (current_page - 1) * QUALITY_PER_PAGE
    rows = products.non_conforming_filtered(
        search_query, product_type_filter, 0, QUALITY_PER_PAGE, offset, reference_filter
    )
    return render(
        request,
        "quality/failed.html",
        {
            "title": "Controles non conformes",
            "user": user,
            "role": user.role,
            "is_admin": user.role in ADMIN_ROLES,
            "products": rows,
            "query": search_query,
            "product_type_filter": product_type_filter,
            "reference_filter": reference_filter,
            "reference_tree": ReferenceRepository(db).by_category_map(include_inactive=False),
            "product_categories": categories_repo.category_payload(),
            "page": current_page,
            "per_page": QUALITY_PER_PAGE,
            "total_pages": total_pages,
            "total_failed": total_failed,
            "has_previous_page": current_page > 1,
            "has_next_page": current_page < total_pages,
            "previous_page": max(1, current_page - 1),
            "next_page": min(total_pages, current_page + 1),
        },
    )


@router.post("/quality/save", name="quality_save")
async def quality_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    serials = [normalize_serial(value) for value in form.getlist("serial[]")]
    commentaires = list(form.getlist("commentaire_qualite[]"))
    product_names = list(form.getlist("produit[]"))
    product_news = list(form.getlist("produit_new[]"))
    quality_steps = list(form.getlist("quality_step[]"))
    products = ProductRepository(db)
    categories_repo = CategoryRepository(db)
    quality_controls = QualityControlRepository(db)
    quality_rules = QualityControlRuleRepository(db)
    logger = ProductLogger(db)
    saved = 0
    alerted = 0
    errors: list[str] = []
    attention_serials: list[str] = []

    for index, serial in enumerate(serials):
        if not serial:
            continue
        product = products.find_active_by_serial(serial)
        if not product:
            errors.append(f"{serial} : produit actif introuvable.")
            attention_serials.append(serial)
            continue
        product_select = str(product_names[index] if index < len(product_names) else "").strip()
        product_new = str(product_news[index] if index < len(product_news) else "").strip()
        product_name, product_category_id = _selected_category(
            categories_repo,
            product_select,
            product_new if user.role in ADMIN_ROLES else "",
        )
        if is_missing_article_choice(product_name):
            ProductAlertRepository(db).create_missing_article(
                serial,
                user,
                MISSING_ARTICLE_CHOICE,
                commentaires[index] if index < len(commentaires) else "",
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

        old = quality_controls.find_by_serial(serial)
        rules = quality_rules.active_for_product_ids(
            product.sous_ensemble_id,
            product.product_family_id,
            product.produit,
        )
        old_plan = QualityControlRuleRepository.quality_plan(rules, old)
        try:
            step_order = int(str(quality_steps[index] if index < len(quality_steps) else old_plan["current_step"]))
        except ValueError:
            step_order = int(old_plan["current_step"] or 1)
        current_rules = [
            rule
            for rule in rules
            if QualityControlRuleRepository._step_order(rule.get("step_order")) == step_order
        ]
        details = _quality_details_from_form(form, serial, current_rules, step_order)
        merged_details = QualityControlRuleRepository.merge_step_details(
            old.get("checks") if old else [],
            details,
            step_order,
        )
        next_plan = QualityControlRuleRepository.quality_plan(
            rules,
            {"checks": merged_details},
        )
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
                "commentaire": commentaires[index] if index < len(commentaires) else "",
                "updated_by": user.username,
            }
        )
        db.flush()
        new = quality_controls.find_by_serial(serial)
        logger.log(user, serial, "controle_qualite", old, new)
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
    request.session["quality_pending_serials"] = attention_serials
    alert_suffix = f" {alerted} alerte(s) sous-ensemble a creer envoyee(s)." if alerted else ""
    request.session["quality_message"] = (
        f"{saved} controle(s) qualite enregistre(s). "
        "Les produits OK passent en fiche fin fabrication avant stock."
        f"{alert_suffix}"
    )
    request.session["quality_errors"] = errors
    return redirect_to("/quality")


@router.post("/quality/history/delete", name="quality_history_delete")
async def quality_history_delete(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    products = ProductRepository(db)
    quality_controls = QualityControlRepository(db)
    logger = ProductLogger(db)
    delete_all = str(form.get("delete_all", "")).strip() == "1"
    if delete_all:
        reset_status = products.reset_all_quality_statuses(user)
        deleted_controls = quality_controls.delete_all_history()
        deleted_logs = logger.delete_all_quality_logs()
        logger.log(
            user,
            "*",
            "quality_history_deleted_all",
            {
                "scope": "all_products",
                "deleted_quality_controls": deleted_controls,
                "deleted_quality_logs": deleted_logs,
            },
            {
                "status_reset_to": QUALITY_IN_PROGRESS_STATUS,
                "reset_status_count": reset_status,
            },
        )
        db.commit()
        request.session["quality_pending_serials"] = []
        request.session["quality_message"] = (
            "Historique QC supprime pour tous les produits : "
            f"{deleted_controls} fiche(s) QC, {deleted_logs} log(s) QC, "
            f"{reset_status} statut(s) remis en fin de fabrication."
        )
        return redirect_to("/quality")

    raw_values = list(form.getlist("serial[]"))
    raw_values.extend(re.split(r"[\s,;]+", str(form.get("serials_text", ""))))
    serials = list(dict.fromkeys(normalize_serial(value) for value in raw_values if normalize_serial(value)))
    if not serials:
        message = "Aucun numero de serie fourni pour supprimer l'historique QC."
        if str(form.get("redirect_to", "")).strip() == "/products/create":
            return redirect_to("/products/create", sn=normalize_serial(form.get("return_serial", "")), msg=message)
        request.session["quality_message"] = message
        return redirect_to("/quality")

    old_quality = quality_controls.find_by_serials(serials)
    deleted_controls = quality_controls.delete_history(serials)
    deleted_logs = logger.delete_quality_logs(serials)
    reset_status = 0

    for serial in serials:
        product = products.find_active_by_serial(serial)
        old_product_snapshot = product_dict(product) if product else None
        if product and product.produit != UNASSIGNED_PRODUCT and not is_missing_article_choice(product.produit):
            reset_status += products.update_status(serial, QUALITY_IN_PROGRESS_STATUS, user)
            db.flush()
        logger.log(
            user,
            serial,
            "quality_history_deleted",
            {
                "quality_control": old_quality.get(serial),
                "deleted_quality_logs": deleted_logs,
                "product": old_product_snapshot,
            },
            {
                "status_reset_to": QUALITY_IN_PROGRESS_STATUS if product else None,
            },
        )

    db.commit()
    message = (
        f"Historique QC supprime pour {len(serials)} produit(s) : "
        f"{deleted_controls} fiche(s) QC, {deleted_logs} log(s) QC, {reset_status} statut(s) remis en fin de fabrication."
    )
    if str(form.get("redirect_to", "")).strip() == "/products/create":
        return redirect_to("/products/create", sn=normalize_serial(form.get("return_serial", serials[0])), msg=message)
    request.session["quality_pending_serials"] = serials
    request.session["quality_message"] = message
    return redirect_to("/quality")
