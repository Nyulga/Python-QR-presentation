"""Routeur mobile agrege par domaines metier.

Couche presentation de l'API mobile Android. Ce paquet remplace l'ancien
module monolithique ``mobile.py`` en conservant les memes chemins, noms de
routes et payloads pour le contrat ``/api/mobile/*``.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.routes.mobile import dashboard, logistique, manufacturing, rma
from app.api.routes.mobile.payload_fields import _specific_fields_by_serial
from app.application.logistique.champs_logistique_mobile import (
    _logistique_custom_fields_for_product,
)

router = APIRouter()
for domain_router in (dashboard.router, manufacturing.router, logistique.router, rma.router):
    router.routes.extend(domain_router.routes)

__all__ = [
    "router",
    "_logistique_custom_fields_for_product",
    "_specific_fields_by_serial",
]
