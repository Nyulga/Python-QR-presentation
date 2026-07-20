"""API JSON pour le site et l'application mobile Android.

Ce paquet remplace l'ancien module monolithique ``app/api/routes.py``. Chaque
sous-module couvre un domaine fonctionnel ; le routeur principal (prefixe
``/api``) est assemble ici.
"""

from fastapi import APIRouter

from app.api.routes import (
    auth,
    mobile,
    mobile_batch,
    product,
    quality,
    serial,
    settings,
    users,
)
from app.api.routes.mobile_payloads import (
    mobile_base_payload,
    mobile_product_payload,
)
from app.api.routes.request_parsing import request_data

router = APIRouter(prefix="/api")
router.include_router(auth.router)
router.include_router(product.router)
router.include_router(mobile.router)
router.include_router(mobile_batch.router)
router.include_router(quality.router)
router.include_router(serial.router)
router.include_router(settings.router)
router.include_router(users.router)

__all__ = [
    "router",
    "mobile_base_payload",
    "mobile_product_payload",
    "request_data",
]
