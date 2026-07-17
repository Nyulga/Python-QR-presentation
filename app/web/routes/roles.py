"""Routes HTML : gestion des rôles et de leurs permissions (RBAC, Lot R3).

Réservée à ``roles.gerer`` (décision R-Q1 de la mission : superadmin
uniquement — aucun rôle seedé, système ou personnalisé, ne détient cette
permission par défaut). Les garde-fous (rôle superadmin intouchable, rôles
système ni renommables ni supprimables, rôle personnalisé encore attribué non
supprimable) sont appliqués en couche application (``app/application/roles.py``) ;
cette route se limite à la validation de saisie et au rendu.
"""

from __future__ import annotations

import logging
import re

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.core.database import get_db
from app.core.logging import record_security_event
from app.core.security import verify_csrf
from app.core.templating import render
from app.domain.permissions import ALL_PERMISSIONS, PERMISSIONS_BY_DOMAIN
from app.domain.repositories import RoleRepository, UserRepository
from app.domain.services.permission_resolver import SUPERADMIN_ROLE

from app.application.roles import creer_role, modifier_role, supprimer_role
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import redirect_to

router = APIRouter()
_logger = logging.getLogger(__name__)

# Nom de rôle : commence par une lettre (accents compris), suivie de lettres,
# chiffres, espace, tiret ou point — 2 à 50 caractères. Stocké tel quel dans
# ``users.role`` (FK, lisibilité des journaux) : on exclut la ponctuation
# exotique plutôt que d'échapper au cas par cas dans chaque affichage.
_ROLE_NAME_RE = re.compile(r"^[^\W\d_][\w \-.]{1,49}$", re.UNICODE)


def _valid_role_name(name: str) -> bool:
    return bool(_ROLE_NAME_RE.match(name))


def _role_rows(db: Session) -> list[dict]:
    roles_repo = RoleRepository(db)
    users_repo = UserRepository(db)
    permissions_by_role = roles_repo.permission_map()
    rows = []
    for role in roles_repo.all():
        permissions = (
            ALL_PERMISSIONS
            if role.name == SUPERADMIN_ROLE
            else permissions_by_role.get(role.name, frozenset())
        )
        rows.append(
            {
                "role": role,
                "permissions": permissions,
                "user_count": users_repo.count_by_role(role.name),
            }
        )
    return rows


@router.get("/admin/roles", name="roles")
async def roles_page(request: Request, msg: str = "", db: Session = Depends(get_db)):
    user = require_web_user(request, db, permission="roles.gerer")
    if isinstance(user, RedirectResponse):
        return user
    return render(
        request,
        "roles/index.html",
        {
            "title": "Gestion des rôles",
            "user": user,
            "role": user.role,
            "message": msg,
            "role_rows": _role_rows(db),
            "permissions_by_domain": PERMISSIONS_BY_DOMAIN,
            "superadmin_role": SUPERADMIN_ROLE,
        },
    )


@router.post("/admin/roles/save", name="roles_save")
async def roles_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="roles.gerer")
    if isinstance(user, RedirectResponse):
        return user

    name = str(form.get("name", "")).strip()
    description = str(form.get("description", "")).strip()
    permission_keys = [key for key in form.getlist("permissions") if key in ALL_PERMISSIONS]

    if not name or not _valid_role_name(name):
        return redirect_to(
            "/admin/roles",
            msg="Nom de rôle invalide (2 à 50 caractères, lettres/chiffres/espace/tiret).",
        )

    role = creer_role(db, name, description, permission_keys)
    if role is None:
        return redirect_to("/admin/roles", msg=f"Le rôle « {name} » existe déjà.")

    record_security_event(
        "role_mutation",
        request=request,
        username=user.username,
        user_id=user.id,
        message=f"Rôle « {name} » créé par {user.username}.",
        metadata={"action": "created", "role": name, "permissions": sorted(permission_keys)},
    )
    return redirect_to("/admin/roles", msg=f"Rôle « {name} » créé.")


@router.post("/admin/roles/update", name="roles_update")
async def roles_update(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="roles.gerer")
    if isinstance(user, RedirectResponse):
        return user

    raw_role_id = str(form.get("role_id", "")).strip()
    role_id = int(raw_role_id) if raw_role_id.isdigit() else 0
    roles_repo = RoleRepository(db)
    role = roles_repo.find_by_id(role_id) if role_id else None
    if role is None:
        return redirect_to("/admin/roles", msg="Rôle introuvable.")
    if role.name == SUPERADMIN_ROLE:
        return redirect_to("/admin/roles", msg="Le rôle superadmin n'est pas modifiable.")

    old_name = role.name
    new_name = str(form.get("name", old_name)).strip() if not role.is_system else old_name
    description = str(form.get("description", "")).strip()
    permission_keys = [key for key in form.getlist("permissions") if key in ALL_PERMISSIONS]

    if not role.is_system and (not new_name or not _valid_role_name(new_name)):
        return redirect_to(
            "/admin/roles",
            msg="Nom de rôle invalide (2 à 50 caractères, lettres/chiffres/espace/tiret).",
        )

    before_permissions = sorted(roles_repo.permission_map().get(old_name, frozenset()))

    if not modifier_role(
        db, role, new_name=new_name, description=description, permission_keys=permission_keys
    ):
        return redirect_to("/admin/roles", msg=f"Le nom « {new_name} » est déjà utilisé par un autre rôle.")

    record_security_event(
        "role_mutation",
        request=request,
        username=user.username,
        user_id=user.id,
        message=f"Rôle « {old_name} » modifié par {user.username}.",
        metadata={
            "action": "updated",
            "role": old_name,
            "new_name": new_name if new_name != old_name else None,
            "permissions_before": before_permissions,
            "permissions_after": sorted(permission_keys),
        },
    )
    return redirect_to("/admin/roles", msg=f"Rôle « {new_name} » mis à jour.")


@router.post("/admin/roles/delete", name="roles_delete")
async def roles_delete(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="roles.gerer")
    if isinstance(user, RedirectResponse):
        return user

    raw_role_id = str(form.get("role_id", "")).strip()
    role_id = int(raw_role_id) if raw_role_id.isdigit() else 0
    role = RoleRepository(db).find_by_id(role_id) if role_id else None
    if role is None:
        return redirect_to("/admin/roles", msg="Rôle introuvable.")

    role_name = role.name
    if not supprimer_role(db, role):
        return redirect_to(
            "/admin/roles",
            msg=(
                f"Suppression impossible : « {role_name} » est un rôle système "
                "ou encore attribué à des utilisateurs."
            ),
        )

    record_security_event(
        "role_mutation",
        request=request,
        username=user.username,
        user_id=user.id,
        message=f"Rôle « {role_name} » supprimé par {user.username}.",
        metadata={"action": "deleted", "role": role_name},
    )
    return redirect_to("/admin/roles", msg=f"Rôle « {role_name} » supprimé.")
