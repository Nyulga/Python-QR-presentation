"""Écran dédié « Corrections Legacy » — file des signalements et suivi (D3).

Couche : présentation (intranet, gardé par ``legacy.corriger`` sur la ROUTE comme
sur les boutons). Cet écran est la contrepartie du signalement : jusqu'ici un
signalement partait dans le journal des bugs et ne changeait rien pour le lecteur
suivant. Ici, il devient une file de travail — avec compteur au menu, comme
« Demandes SAV ».

Trois choses y figurent, et les trois sont indispensables :

1. **les signalements**, filtrables par état, chacun avec un accès direct à la
   ligne concernée. Les traiter = ``treated`` (avec ou sans correction attachée) ou
   ``rejected`` **avec un motif obligatoire** ;
2. **les corrections orphelines** — celles qu'une réimportation n'a pas pu
   reposer. Elles ne sont JAMAIS supprimées : sans cet écran, elles
   disparaîtraient de la vue de tout le monde ;
3. **les corrections résorbées** — le classeur porte désormais lui-même la valeur
   corrigée, la divergence est retombée d'elle-même.

Si la base Legacy n'est pas configurée, l'écran affiche un état neutre — jamais
une erreur, et le démarrage de l'intranet n'est pas affecté (convention Legacy).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.application.legacy import treat_error_report
from app.core.database import get_db
from app.core.security import verify_csrf
from app.core.templating import render, route_path
from app.domain.legacy.corrections import (
    CORRECTION_ORPHANED,
    CORRECTION_RESORBED,
    CORRECTION_STATUS_LABELS,
    ORPHAN_REASON_LABELS,
    REPORT_PENDING,
    REPORT_STATUS_LABELS,
    REPORT_STATUSES,
)
from app.domain.legacy_db import legacy_engine
from app.domain.legacy_repositories.legacy_corrections import SqlLegacyCorrectionRepository
from app.domain.legacy_repositories.legacy_imports import SqlLegacyImportRepository
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import redirect_to

router = APIRouter()

_LIMIT = 200

_TREAT_ERRORS = {
    "bad_status": "État de traitement inconnu.",
    "note_required": "Un rejet doit être motivé : expliquez pourquoi le signalement est écarté.",
    "not_found": "Signalement introuvable.",
}


def _repos() -> tuple[SqlLegacyImportRepository, SqlLegacyCorrectionRepository] | None:
    engine = legacy_engine()
    if engine is None:
        return None
    return SqlLegacyImportRepository(engine), SqlLegacyCorrectionRepository(engine)


def _target_url(import_id: int, sheet: str | None, serial: str | None, row_id: int | None) -> str:
    """Lien vers la ligne concernée, choisi pour rester VALIDE dans le temps.

    Quand la ligne porte un n° de série, on pointe la recherche filtrée sur ce
    numéro : elle survit à une réimportation, contrairement à ``legacy_rows.id``
    (``replace_import`` réinsère les lignes avec de nouveaux identifiants). Le lien
    direct par ``row_id`` n'est utilisé qu'en dernier recours, pour les lignes sans
    numéro de série — il peut alors être périmé, ce que l'écran signale.
    """
    if serial:
        return route_path("/legacy", q=serial, import_id=import_id, sheet=(sheet or ""))
    if row_id:
        return f"/legacy/rows/{row_id}"
    return route_path("/legacy", import_id=import_id, sheet=(sheet or ""))


@router.get("/legacy/corrections", name="legacy_corrections")
async def legacy_corrections(
    request: Request,
    status: str = "",
    msg: str = "",
    err: str = "",
    db: Session = Depends(get_db),
):
    """File des signalements + corrections non réappliquées (``legacy.corriger``)."""
    user = require_web_user(request, db, permission="legacy.corriger")
    if isinstance(user, RedirectResponse):
        return user

    repos = _repos()
    if repos is None:
        return render(
            request,
            "legacy/corrections.html",
            {
                "title": "Corrections Legacy",
                "user": user,
                "legacy_enabled": False,
                "message": msg,
                "error": err,
            },
        )
    imports_repo, corrections_repo = repos

    status_filter = str(status or "").strip()
    if status_filter not in REPORT_STATUSES:
        status_filter = ""

    dataset_names = {imp.id: imp.name for imp in imports_repo.list_imports()}
    reports = corrections_repo.list_reports(status_filter, limit=_LIMIT)
    unreapplied = corrections_repo.list_corrections(
        statuses=(CORRECTION_ORPHANED, CORRECTION_RESORBED), limit=_LIMIT
    )
    return render(
        request,
        "legacy/corrections.html",
        {
            "title": "Corrections Legacy",
            "user": user,
            "legacy_enabled": True,
            "message": msg,
            "error": err,
            "reports": reports,
            "unreapplied": unreapplied,
            "orphaned_count": sum(1 for c in unreapplied if c.status == CORRECTION_ORPHANED),
            "resorbed_count": sum(1 for c in unreapplied if c.status == CORRECTION_RESORBED),
            "pending_count": corrections_repo.count_reports(REPORT_PENDING),
            "total_count": corrections_repo.count_reports(),
            "status_filter": status_filter,
            "dataset_names": dataset_names,
            "report_status_labels": REPORT_STATUS_LABELS,
            "correction_status_labels": CORRECTION_STATUS_LABELS,
            "orphan_reason_labels": ORPHAN_REASON_LABELS,
            "target_url": _target_url,
        },
    )


@router.post("/legacy/corrections/{report_id}/treat", name="legacy_corrections_treat")
async def legacy_corrections_treat(
    request: Request, report_id: int, db: Session = Depends(get_db)
):
    """Solde un signalement : ``treated``, ou ``rejected`` AVEC motif obligatoire."""
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="legacy.corriger")
    if isinstance(user, RedirectResponse):
        return user

    repos = _repos()
    if repos is None:
        return redirect_to("/legacy/corrections", err="Base Legacy non configurée.")
    _imports_repo, corrections_repo = repos

    treated, code = treat_error_report(
        corrections_repo,
        report_id,
        status=str(form.get("status", "")),
        resolution_note=str(form.get("resolution_note", ""))[:2000],
        acting_username=user.username,
    )
    if not treated:
        return redirect_to(
            "/legacy/corrections", err=_TREAT_ERRORS.get(code, "Traitement impossible.")
        )
    return redirect_to("/legacy/corrections", msg="Signalement mis à jour.")
