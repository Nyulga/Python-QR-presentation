"""Routes HTML : gestion des utilisateurs."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    validate_password_strength,
    verify_csrf,
)
from app.core.templating import render
from app.domain.repositories import (
    RoleRepository,
    UserRepository,
)
from app.domain.services.permission_resolver import SUPERADMIN_ROLE

from app.application.utilisateurs import (
    changer_role_utilisateur,
    enregistrer_utilisateur,
    reinitialiser_mot_de_passe_utilisateur,
    supprimer_utilisateur,
)
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import redirect_to

router = APIRouter()
settings = get_settings()
_logger = logging.getLogger(__name__)

@router.get("/users", name="users")
async def users(request: Request, msg: str = "", db: Session = Depends(get_db)):
    user = require_web_user(request, db, permission="utilisateurs.gerer")
    if isinstance(user, RedirectResponse):
        return user
    users_repository = UserRepository(db)
    return render(
        request,
        "users/index.html",
        {
            "title": "Gestion utilisateurs",
            "user": user,
            "role": user.role,
            "message": msg,
            "users": users_repository.all(),
            "current_user_id": user.id,
            "superadmin_count": users_repository.count_by_role(SUPERADMIN_ROLE),
            "roles": RoleRepository(db).all(),
        },
    )


@router.post("/users/save", name="users_save")
async def users_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="utilisateurs.gerer")
    if isinstance(user, RedirectResponse):
        return user
    username = str(form.get("username", "")).strip()
    password = str(form.get("password", ""))
    role = str(form.get("role", "operateur"))
    users_repository = UserRepository(db)
    known_role_names = {r.name for r in RoleRepository(db).all()}
    strength_errors = validate_password_strength(password) if password else ["mot de passe requis"]

    if not (username and password and role in known_role_names and not strength_errors):
        if strength_errors:
            return redirect_to("/users", msg="Mot de passe trop faible : " + ", ".join(strength_errors))
        return redirect_to("/users", msg="Formulaire utilisateur incomplet.")

    # Seul un superadmin ATTRIBUE le rôle superadmin. Sans conséquence tant que
    # `utilisateurs.gerer` reste superadmin-only, mais le jour où la permission
    # est déléguée, son porteur pourrait se fabriquer un superadmin.
    if role == SUPERADMIN_ROLE and user.role != SUPERADMIN_ROLE:
        return redirect_to("/users", msg="Seul un superadmin peut attribuer le role superadmin.")

    # Ce formulaire fait un UPSERT : sur un compte existant il ÉCRASE le mot de
    # passe. Le laisser viser un superadmin permettrait d'en reprendre le
    # contrôle par « recréation », alors que /users/reset-password l'interdit
    # explicitement. Deux chemins, une seule règle.
    existing = users_repository.find_by_username(username)
    if existing is not None and existing.role == SUPERADMIN_ROLE:
        return redirect_to(
            "/users",
            msg=(
                "Un compte superadmin ne se modifie pas depuis ce formulaire. "
                "Utilise le changement de role dedie."
            ),
        )

    enregistrer_utilisateur(db, username, password, role)
    return redirect_to("/users", msg="Utilisateur cree / mis a jour.")


@router.post("/users/change-role", name="users_change_role")
async def users_change_role(request: Request, db: Session = Depends(get_db)):
    """Change le rôle d'un compte SANS toucher à son mot de passe.

    Le formulaire d'upsert exigeait un mot de passe : changer un rôle obligeait
    donc à réinitialiser celui de la personne. Cette route dédiée porte les
    quatre gardes d'escalade (rôle connu, jamais le sien, dernier superadmin,
    attribution de superadmin réservée aux superadmins).
    """
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="utilisateurs.gerer")
    if isinstance(user, RedirectResponse):
        return user

    raw_target_user_id = str(form.get("user_id", "")).strip()
    target_user_id = int(raw_target_user_id) if raw_target_user_id.isdigit() else 0
    new_role = str(form.get("role", "")).strip()
    if not target_user_id or not new_role:
        return redirect_to("/users", msg="Formulaire de changement de role incomplet.")

    users_repository = UserRepository(db)
    if new_role not in {r.name for r in RoleRepository(db).all()}:
        return redirect_to("/users", msg="Role inconnu.")

    target = users_repository.find_by_id(target_user_id)
    if target is None:
        return redirect_to("/users", msg="Utilisateur introuvable.")
    # Garde 2 — protection contre l'auto-enfermement : personne ne change son
    # propre rôle, pas même un superadmin.
    if target.id == user.id:
        return redirect_to("/users", msg="Impossible de changer son propre role.")
    # Garde 3 — anti-lockout, la plus parlante pour l'opérateur, donc évaluée
    # avant les refus d'habilitation. Rétrograder un superadmin reste AUTORISÉ
    # s'il en reste un autre : c'est un besoin explicite.
    if (
        target.role == SUPERADMIN_ROLE
        and new_role != SUPERADMIN_ROLE
        and users_repository.count_by_role(SUPERADMIN_ROLE) <= 1
    ):
        return redirect_to("/users", msg="Impossible de retrograder le dernier superadmin.")
    # Garde 4bis (AJOUT au brief, cf. note de livraison) — symétrique de §5.3 :
    # /users/save refuse désormais de TOUCHER un superadmin existant. Sans cette
    # garde, le même acteur non-superadmin pourrait rétrograder un superadmin
    # par cette route — la même incohérence « deux chemins, deux règles ».
    # Rétrograder un superadmin reste possible POUR UN SUPERADMIN (garde 3).
    if target.role == SUPERADMIN_ROLE and user.role != SUPERADMIN_ROLE:
        return redirect_to("/users", msg="Seul un superadmin peut modifier le role d'un superadmin.")
    # Garde 4 — mêmes clés maîtresses que /users/save.
    if new_role == SUPERADMIN_ROLE and user.role != SUPERADMIN_ROLE:
        return redirect_to("/users", msg="Seul un superadmin peut attribuer le role superadmin.")
    if target.role == new_role:
        return redirect_to("/users", msg=f"{target.username} porte deja le role {new_role}.")

    previous_role = target.role
    if not changer_role_utilisateur(db, target.id, new_role):
        return redirect_to("/users", msg="Utilisateur introuvable.")
    _logger.warning(
        "role_changed actor=%s target=%s (id=%s) from=%s to=%s",
        user.username, target.username, target.id, previous_role, new_role,
    )
    return redirect_to("/users", msg=f"Role de {target.username} change en {new_role}.")


@router.post("/users/reset-password", name="users_reset_password")
async def users_reset_password(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="utilisateurs.gerer")
    if isinstance(user, RedirectResponse):
        return user

    raw_target_user_id = str(form.get("user_id", "")).strip()
    target_user_id = int(raw_target_user_id) if raw_target_user_id.isdigit() else 0
    new_password = str(form.get("new_password", ""))
    confirm_password = str(form.get("confirm_password", ""))
    if not target_user_id or not new_password or not confirm_password:
        return redirect_to("/users", msg="Formulaire de reinitialisation incomplet.")
    if new_password != confirm_password:
        return redirect_to("/users", msg="Les deux mots de passe ne correspondent pas.")

    users_repository = UserRepository(db)
    target = users_repository.find_by_id(target_user_id)
    if target is None:
        return redirect_to("/users", msg="Utilisateur introuvable.")
    if target.id == user.id:
        return redirect_to("/users", msg="Utilise la page Mot de passe pour changer ton propre mot de passe.")
    if target.role == SUPERADMIN_ROLE:
        return redirect_to("/users", msg="La reinitialisation directe n'est pas disponible pour le role superadmin.")

    strength_errors = validate_password_strength(new_password)
    if strength_errors:
        return redirect_to("/users", msg="Mot de passe trop faible : " + ", ".join(strength_errors))

    reinitialiser_mot_de_passe_utilisateur(db, target.id, new_password)
    _logger.warning(
        "password_reset actor=%s target=%s (id=%s)",
        user.username, target.username, target.id,
    )
    return redirect_to("/users", msg=f"Mot de passe reinitialise pour {target.username}.")


@router.post("/users/delete", name="users_delete")
async def users_delete(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="utilisateurs.gerer")
    if isinstance(user, RedirectResponse):
        return user

    raw_target_user_id = str(form.get("user_id", "")).strip()
    target_user_id = int(raw_target_user_id) if raw_target_user_id.isdigit() else 0
    if not target_user_id:
        return redirect_to("/users", msg="Utilisateur a supprimer manquant.")

    users_repository = UserRepository(db)
    target = users_repository.find_by_id(target_user_id)
    if target is None:
        return redirect_to("/users", msg="Utilisateur introuvable.")
    if target.id == user.id:
        return redirect_to("/users", msg="Impossible de supprimer le compte connecte.")
    if target.role == SUPERADMIN_ROLE and users_repository.count_by_role(SUPERADMIN_ROLE) <= 1:
        return redirect_to("/users", msg="Impossible de supprimer le dernier superadmin.")

    deleted_username = target.username
    deleted_id = target.id
    if not supprimer_utilisateur(db, target.id):
        return redirect_to(
            "/users",
            msg=(
                "Suppression impossible : ce compte est encore reference par la base. "
                "Change plutot son mot de passe ou son role."
            ),
        )
    _logger.warning(
        "user_deleted actor=%s deleted=%s (id=%s)",
        user.username, deleted_username, deleted_id,
    )
    return redirect_to("/users", msg=f"Compte {deleted_username} supprime.")
