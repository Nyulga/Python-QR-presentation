"""Routes HTML : connexion, deconnexion et changement de mot de passe."""

from __future__ import annotations


from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.core.config import get_settings
from app.core.database import get_db
from app.core.logging import record_security_event
from app.core.login_rate_guard import LoginRateGuard
from app.core.security import (
    rotate_session,
    safe_redirect_target,
    validate_password_strength,
    verify_csrf,
    verify_password_or_dummy,
)
from app.core.templating import render
from app.domain.repositories import (
    UserRepository,
)

from app.application.utilisateurs import changer_mot_de_passe
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import redirect_to

router = APIRouter()
settings = get_settings()

_login_guard = LoginRateGuard(
    ip_max=settings.login_ip_attempts_per_window,
    user_max=settings.login_attempts_per_window,
    window_seconds=settings.login_window_seconds,
)


@router.post("/login", name="login")
async def login(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)

    username = str(form.get("username", "")).strip()
    password = str(form.get("password", ""))
    success_redirect = safe_redirect_target(form.get("redirect"), "/admin")
    failure_redirect = safe_redirect_target(form.get("failure_redirect"), "/")

    if not username or not password:
        request.session["login_error"] = "Merci de remplir tous les champs."
        return RedirectResponse(failure_redirect, status_code=303)

    client_ip = request.client.host if request.client else "unknown"
    if not _login_guard.allow(client_ip, username):
        record_security_event(
            "login_rate_limited", request=request, message=f"Rate-limit connexion pour '{username}'."
        )
        request.session["login_error"] = "Trop de tentatives. Reessaie dans quelques minutes."
        return RedirectResponse(failure_redirect, status_code=303)

    user = UserRepository(db).find_by_username(username)
    # A21 : verify systématique (hash factice si compte inconnu) avant le test,
    # pour ne pas révéler par le temps de réponse qu'un identifiant n'existe pas.
    password_ok = verify_password_or_dummy(password, user.password_hash if user else None)
    if user and password_ok:
        rotate_session(request, user.id, user.session_version)
        return RedirectResponse(success_redirect, status_code=303)

    request.session["login_error"] = "Identifiants incorrects."
    return RedirectResponse(failure_redirect, status_code=303)


@router.post("/logout", name="logout")
async def logout(request: Request):
    form = await request.form()
    verify_csrf(request, form)
    request.session.clear()
    return redirect_to("/")


@router.get("/password", name="password")
async def password(request: Request, msg: str = "", error: str = "", db: Session = Depends(get_db)):
    user = require_web_user(request, db)
    if isinstance(user, RedirectResponse):
        return user
    return render(
        request,
        "users/password.html",
        {"title": "Changer le mot de passe", "user": user, "message": msg, "error": error},
    )


@router.post("/password", name="password_update")
async def password_update(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db)
    if isinstance(user, RedirectResponse):
        return user

    current_password = str(form.get("current_password", ""))
    new_password = str(form.get("new_password", ""))
    confirm_password = str(form.get("confirm_password", ""))
    if not current_password or not new_password or not confirm_password:
        return redirect_to("/password", error="Merci de remplir tous les champs.")
    if new_password != confirm_password:
        return redirect_to("/password", error="Les deux nouveaux mots de passe ne correspondent pas.")
    strength_errors = validate_password_strength(new_password)
    if strength_errors:
        return redirect_to("/password", error="Mot de passe trop faible : " + ", ".join(strength_errors))

    session_version = changer_mot_de_passe(db, user, current_password, new_password)
    if session_version is None:
        return redirect_to("/password", error="Mot de passe actuel incorrect.")
    rotate_session(request, user.id, session_version)
    return redirect_to("/password", msg="Mot de passe mis a jour.")
