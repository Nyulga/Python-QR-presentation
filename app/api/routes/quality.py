"""API JSON : controle qualite mobile.

Couche presentation. L'enregistrement des controles (transaction, succes partiel,
tracage de reecriture) vit dans ``app/application/qualite/`` (SKILL §10/§15) ; la
route se limite au parsing, a la lecture du contexte et au message de reponse.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import Response

from app.application.qualite import enregistrer_controles_qualite_mobile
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
    MANUFACTURING_SHEET_STATUS,
    QUALITY_OK,
    QUALITY_PENDING,
    QUALITY_RESULT_LABELS,
    STOCK_LOCATION,
)
from app.domain.repositories import (
    CategoryRepository,
    ProductLogger,
    ProductRepository,
    QualityControlRepository,
    QualityControlRuleRepository,
)

from app.api.routes.mobile_payloads import mobile_base_payload
from app.api.routes.request_parsing import request_data

router = APIRouter()
settings = get_settings()


@router.get("/mobile/quality", name="api_mobile_quality")
async def mobile_quality(
    request: Request,
    sn: str = "",
    sns: str = "",
    db: Session = Depends(get_db),
):
    user = require_api_user(request, db, permission="qc.effectuer")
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
    require_api_user(request, db, permission="qc.effectuer")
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
    user = require_api_user(request, db, permission="qc.effectuer")
    items = data.get("items")
    if not isinstance(items, list):
        raise ApiError(400, "Liste de controles manquante.")

    result = enregistrer_controles_qualite_mobile(db, user, items)
    payload = await mobile_quality(request, db=db)
    alert_suffix = (
        f" {result.alerted} alerte(s) sous-ensemble a creer envoyee(s)." if result.alerted else ""
    )
    payload["message"] = (
        f"{result.saved} controle(s) qualite enregistre(s). "
        "Les produits OK passent en fiche fin fabrication avant stock."
        f"{alert_suffix}"
    )
    payload["errors"] = result.errors
    payload["attention_serials"] = result.attention_serials
    payload["csrf_token"] = csrf_token(request)
    return payload
