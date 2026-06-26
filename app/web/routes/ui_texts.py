"""Routes HTML : libellés d'interface personnels de l'utilisateur.

Module « libellés personnels » du CMS natif (hiérarchie défaut < global < rôle <
utilisateur). Chaque utilisateur connecté renomme pour lui-même les libellés
proposés par le registre officiel, ou restaure les valeurs héritées.

Sécurité :
    - accès réservé aux utilisateurs connectés (tous rôles) ;
    - CSRF vérifié sur chaque POST ;
    - aucune clé technique n'est modifiée : seules les VALEURS de clés connues
      (registre ``DEFAULT_UI_TEXT_GROUPS``) sont acceptées ; toute clé inconnue
      est ignorée côté serveur (cf. ``AppSettingRepository.set_user_ui_texts``).

Effet de bord : écriture des libellés personnels en base (table partagée
``user_dashboard_layouts``, page ``user_ui_texts:labels``).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.core.database import get_db
from app.core.security import verify_csrf
from app.core.templating import render
from app.domain.constants import SCAN_ROLES
from app.domain.repositories import AppSettingRepository

from app.web.routes.common import redirect_to, require_web_user

router = APIRouter()

# Préfixe des champs de formulaire : `t_<clé>`. Les clés contiennent des points
# (ex. `nav.products`), ce que les noms de champs HTML acceptent sans souci.
FIELD_PREFIX = "t_"

# Rôles éditables (= valeurs de l'énum User.role). L'édition par rôle est
# réservée au superadmin (espace d'administration).
EDITABLE_ROLES = ("superadmin", "admin", "operateur")
ROLE_ADMIN_ROLES = ("superadmin",)


def _clean_role(raw: object) -> str:
    """Renvoie un rôle valide (présent dans ``EDITABLE_ROLES``) ou le premier."""

    candidate = str(raw or "").strip()
    return candidate if candidate in EDITABLE_ROLES else EDITABLE_ROLES[0]


@router.get("/mes-libelles", name="user_ui_texts")
async def user_ui_texts_page(request: Request, msg: str = "", db: Session = Depends(get_db)):
    """Formulaire des libellés personnels, groupés, avec valeur héritée en repère."""

    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    repo = AppSettingRepository(db)
    inherited = repo.inherited_ui_texts(user.role)
    overrides = repo.user_ui_texts(user.id)
    groups = []
    for group_name, items in AppSettingRepository.DEFAULT_UI_TEXT_GROUPS:
        groups.append(
            {
                "name": group_name,
                "items": [
                    {
                        "key": key,
                        "default": default,
                        # Valeur affichée si l'utilisateur n'override pas (héritée).
                        "inherited": inherited.get(key, default),
                        # Override personnel actuel (vide = hérite).
                        "value": overrides.get(key, ""),
                    }
                    for key, default in items
                ],
            }
        )
    return render(
        request,
        "settings/user_ui_texts.html",
        {
            "title": "Mes libellés",
            "user": user,
            "role": user.role,
            "message": msg,
            "ui_text_groups": groups,
        },
    )


@router.post("/mes-libelles/save", name="user_ui_texts_save")
async def user_ui_texts_save(request: Request, db: Session = Depends(get_db)):
    """Enregistre les libellés personnels (clés inconnues ignorées côté serveur)."""

    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    repo = AppSettingRepository(db)
    values: dict[str, str] = {}
    for key in repo.default_ui_texts():
        raw = str(form.get(f"{FIELD_PREFIX}{key}", "") or "").strip()
        if raw:
            values[key] = raw
    repo.set_user_ui_texts(user.id, values)
    db.commit()
    return redirect_to("/mes-libelles", msg="Libellés personnels enregistrés.")


@router.post("/mes-libelles/reset", name="user_ui_texts_reset")
async def user_ui_texts_reset(request: Request, db: Session = Depends(get_db)):
    """Supprime tous les libellés personnels : retour aux valeurs héritées."""

    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    AppSettingRepository(db).reset_user_ui_texts(user.id)
    db.commit()
    return redirect_to("/mes-libelles", msg="Libellés personnels réinitialisés.")


# --- Édition des libellés par RÔLE (espace admin, superadmin) — Lot 2b --- #
@router.get("/settings/libelles-roles", name="role_ui_texts")
async def role_ui_texts_page(
    request: Request, role: str = "", msg: str = "", db: Session = Depends(get_db)
):
    """Éditeur des libellés d'un rôle. La valeur globale sert de repère (placeholder)."""

    user = require_web_user(request, db, ROLE_ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    selected_role = _clean_role(role)
    repo = AppSettingRepository(db)
    # Repère = libellés globaux (défaut + global), AVANT la couche rôle.
    global_texts = repo.ui_texts()
    overrides = repo.role_ui_texts(selected_role)
    groups = []
    for group_name, items in AppSettingRepository.DEFAULT_UI_TEXT_GROUPS:
        groups.append(
            {
                "name": group_name,
                "items": [
                    {
                        "key": key,
                        "global": global_texts.get(key, default),
                        "value": overrides.get(key, ""),
                    }
                    for key, default in items
                ],
            }
        )
    return render(
        request,
        "settings/role_ui_texts.html",
        {
            "title": "Libellés par rôle",
            "user": user,
            "role": user.role,
            "message": msg,
            "editable_roles": EDITABLE_ROLES,
            "selected_role": selected_role,
            "ui_text_groups": groups,
        },
    )


@router.post("/settings/libelles-roles/save", name="role_ui_texts_save")
async def role_ui_texts_save(request: Request, db: Session = Depends(get_db)):
    """Enregistre les libellés d'un rôle (clés inconnues ignorées côté serveur)."""

    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ROLE_ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    selected_role = _clean_role(form.get("role"))
    repo = AppSettingRepository(db)
    values: dict[str, str] = {}
    for key in repo.default_ui_texts():
        raw = str(form.get(f"{FIELD_PREFIX}{key}", "") or "").strip()
        if raw:
            values[key] = raw
    repo.set_role_ui_texts(selected_role, values, user)
    db.commit()
    return redirect_to(
        "/settings/libelles-roles",
        role=selected_role,
        msg=f"Libellés du rôle « {selected_role} » enregistrés.",
    )
