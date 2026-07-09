"""Endpoints mobiles de fin de fabrication, stock et bundle atelier.

Couche presentation de l'API mobile. Les validations, ecritures BD, transactions,
messages et succes partiels historiques vivent desormais dans les cas d'usage
``app/application/manufacturing/fin_fabrication_mobile.py`` (SKILL §10/§15) ; ce
module se limite au parsing des requetes, a la construction du message utilisateur
et du payload de reponse.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.application.manufacturing import (
    mettre_en_stock_mobile,
    regrouper_bundle_mobile,
    valider_fiches_fabrication_mobile,
)
from app.api.routes.mobile_payloads import require_mobile_role
from app.api.routes.request_parsing import request_data
from app.api.routes.mobile.manufacturing_payload import _manufacturing_payload
from app.api.routes.mobile.payload_fields import _mobile_serials
from app.core.auth import require_api_user
from app.core.database import get_db
from app.core.security import ApiError, verify_api_csrf
from app.domain.constants import SCAN_ROLES

router = APIRouter()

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

    result = valider_fiches_fabrication_mobile(db, user, items)
    message = f"{result.saved} fiche(s) fin de fabrication validee(s)."
    if result.sheet_serial:
        message += f" Fiche {result.sheet_serial} creee."
    return _manufacturing_payload(
        request,
        user,
        db,
        serials=result.serials,
        message=message,
        errors=result.errors,
    )


@router.post("/mobile/manufacturing/stock", name="api_mobile_manufacturing_stock")
async def mobile_manufacturing_stock(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    items = data.get("items")
    if not isinstance(items, list):
        raise ApiError(400, "Liste de produits a mettre en stock manquante.")

    result = mettre_en_stock_mobile(db, user, items)
    return _manufacturing_payload(
        request,
        user,
        db,
        serials=result.serials,
        message=f"{result.count} produit(s) mis en stock.",
        errors=result.errors,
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

    result = regrouper_bundle_mobile(db, user, items, label)
    if not result.accepted:
        return _manufacturing_payload(
            request, user, db,
            serials=result.serials,
            message="Aucun produit valide pour le bundle.",
            errors=result.errors,
        )
    if result.echec_creation:
        raise ApiError(400, "Creation du bundle impossible.")
    payload = _manufacturing_payload(
        request, user, db,
        serials=result.serials,
        message=f"Bundle {result.bundle_serial} cree — {result.count} produit(s) en stock.",
        errors=result.errors,
    )
    payload["bundle_serial"] = result.bundle_serial
    return payload
