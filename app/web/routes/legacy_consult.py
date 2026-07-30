"""Consultation de l'historique Legacy + signalement et correction d'une ligne.

Couche : présentation (intranet). Recherche paginée dans la base LEGACY dédiée
(``legacy_engine()``), colonnes **dynamiques** par feuille (les valeurs viennent
de ``data`` JSON), vue détail d'une ligne.

Trois niveaux de droits sur ce module, et ils sont distincts exprès :

- ``legacy.consulter`` : recherche, détail, **et signalement d'erreur**. C'est la
  demande du PO — le simple opérateur doit pouvoir signaler ;
- ``legacy.corriger`` : poser une valeur corrigée sur une ligne. Gardé sur la
  ROUTE autant que sur le bouton : un opérateur qui poste l'URL à la main est
  refusé, pas seulement privé de bouton ;
- ``legacy.administrer`` (``legacy_admin.py``) : importer / supprimer un jeu de
  données ENTIER. Rien à voir avec corriger une cellule.

Depuis le lot « signaler et corriger une ligne Legacy », un signalement n'écrit
plus dans le journal des bugs de la base principale mais dans
``legacy_error_reports`` (base Legacy), et il est traité dans l'écran dédié
``/legacy/corrections``. Si la base Legacy n'est pas configurée, les pages
affichent un état neutre — jamais une erreur.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.application.legacy import (
    correct_row_value,
    corrections_by_column,
    report_row_error,
    row_corrections,
)
from app.core.database import get_db
from app.core.security import safe_redirect_target, verify_csrf
from app.core.templating import render
from app.domain.legacy.corrections import (
    CORRECTION_STATUS_LABELS,
    ORPHAN_REASON_LABELS,
)
from app.domain.legacy_db import legacy_engine
from app.domain.legacy_repositories.legacy_corrections import (
    CORRECTION_OK,
    CORRECTION_UNCHANGED,
    CORRECTION_UNKNOWN_COLUMN,
    SqlLegacyCorrectionRepository,
)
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


def _corrections_repo() -> SqlLegacyCorrectionRepository | None:
    engine = legacy_engine()
    return SqlLegacyCorrectionRepository(engine) if engine is not None else None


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
    request: Request, row_id: int, msg: str = "", err: str = "", db: Session = Depends(get_db)
):
    """Détail d'une ligne Legacy : toutes ses colonnes, ses corrections, signalement.

    Chaque colonne corrigée affiche la valeur COURANTE, un marqueur « corrigé », et
    la valeur d'origine du classeur avec son auteur et sa date (décision D5). La
    page dit explicitement que cette valeur diffère volontairement du classeur :
    quelqu'un rouvrira le fichier dans deux ans et doit comprendre pourquoi.
    """
    user = require_web_user(request, db, permission="legacy.consulter")
    if isinstance(user, RedirectResponse):
        return user
    repo = _repo()
    corrections_repo = _corrections_repo()
    if repo is None or corrections_repo is None:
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
    history = row_corrections(corrections_repo, row)
    return render(
        request,
        "legacy/row_detail.html",
        {
            "title": "Ligne Legacy",
            "user": user,
            "message": msg,
            "error": err,
            "row": row,
            "columns": columns,
            "dataset_name": dataset.name if dataset else "",
            "corrections": corrections_by_column(history),
            "correction_history": history,
            "correction_status_labels": CORRECTION_STATUS_LABELS,
            "orphan_reason_labels": ORPHAN_REASON_LABELS,
        },
    )


@router.post("/legacy/report-error", name="legacy_report_error")
async def legacy_report_error(request: Request, db: Session = Depends(get_db)):
    """Signale une erreur sur une ligne Legacy → file ``legacy_error_reports``.

    Ouvert à tout lecteur (``legacy.consulter``). Le contexte (jeu de données,
    feuille, n° de série) est RELU EN BASE depuis ``row_id`` — jamais pris dans le
    formulaire, qu'un client pourrait forger.
    """
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="legacy.consulter")
    if isinstance(user, RedirectResponse):
        return user

    row_id = filter_int(form.get("row_id", 0))
    return_page = safe_redirect_target(form.get("return_page"), "/legacy")
    description = str(form.get("description", "")).strip()[:2000]
    if not description:
        return redirect_to(return_page, msg="Merci de decrire l'erreur constatee.")

    repo = _repo()
    corrections_repo = _corrections_repo()
    if repo is None or corrections_repo is None:
        return redirect_to("/legacy", err="Base Legacy non configurée.")
    report_id = report_row_error(
        repo,
        corrections_repo,
        row_id=row_id,
        description=description,
        reported_by_username=user.username,
    )
    if report_id is None:
        return redirect_to("/legacy", err="Ligne introuvable.")
    return redirect_to(return_page, msg="Merci, votre signalement a ete enregistre.")


@router.post("/legacy/rows/{row_id}/correct", name="legacy_row_correct")
async def legacy_row_correct(request: Request, row_id: int, db: Session = Depends(get_db)):
    """Corrige UNE colonne d'une ligne Legacy (permission ``legacy.corriger``).

    La valeur corrigée est écrite dans ``legacy_rows`` — colonne indexée comprise
    quand c'est un champ indexé — pour que la recherche existante retrouve la ligne
    par sa valeur CORRIGÉE. La valeur d'origine du classeur part dans
    ``legacy_row_corrections`` : elle n'est jamais perdue.
    """
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="legacy.corriger")
    if isinstance(user, RedirectResponse):
        return user

    corrections_repo = _corrections_repo()
    if corrections_repo is None:
        return redirect_to("/legacy", err="Base Legacy non configurée.")

    return_page = safe_redirect_target(form.get("return_page"), f"/legacy/rows/{row_id}")
    column_name = str(form.get("column", "")).strip()[:255]
    new_value = str(form.get("value", ""))
    report_id = filter_int(form.get("report_id", 0)) or None

    code, _correction_id = correct_row_value(
        corrections_repo,
        row_id=row_id,
        column_name=column_name,
        new_value=new_value,
        acting_username=user.username,
        report_id=report_id,
    )
    if code == CORRECTION_OK:
        return redirect_to(
            return_page,
            msg=f"Colonne « {column_name} » corrigée. La valeur d'origine est conservée.",
        )
    if code == CORRECTION_UNCHANGED:
        return redirect_to(return_page, err="La valeur proposée est déjà celle enregistrée.")
    if code == CORRECTION_UNKNOWN_COLUMN:
        return redirect_to(return_page, err="Colonne inconnue pour cette ligne.")
    return redirect_to("/legacy", err="Ligne introuvable.")
