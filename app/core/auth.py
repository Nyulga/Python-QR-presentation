"""Helpers d'authentification pour web et API."""

from sqlalchemy.orm import Session
from starlette.requests import Request

from app.core.logging import record_security_event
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
    """Exige un utilisateur API connecte avec un role autorise.

    Le refus de role (403) est journalise comme evenement de securite (Lot 5) ;
    pas le simple 401 non-connecte (session expiree cote mobile = frequent,
    pas un signal utile).
    """
    user = current_user(request, db)
    if not user:
        raise ApiError(401, "Non connecte.")
    if user.role not in roles:
        record_security_event(
            "access_denied_role",
            request=request,
            username=user.username,
            user_id=user.id,
            message=f"Role '{user.role}' insuffisant pour cette route API (attendu: {', '.join(roles)}).",
        )
        raise ApiError(403, "Acces refuse.")
    return user
