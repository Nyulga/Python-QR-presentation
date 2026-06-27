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
    cms,
    home,
    logistique,
    logs,
    manufacturing,
    product,
    quality,
    sav,
    serial,
    settings,
    shortcuts,
    ui_texts,
    users,
)
from app.web.routes.common import (
    redirect_to,
    require_web_user,
)

router = APIRouter()
router.include_router(home.router)
router.include_router(auth.router)
router.include_router(product.router)
router.include_router(admin.router)
router.include_router(settings.router)
router.include_router(cms.router)
router.include_router(quality.router)
router.include_router(manufacturing.router)
router.include_router(logistique.router)
router.include_router(serial.router)
router.include_router(shortcuts.router)
router.include_router(ui_texts.router)
router.include_router(users.router)
router.include_router(sav.router)
router.include_router(logs.router)

__all__ = ["router", "redirect_to", "require_web_user"]
