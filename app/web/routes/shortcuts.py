"""Routes HTML : personnalisation des raccourcis personnels du tableau de bord.

Module « raccourcis » du CMS natif (remplacement de Directus). Chaque utilisateur
connecté compose sa barre de raccourcis à partir d'un registre officiel
(``app/domain/shortcuts.py``) : ajouter/retirer, masquer, renommer, réordonner,
puis restaurer le jeu par défaut.

Sécurité :
    - accès réservé aux utilisateurs connectés (tous rôles) ;
    - CSRF vérifié sur chaque POST ;
    - aucune URL libre : seules des clés du registre sont acceptées, et le
      back-end revalide tout (clé connue, droits du rôle, libellé borné) via
      ``UserShortcutRepository.save`` — le formulaire n'est jamais cru sur parole.

Effets de bord : écriture de la préférence en base (table partagée
``user_dashboard_layouts``).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.core.database import get_db
from app.core.security import verify_csrf
from app.core.uow import transaction
from app.core.templating import render
from app.domain import shortcuts as registry
from app.domain.constants import SCAN_ROLES
from app.domain.repositories import UserShortcutRepository

from app.web.routes.access_control import require_web_user
from app.web.routes.routing import redirect_to

router = APIRouter()


def resolve_shortcut_urls(
    request: Request, items: list[dict[str, object]]
) -> list[dict[str, object]]:
    """Ajoute à chaque raccourci son chemin interne (``url``) résolu par nom de route.

    Utilise ``request.url_path_for`` (API Starlette) plutôt qu'une URL en dur :
    aucune URL libre n'apparaît jamais. Si un nom de route du registre n'existe
    pas (route renommée/supprimée), le raccourci est silencieusement écarté —
    filet de sécurité contre un lien mort sur le tableau de bord.
    """

    resolved: list[dict[str, object]] = []
    for item in items:
        try:
            url = request.url_path_for(str(item["route_name"]))
        except Exception:
            continue
        resolved.append({**item, "url": str(url)})
    return resolved


@router.get("/raccourcis", name="shortcuts_manage")
async def shortcuts_manage(request: Request, msg: str = "", db: Session = Depends(get_db)):
    """Page de personnalisation : raccourcis actuels + raccourcis ajoutables."""

    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    repo = UserShortcutRepository(db)
    current = repo.get_preferences(user.id, user.role)
    current_keys = {str(item["key"]) for item in current}
    # Raccourcis du registre autorisés pour ce rôle mais pas encore épinglés.
    available = [
        {"key": d.key, "default_label": d.default_label, "icon": d.icon}
        for d in registry.available_shortcuts(user.role)
        if d.key not in current_keys
    ]
    return render(
        request,
        "shortcuts/manage.html",
        {
            "title": "Mes raccourcis",
            "user": user,
            "role": user.role,
            "message": msg,
            "current_shortcuts": current,
            "available_shortcuts": available,
        },
    )


def _parse_form_preference(form, role: str) -> list[dict[str, object]]:
    """Reconstruit la préférence à partir du formulaire de personnalisation.

    Pour chaque clé du registre autorisée au rôle, un raccourci est retenu s'il
    est « activé » (case ``enabled``). L'ordre vient du champ ``pos_<clé>`` ; la
    visibilité de ``visible_<clé>`` ; le libellé de ``label_<clé>``. La validation
    de fond reste faite par le domaine ; ici on se contente d'assembler.
    """

    enabled = set(form.getlist("enabled"))
    items: list[tuple[float, dict[str, object]]] = []
    for definition in registry.available_shortcuts(role):
        key = definition.key
        if key not in enabled:
            continue
        try:
            position = float(str(form.get(f"pos_{key}", "")).strip() or 1e9)
        except ValueError:
            position = 1e9
        items.append(
            (
                position,
                {
                    "key": key,
                    "label": str(form.get(f"label_{key}", "") or ""),
                    "visible": form.get(f"visible_{key}") is not None,
                },
            )
        )
    items.sort(key=lambda pair: pair[0])
    return [item for _position, item in items]


@router.post("/raccourcis/save", name="shortcuts_save")
async def shortcuts_save(request: Request, db: Session = Depends(get_db)):
    """Enregistre la préférence de raccourcis de l'utilisateur connecté."""

    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    raw = _parse_form_preference(form, user.role)
    _resolved, errors = UserShortcutRepository(db).save(user.id, user.role, raw)
    if errors:
        # Rien n'a été persisté : on signale sans bloquer l'utilisateur.
        return redirect_to("/raccourcis", msg="Certains raccourcis ont été ignorés.")
    db.commit()
    return redirect_to("/raccourcis", msg="Raccourcis enregistrés.")


@router.post("/raccourcis/reset", name="shortcuts_reset")
async def shortcuts_reset(request: Request, db: Session = Depends(get_db)):
    """Restaure le jeu de raccourcis par défaut (supprime la préférence)."""

    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    with transaction(db):
        UserShortcutRepository(db).reset(user.id)
    return redirect_to("/raccourcis", msg="Raccourcis réinitialisés.")
