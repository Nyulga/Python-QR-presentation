"""Routes HTML : controle qualite."""

from __future__ import annotations

import re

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
    QUALITY_IN_PROGRESS_STATUS,
    QUALITY_OK,
    QUALITY_PENDING,
    QUALITY_RESULT_LABELS,
    STOCK_LOCATION,
    UNASSIGNED_PRODUCT,
)
from app.domain.repositories import (
    CategoryRepository,
    ProductLogger,
    ProductRepository,
    QualityControlRepository,
    QualityControlRuleRepository,
    ReferenceRepository,
)
from app.application.qualite import (
    enregistrer_controles_qualite,
    supprimer_historique_qualite_serials,
    supprimer_tout_historique_qualite,
)
from app.application.reference_labels import attach_reference_labels
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import filter_int, redirect_to

router = APIRouter()
settings = get_settings()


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
    user = require_web_user(request, db, permission="qc.effectuer")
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
    # Plan par produit via sa clé SÉRIE (exacte par produit : les clés
    # sous-ensemble/nom sont partagées et mélangent les références).
    quality_plan_by_serial = {
        row["serial"]: QualityControlRuleRepository.quality_plan(
            quality_rules_by_product.get(
                row["serial"],
                quality_rules_by_product.get(row.get("sous_ensemble_id") or row["produit"], []),
            ),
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
    user = require_web_user(request, db, permission="qc.effectuer")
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
    user = require_web_user(request, db, permission="qc.effectuer")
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
    user = require_web_user(request, db, permission="qc.effectuer")
    if isinstance(user, RedirectResponse):
        return user

    result = enregistrer_controles_qualite(db, user, form)
    request.session["quality_pending_serials"] = result.attention_serials
    alert_suffix = (
        f" {result.alerted} alerte(s) sous-ensemble a creer envoyee(s)." if result.alerted else ""
    )
    request.session["quality_message"] = (
        f"{result.saved} controle(s) qualite enregistre(s). "
        "Les produits OK passent en fiche fin fabrication avant stock."
        f"{alert_suffix}"
    )
    request.session["quality_errors"] = result.errors
    return redirect_to("/quality")


@router.post("/quality/history/delete", name="quality_history_delete")
async def quality_history_delete(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="qc.administrer")
    if isinstance(user, RedirectResponse):
        return user

    delete_all = str(form.get("delete_all", "")).strip() == "1"
    if delete_all:
        deleted_controls, deleted_logs, reset_status = supprimer_tout_historique_qualite(db, user)
        request.session["quality_pending_serials"] = []
        request.session["quality_message"] = (
            # Report LOT A : le message annonçait « fin de fabrication » alors que
            # `reset_all_quality_statuses` remet en QUALITY_IN_PROGRESS_STATUS.
            # Le code est juste, c'est le message qui mentait — on nomme le statut
            # réel, depuis la constante, pour qu'il ne puisse plus diverger.
            "Historique QC supprime pour tous les produits : "
            f"{deleted_controls} fiche(s) QC, {deleted_logs} log(s) QC, "
            f"{reset_status} statut(s) remis en « {QUALITY_IN_PROGRESS_STATUS} »."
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

    deleted_controls, deleted_logs, reset_status = supprimer_historique_qualite_serials(db, user, serials)
    message = (
        # Même correction que ci-dessus : `supprimer_historique_qualite_serials`
        # remet lui aussi les statuts en QUALITY_IN_PROGRESS_STATUS.
        f"Historique QC supprime pour {len(serials)} produit(s) : "
        f"{deleted_controls} fiche(s) QC, {deleted_logs} log(s) QC, "
        f"{reset_status} statut(s) remis en « {QUALITY_IN_PROGRESS_STATUS} »."
    )
    if str(form.get("redirect_to", "")).strip() == "/products/create":
        return redirect_to("/products/create", sn=normalize_serial(form.get("return_serial", serials[0])), msg=message)
    request.session["quality_pending_serials"] = serials
    request.session["quality_message"] = message
    return redirect_to("/quality")
