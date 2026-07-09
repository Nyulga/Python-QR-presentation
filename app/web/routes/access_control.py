"""Contrôle d'accès des routes HTML (authentification, redirection de connexion).

Couche : présentation. Regroupe la garde d'accès des pages intranet
(``require_web_user``) et les helpers de redirection vers la connexion pour les
surfaces protégées. Extrait de l'ancien ``common.py`` (nom vague, §14).
"""

from __future__ import annotations

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.core.auth import current_user
from app.core.logging import record_security_event
from app.core.security import safe_redirect_target
from app.domain.models import User
from app.web.routes.routing import redirect_to


def require_web_user(
    request: Request, db: Session, roles: tuple[str, ...] | None = None
) -> User | RedirectResponse:
    """Exige un utilisateur connecté (et, si ``roles`` fourni, un rôle autorisé).

    Retourne l'utilisateur, une redirection vers l'accueil si non connecté, ou
    lève ``HTTPException`` 403 si le rôle n'est pas autorisé.

    Le refus de rôle est journalisé comme événement de sécurité (Lot 5) — pas
    la simple redirection anonyme, trop fréquente (session expirée, favori)
    pour rester un signal utile.
    """
    user = current_user(request, db)
    if not user:
        return redirect_to("/")
    if roles and user.role not in roles:
        record_security_event(
            "access_denied_role",
            request=request,
            username=user.username,
            user_id=user.id,
            message=f"Role '{user.role}' insuffisant pour cette route (attendu: {', '.join(roles)}).",
        )
        raise HTTPException(status_code=403, detail="Acces refuse.")
    return user


def _remember_login_redirect(request: Request, target: str) -> None:
    """Mémorise en session la cible de retour après connexion (surface protégée)."""
    request.session["login_redirect"] = safe_redirect_target(target, "/admin")
    request.session["login_error"] = "Connexion requise."


def _public_feature_requires_login(enabled: bool, require_authentication: bool) -> bool:
    """Vrai si une surface publique impose la connexion (désactivée ou auth requise)."""
    return require_authentication or not enabled
