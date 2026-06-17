"""Helpers d'authentification pour web et API."""

from sqlalchemy.orm import Session
from starlette.requests import Request

from app.core.security import ApiError
from app.domain.constants import SCAN_ROLES
from app.domain.models import User
from app.domain.repositories import UserRepository


def current_user(request: Request, db: Session) -> User | None:
    user_id = request.session.get("user_id")
    if not isinstance(user_id, int):
        return None
    user = UserRepository(db).find_by_id(user_id)
    if user is None:
        request.session.clear()
        return None
    session_version = request.session.get("session_version", 0)
    if not isinstance(session_version, int) or session_version != user.session_version:
        request.session.clear()
        return None
    return user


def require_api_user(request: Request, db: Session, roles: tuple[str, ...] = SCAN_ROLES) -> User:
    user = current_user(request, db)
    if not user:
        raise ApiError(401, "Non connecte.")
    if user.role not in roles:
        raise ApiError(403, "Acces refuse.")
    return user
