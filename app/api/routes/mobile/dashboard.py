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
    require_mobile_role,
)
from app.core.auth import require_api_user
from app.core.database import get_db
from app.core.security import ApiError
from app.domain.constants import SCAN_ROLES
from app.domain.repositories import CategoryRepository, ProductRepository
from app.domain.services.public_token import is_valid_public_token

router = APIRouter()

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
