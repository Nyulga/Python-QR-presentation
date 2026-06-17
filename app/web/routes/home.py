"""Routes HTML : page d'accueil, redirection legacy et page hors-ligne."""

from __future__ import annotations


from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.core.auth import current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.templating import render, route_path
from app.domain.repositories import (
    AppSettingRepository,
)


router = APIRouter()
settings = get_settings()

@router.get("/", name="home")
async def home(request: Request, db: Session = Depends(get_db)):
    login_error = request.session.pop("login_error", "")
    user = current_user(request, db)
    return render(
        request,
        "home.html",
        {
            "title": "Innled - Connexion",
            "login_error": login_error,
            "body_class": "login-page",
            "user": user,
            "home_welcome_message": AppSettingRepository(db).home_welcome_message(),
            "login_redirect": request.session.pop("login_redirect", "/admin"),
        },
    )


@router.get("/index.php", name="legacy_index")
async def legacy_index(request: Request):
    route = request.query_params.get("r", "")
    params = dict(request.query_params)
    params.pop("r", None)
    legacy_map = {
        "": "/",
        "admin": "/admin",
        "product": "/product",
        "products": "/products",
        "products/import": "/products/import",
        "serials/generate": "/serials/generate",
        "serials/manage": "/serials/manage",
        "settings/product-fields": "/products/attributes",
        "users": "/users",
        "password": "/password",
        "sav": "/sav",
    }
    return RedirectResponse(route_path(legacy_map.get(route, "/"), **params), status_code=308)


@router.get("/offline", name="offline")
async def offline(request: Request):
    return render(request, "offline.html", {"title": "Hors connexion"})
