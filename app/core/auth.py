"""Helpers d'authentification et d'autorisation pour web et API.

Depuis la mission RBAC (Lot R2), l'autorisation ne compare plus des tuples de
rôles mais des **permissions** métier résolues par ``PermissionResolver``. Le
résolveur est construit UNE fois par requête (carte rôle→permissions chargée en
une requête SQL) et mémorisé sur ``request.state`` — cf. ``get_permission_resolver``.
Le superadmin détient toutes les permissions par construction.
"""

from __future__ import annotations

from sqlalchemy.orm import Session
from starlette.requests import Request

from app.core.logging import record_security_event
from app.core.security import ApiError
from app.domain.models import User
from app.domain.repositories import RoleRepository, UserRepository
from app.domain.services.permission_resolver import PermissionResolver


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


def get_permission_resolver(request: Request, db: Session) -> PermissionResolver:
    """Résolveur de permissions de la requête courante (construit une seule fois).

    La carte rôle→permissions est chargée en UNE requête (``RoleRepository``)
    puis mémorisée sur ``request.state`` : toutes les vérifications d'accès d'une
    même requête HTTP partagent cet instantané immuable, sans SQL supplémentaire.
    """

    resolver = getattr(request.state, "permission_resolver", None)
    if resolver is None:
        resolver = PermissionResolver(RoleRepository(db).permission_map())
        request.state.permission_resolver = resolver
    return resolver


def user_has_permission(request: Request, db: Session, user: User, permission: str) -> bool:
    """Indique si ``user`` détient ``permission`` (via le résolveur de requête)."""

    return get_permission_resolver(request, db).has(user.role, permission)


def role_has_permission(db: Session, role: str, permission: str) -> bool:
    """Variante sans contexte HTTP : construit un résolveur éphémère depuis la base.

    Réservée aux rares points d'autorisation hors requête (helpers de couche
    présentation/domaine sans ``request`` sous la main). Ne bénéficie pas du cache
    par requête — à n'utiliser que sur des opérations peu fréquentes (export…).
    """

    return PermissionResolver(RoleRepository(db).permission_map()).has(role, permission)


def require_api_user(
    request: Request, db: Session, *, permission: str | None = None
) -> User:
    """Exige un utilisateur API connecté et, si ``permission`` fourni, l'autorise.

    Sans ``permission`` : simple exigence d'authentification (préférences perso,
    changement de mot de passe…). Avec ``permission`` : refus 403 si le rôle ne la
    détient pas. Le refus (403) est journalisé comme événement de sécurité
    (``access_denied_permission``) ; pas le simple 401 non-connecté (session
    expirée côté mobile = fréquent, pas un signal utile).
    """

    user = current_user(request, db)
    if not user:
        raise ApiError(401, "Non connecte.")
    if permission is not None and not user_has_permission(request, db, user, permission):
        record_security_event(
            "access_denied_permission",
            request=request,
            username=user.username,
            user_id=user.id,
            message=(
                f"Role '{user.role}' sans la permission '{permission}' "
                f"pour cette route API."
            ),
        )
        raise ApiError(403, "Acces refuse.")
    return user
