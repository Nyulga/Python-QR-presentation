"""API JSON : gestion des utilisateurs et mots de passe."""

from __future__ import annotations


from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.auth import require_api_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    ApiError,
    csrf_token,
    rotate_session,
    validate_password_strength,
    verify_api_csrf,
)
from app.domain.constants import (
    SCAN_ROLES,
)
from app.domain.repositories import (
    CategoryRepository,
    UserRepository,
)

from app.application.utilisateurs import changer_mot_de_passe, enregistrer_utilisateur
from app.api.routes.mobile_payloads import mobile_base_payload, require_mobile_role
from app.api.routes.request_parsing import request_data

router = APIRouter()
settings = get_settings()

@router.get("/mobile/users", name="api_mobile_users")
async def mobile_users(request: Request, db: Session = Depends(get_db)):
    user = require_mobile_role(require_api_user(request, db), ("superadmin",))
    payload = mobile_base_payload(request, user, CategoryRepository(db))
    payload["users"] = UserRepository(db).all()
    return payload


@router.post("/mobile/users/save", name="api_mobile_users_save")
async def mobile_users_save(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    require_mobile_role(require_api_user(request, db), ("superadmin",))
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    role = str(data.get("role", "operateur"))
    strength_errors = validate_password_strength(password) if password else ["mot de passe requis"]
    if not username or not password or role not in SCAN_ROLES or strength_errors:
        detail = "Formulaire utilisateur incomplet."
        if strength_errors:
            detail = "Mot de passe trop faible : " + ", ".join(strength_errors)
        raise ApiError(400, detail)
    enregistrer_utilisateur(db, username, password, role)
    payload = await mobile_users(request, db=db)
    payload["message"] = "Utilisateur cree / mis a jour."
    payload["csrf_token"] = csrf_token(request)
    return payload


@router.post("/mobile/password", name="api_mobile_password_update")
async def mobile_password_update(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_api_user(request, db)
    current_password = str(data.get("current_password", ""))
    new_password = str(data.get("new_password", ""))
    confirm_password = str(data.get("confirm_password", ""))
    if not current_password or not new_password or not confirm_password:
        raise ApiError(400, "Merci de remplir tous les champs.")
    if new_password != confirm_password:
        raise ApiError(400, "Les deux nouveaux mots de passe ne correspondent pas.")
    strength_errors = validate_password_strength(new_password)
    if strength_errors:
        raise ApiError(400, "Mot de passe trop faible : " + ", ".join(strength_errors))
    # Vérification de l'ancien mot de passe + mise à jour + transaction portées par
    # le cas d'usage (retourne None si l'actuel est incorrect). La rotation de
    # session (cookie) reste en présentation.
    session_version = changer_mot_de_passe(db, user, current_password, new_password)
    if session_version is None:
        raise ApiError(400, "Mot de passe actuel incorrect.")
    rotate_session(request, user.id, session_version)
    return {"csrf_token": csrf_token(request), "message": "Mot de passe mis a jour."}
