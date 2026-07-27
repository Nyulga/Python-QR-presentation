"""Endpoints mobiles de tableau de bord et resolution de jeton.

Couche presentation de l'API mobile. Sert le payload de fiche mobile existant
et la resolution des QR publics opaques, sans modifier le contrat consomme par
l'APK.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.routes.mobile_payloads import (
    mobile_base_payload,
    mobile_product_payload,
)
from app.core.auth import require_api_user
from app.core.database import get_db
from app.core.security import ApiError
from app.domain.repositories import CategoryRepository, ProductRepository
from app.domain.repositories.rma import RmaRepository
from app.domain.rma.constants import status_label
from app.domain.services.public_token import is_valid_public_token

router = APIRouter()

@router.get("/mobile/dashboard", name="api_mobile_dashboard")
async def mobile_dashboard(request: Request, sn: str = "", db: Session = Depends(get_db)):
    user = require_api_user(request, db, permission="scan.utiliser")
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
    user = require_api_user(request, db, permission="scan.utiliser")
    clean = str(token or "").strip()
    if not is_valid_public_token(clean):
        raise ApiError(400, "Jeton invalide.")

    # Branche PRODUIT historique strictement inchangée : mêmes clés, mêmes
    # valeurs et même construction de payload pour les APK déjà déployées.
    serial = ProductRepository(db).serial_for_public_token(clean)
    if serial:
        payload = mobile_base_payload(request, user, CategoryRepository(db))
        payload.update({"serial": serial})
        return payload

    case = RmaRepository(db).find_by_public_token(clean)
    if case is not None:
        payload = mobile_base_payload(request, user, CategoryRepository(db))
        payload.update(
            {
                "type": "rma",
                "case_id": case.id,
                "rma_number": case.rma_number,
                "status_label": status_label(case.status),
            }
        )
        return payload
    raise ApiError(404, "Jeton inconnu.")
