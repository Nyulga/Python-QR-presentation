"""Routes HTML du site intranet.

Ce paquet remplace l'ancien module monolithique ``app/web/routes.py``. Chaque
sous-module couvre un domaine fonctionnel et expose son propre ``APIRouter`` ;
le routeur principal est assemble ici. Les helpers partages restent importables
via ``from app.web.routes import ...`` pour compatibilite.
"""

from fastapi import APIRouter

from app.web.routes import (
    admin,
    auth,
    commercial_references,
    facturation,
    home,
    legacy_admin,
    legacy_consult,
    legacy_corrections,
    logistique,
    logs,
    manufacturing,
    portal_admin,
    product,
    quality,
    referentiel,
    rma,
    roles,
    sav,
    security_events,
    serial,
    settings,
    user_bug_reports,
    users,
)
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import redirect_to

router = APIRouter()
router.include_router(home.router)
router.include_router(auth.router)
router.include_router(product.router)
router.include_router(referentiel.router)
router.include_router(commercial_references.router)
router.include_router(admin.router)
router.include_router(settings.router)
router.include_router(quality.router)
router.include_router(manufacturing.router)
router.include_router(logistique.router)
router.include_router(facturation.router)
router.include_router(serial.router)
router.include_router(users.router)
router.include_router(roles.router)
router.include_router(sav.router)
router.include_router(rma.router)
router.include_router(logs.router)
router.include_router(security_events.router)
router.include_router(user_bug_reports.router)
router.include_router(portal_admin.router)
router.include_router(legacy_admin.router)
router.include_router(legacy_consult.router)
router.include_router(legacy_corrections.router)

__all__ = ["router", "redirect_to", "require_web_user"]
