"""Consultation de l'historique Legacy — lecture seule (Lot 4C).

Couche : présentation (intranet, **tous rôles connectés** — ``SCAN_ROLES``).
Recherche paginée dans la base LEGACY dédiée (``legacy_engine()``), colonnes
**dynamiques** par feuille (les valeurs viennent de ``data`` JSON), vue détail
d'une ligne, et **signalement d'erreur** branché sur le système
``user_bug_reports`` EXISTANT (aucune table ni page de traitement créée ici — le
superadmin traite dans ``/admin/user-bug-reports``).

Séparé de ``legacy_admin.py`` (écriture superadmin) : ce module ne fait QUE de la
lecture Legacy + un signalement (qui écrit dans la base PRINCIPALE via le service
de bug report, jamais dans la base Legacy). Si la base Legacy n'est pas
configurée, la page affiche un état neutre.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.application.journaux import signaler_bug
from app.core.database import get_db
from app.core.logging import get_request_id
from app.core.security import safe_redirect_target, verify_csrf
from app.core.templating import render
from app.domain.constants import ADMIN_ROLES
from app.domain.legacy_db import legacy_engine
from app.domain.legacy_repositories.legacy_imports import SqlLegacyImportRepository
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import filter_int, redirect_to

router = APIRouter()

_PER_PAGE = 100

# Colonnes de base quand plusieurs jeux/feuilles sont mélangés à l'écran.
_BASE_COLUMNS = ["serial", "reference", "designation", "client", "sheet", "dataset"]


def _repo() -> SqlLegacyImportRepository | None:
    engine = legacy_engine()
    return SqlLegacyImportRepository(engine) if engine is not None else None


@router.get("/legacy", name="legacy_consult")
async def legacy_consult(
    request: Request,
    q: str = "",
    import_id: int | str = 0,
    sheet: str = "",
    page: int = 1,
    msg: str = "",
    err: str = "",
    db: Session = Depends(get_db),
):
    """Historique Legacy : recherche paginée, filtres jeu + feuille (lecture seule)."""
    user = require_web_user(request, db, permission="legacy.consulter")
    if isinstance(user, RedirectResponse):
        return user
    repo = _repo()
    if repo is None:
        return render(
            request,
            "legacy/consult.html",
            {
                "title": "Historique Legacy",
                "user": user,
                "legacy_enabled": False,
                "is_admin": user.role in ADMIN_ROLES,
                "message": msg,
                "error": err,
            },
        )

    search_query = str(q or "").strip()[:100]
    dataset_id = filter_int(import_id)
    sheet_filter = str(sheet or "").strip()[:190]

    imports = repo.list_imports()
    import_names = {imp.id: imp.name for imp in imports}
    # Feuilles proposées = celles du jeu sélectionné (leurs colonnes diffèrent).
    selected_import = next((imp for imp in imports if imp.id == dataset_id), None)
    sheet_options = list(selected_import.headers.keys()) if selected_import else []
    if sheet_filter and sheet_filter not in sheet_options:
        sheet_filter = ""  # feuille incohérente avec le jeu -> ignorée

    total = repo.count_search(search_query, dataset_id, sheet_filter)
    total_pages = max(1, (total + _PER_PAGE - 1) // _PER_PAGE)
    current_page = min(max(int(page or 1), 1), total_pages)
    offset = (current_page - 1) * _PER_PAGE
    rows = repo.search_rows(search_query, dataset_id, sheet_filter, _PER_PAGE, offset)

    # Colonnes DYNAMIQUES quand une feuille précise est sélectionnée (jeu + feuille) :
    # entêtes exactes de cette feuille ; sinon colonnes de base (vue mélangée).
    dynamic_columns: list[str] = []
    if selected_import and sheet_filter:
        dynamic_columns = list(selected_import.headers.get(sheet_filter, []))

    return render(
        request,
        "legacy/consult.html",
        {
            "title": "Historique Legacy",
            "user": user,
            "legacy_enabled": True,
            "is_admin": user.role in ADMIN_ROLES,
            "message": msg,
            "error": err,
            "rows": rows,
            "imports": imports,
            "import_names": import_names,
            "sheet_options": sheet_options,
            "dynamic_columns": dynamic_columns,
            "base_columns": _BASE_COLUMNS,
            "query": search_query,
            "import_id_filter": dataset_id,
            "sheet_filter": sheet_filter,
            "page": current_page,
            "total": total,
            "total_pages": total_pages,
            "has_previous_page": current_page > 1,
            "has_next_page": current_page < total_pages,
            "previous_page": max(1, current_page - 1),
            "next_page": min(total_pages, current_page + 1),
        },
    )


@router.get("/legacy/rows/{row_id}", name="legacy_row_detail")
async def legacy_row_detail(
    request: Request, row_id: int, msg: str = "", db: Session = Depends(get_db)
):
    """Détail d'une ligne Legacy (toutes ses colonnes) + signalement d'erreur."""
    user = require_web_user(request, db, permission="legacy.consulter")
    if isinstance(user, RedirectResponse):
        return user
    repo = _repo()
    if repo is None:
        return redirect_to("/legacy", err="Base Legacy non configurée.")
    row = repo.get_row(row_id)
    if row is None:
        return redirect_to("/legacy", err="Ligne introuvable.")
    dataset = repo.get_import(row.import_id)
    # Ordre d'affichage = entêtes de la feuille d'origine ; on complète avec toute
    # clé de ``data`` absente des entêtes (défensif : jamais de cellule cachée).
    ordered = list(dataset.headers.get(row.sheet, [])) if dataset else []
    extra = [k for k in row.data if k not in ordered]
    columns = ordered + extra
    return render(
        request,
        "legacy/row_detail.html",
        {
            "title": "Ligne Legacy",
            "user": user,
            "is_admin": user.role in ADMIN_ROLES,
            "message": msg,
            "row": row,
            "columns": columns,
            "dataset_name": dataset.name if dataset else "",
        },
    )


@router.post("/legacy/report-error", name="legacy_report_error")
async def legacy_report_error(request: Request, db: Session = Depends(get_db)):
    """Signale une erreur sur une ligne Legacy → journal des bugs EXISTANT (P4)."""
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="legacy.consulter")
    if isinstance(user, RedirectResponse):
        return user

    row_id = filter_int(form.get("row_id", 0))
    return_page = safe_redirect_target(form.get("return_page"), "/legacy")
    description = str(form.get("description", "")).strip()
    if not description:
        return redirect_to(return_page, msg="Merci de decrire l'erreur constatee.")

    # Contexte du produit legacy (jeu de données, n° de série, référence, feuille)
    # relu EN BASE depuis row_id — jamais depuis le formulaire (un client ne peut
    # pas forger un contexte mensonger dans le signalement).
    repo = _repo()
    row = repo.get_row(row_id) if repo else None
    if row is None:
        return redirect_to("/legacy", err="Ligne introuvable.")
    dataset = repo.get_import(row.import_id)
    serial = row.serial or ""
    reference = row.reference or ""
    dataset_name = dataset.name if dataset else ""
    sheet = row.sheet or ""
    context = (
        f"[Historique Legacy] Signalement sur la ligne #{row_id} — "
        f"jeu de données « {dataset_name} », feuille « {sheet} », "
        f"n° de série « {serial} », référence « {reference} ». "
        f"Erreur signalée : {description}"
    )
    signaler_bug(
        db,
        user_id=user.id,
        username=user.username,
        page=return_page,
        request_id=get_request_id(),
        what_was_doing=context,
        what_was_expected="",
        what_was_obtained="",
    )
    return redirect_to(return_page, msg="Merci, votre signalement a ete enregistre.")
