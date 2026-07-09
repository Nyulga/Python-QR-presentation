"""API JSON : connexion, session et deconnexion mobiles."""

from __future__ import annotations


from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.auth import require_api_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.logging import record_security_event
from app.core.login_rate_guard import LoginRateGuard
from app.core.security import (
    ApiError,
    rotate_session,
    verify_password_or_dummy,
)
from app.domain.repositories import (
    CategoryRepository,
    UserRepository,
)

from app.api.routes.mobile_payloads import mobile_session_payload
from app.api.routes.request_parsing import request_data

router = APIRouter()
settings = get_settings()

_login_guard = LoginRateGuard(
    ip_max=settings.login_ip_attempts_per_window,
    user_max=settings.login_attempts_per_window,
    window_seconds=settings.login_window_seconds,
)


@router.post("/mobile/login", name="api_mobile_login")
async def mobile_login(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    if not username or not password:
        raise ApiError(400, "Identifiants requis.")

    client_ip = request.client.host if request.client else "unknown"
    if not _login_guard.allow(client_ip, username):
        record_security_event(
            "login_rate_limited", request=request, message=f"Rate-limit connexion API pour '{username}'."
        )
        raise ApiError(429, "Trop de tentatives. Reessaie dans quelques minutes.")

    user = UserRepository(db).find_by_username(username)
    # A21 : vérification toujours exécutée (hash factice si compte inconnu) pour
    # ne pas révéler l'existence d'un identifiant par le temps de réponse.
    if not verify_password_or_dummy(password, user.password_hash if user else None):
        raise ApiError(401, "Identifiants incorrects.")
    if user.role not in ("superadmin", "admin", "operateur"):
        raise ApiError(403, "Acces refuse.")

    rotate_session(request, user.id, user.session_version)
    return mobile_session_payload(request, user, CategoryRepository(db))


@router.get("/mobile/me", name="api_mobile_me")
async def mobile_me(request: Request, db: Session = Depends(get_db)):
    user = require_api_user(request, db)
    return mobile_session_payload(request, user, CategoryRepository(db))


@router.post("/mobile/logout", name="api_mobile_logout")
async def mobile_logout(request: Request):
    request.session.clear()
    return {"logged_out": True}
