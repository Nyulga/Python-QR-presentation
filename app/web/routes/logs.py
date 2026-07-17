"""Routes HTML : journal des bugs (superadmin uniquement)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import JSONResponse, PlainTextResponse, RedirectResponse

from app.core.database import get_db
from app.core.security import verify_csrf
from app.core.templating import render
from app.application.journaux import (
    DuplicateTargetError,
    generer_export_json,
    generer_rapport_developpeur,
    ignorer_bug,
    marquer_doublon,
    marquer_en_cours,
    mettre_a_jour_liens,
    purger_bugs,
    purger_ignores,
    purger_occurrences,
    purger_resolus_anciens,
    resoudre_bug,
)
from app.domain.repositories import ErrorLogRepository
from app.domain.repositories.error_log import CATEGORY_CHOICES, SEVERITY_CHOICES, STATUS_CHOICES
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import redirect_to

router = APIRouter()

_PER_PAGE = 50


@router.get("/admin/bugs", name="admin_bugs")
async def admin_bugs(
    request: Request,
    source: str = "",
    category: str = "",
    severity: str = "",
    status: str = "",
    version: str = "",
    q: str = "",
    only_unresolved: str = "",
    sort: str = "recent",
    page: int = 1,
    msg: str = "",
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, permission="journal.consulter")
    if isinstance(user, RedirectResponse):
        return user

    page = max(1, page)
    offset = (page - 1) * _PER_PAGE
    unresolved = only_unresolved == "1"
    repo = ErrorLogRepository(db)
    filters = dict(
        source=source, category=category, severity=severity, status=status, version=version, query=q
    )
    total = repo.count(only_unresolved=unresolved, **filters)
    # Compteur "non résolues" calculé en base sur tout le périmètre filtré (pas
    # seulement la page courante affichée) — l'ancien calcul côté template
    # (total - résolues de cette page) était faux dès la page 2 ou un filtre.
    unresolved_total = repo.count(only_unresolved=True, **filters)
    entries = repo.list_recent(
        limit=_PER_PAGE, offset=offset, only_unresolved=unresolved, sort=sort, **filters
    )
    total_pages = max(1, (total + _PER_PAGE - 1) // _PER_PAGE)
    return render(
        request,
        "admin/bugs.html",
        {
            "title": "Journal des bugs",
            "user": user,
            "role": user.role,
            "message": msg,
            "entries": entries,
            "total": total,
            "unresolved_total": unresolved_total,
            "counters": repo.dashboard_counters(),
            "page": page,
            "total_pages": total_pages,
            "source_filter": source,
            "category_filter": category,
            "severity_filter": severity,
            "status_filter": status,
            "version_filter": version,
            "q_filter": q,
            "only_unresolved": unresolved,
            "sort": sort,
            "category_choices": CATEGORY_CHOICES,
            "severity_choices": SEVERITY_CHOICES,
            "status_choices": STATUS_CHOICES,
            "version_choices": repo.distinct_versions(),
        },
    )


@router.get("/admin/bugs/{error_id}", name="admin_bug_detail")
async def admin_bug_detail(
    request: Request,
    error_id: int,
    msg: str = "",
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, permission="journal.consulter")
    if isinstance(user, RedirectResponse):
        return user

    repo = ErrorLogRepository(db)
    entry = repo.find(error_id)
    if entry is None:
        return redirect_to("/admin/bugs", msg="Entree introuvable.")
    # Dernieres occurrences detaillees (Lot 2) : chaque apparition reelle du bug.
    occurrences = repo.list_occurrences(error_id, limit=20)
    occurrences_kept = repo.count_occurrences(error_id)
    return render(
        request,
        "admin/bug_detail.html",
        {
            "title": f"Bug #{error_id}",
            "user": user,
            "role": user.role,
            "message": msg,
            "entry": entry,
            "occurrences": occurrences,
            "occurrences_kept": occurrences_kept,
            "status_choices": STATUS_CHOICES,
        },
    )


@router.get("/admin/bugs/{error_id}/report.md", name="admin_bug_report")
async def admin_bug_report(
    request: Request,
    error_id: int,
    db: Session = Depends(get_db),
):
    """Rapport Markdown « développeur » d'un bug (déjà rédigé, spec §9.3)."""

    user = require_web_user(request, db, permission="journal.consulter")
    if isinstance(user, RedirectResponse):
        return user

    repo = ErrorLogRepository(db)
    entry = repo.find(error_id)
    if entry is None:
        return redirect_to("/admin/bugs", msg="Entree introuvable.")
    occurrences = repo.list_occurrences(error_id, limit=1)
    report = generer_rapport_developpeur(entry, occurrences)
    return PlainTextResponse(report, media_type="text/markdown; charset=utf-8")


@router.get("/admin/bugs/{error_id}/report.json", name="admin_bug_report_json")
async def admin_bug_report_json(
    request: Request,
    error_id: int,
    db: Session = Depends(get_db),
):
    """Export JSON « développeur » d'un bug (spec §14 lot 7), déjà rédigé."""

    user = require_web_user(request, db, permission="journal.consulter")
    if isinstance(user, RedirectResponse):
        return user

    repo = ErrorLogRepository(db)
    entry = repo.find(error_id)
    if entry is None:
        return redirect_to("/admin/bugs", msg="Entree introuvable.")
    occurrences = repo.list_occurrences(error_id, limit=20)
    return JSONResponse(generer_export_json(entry, occurrences))


@router.post("/admin/bugs/{error_id}/resolve", name="admin_bug_resolve")
async def admin_bug_resolve(
    request: Request,
    error_id: int,
    db: Session = Depends(get_db),
):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="journal.consulter")
    if isinstance(user, RedirectResponse):
        return user

    resolved = str(form.get("resolved", "1")) == "1"
    comment = str(form.get("resolution_comment", "")).strip()[:2000] or None
    fixed_in_version = str(form.get("fixed_in_version", "")).strip()[:30] or None
    resoudre_bug(
        db,
        error_id,
        resolved,
        resolved_by_user_id=user.id,
        resolved_by_username=user.username,
        resolution_comment=comment if resolved else None,
        fixed_in_version=fixed_in_version if resolved else None,
    )
    label = "resolue" if resolved else "rouverte"
    return redirect_to(f"/admin/bugs/{error_id}", msg=f"Entree #{error_id} marquee {label}.")


@router.post("/admin/bugs/{error_id}/in-progress", name="admin_bug_in_progress")
async def admin_bug_in_progress(
    request: Request,
    error_id: int,
    db: Session = Depends(get_db),
):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="journal.consulter")
    if isinstance(user, RedirectResponse):
        return user

    marquer_en_cours(db, error_id)
    return redirect_to(f"/admin/bugs/{error_id}", msg=f"Entree #{error_id} marquee en cours.")


@router.post("/admin/bugs/{error_id}/ignore", name="admin_bug_ignore")
async def admin_bug_ignore(
    request: Request,
    error_id: int,
    db: Session = Depends(get_db),
):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="journal.consulter")
    if isinstance(user, RedirectResponse):
        return user

    reason = str(form.get("ignored_reason", "")).strip()[:2000] or None
    ignorer_bug(db, error_id, reason)
    return redirect_to(f"/admin/bugs/{error_id}", msg=f"Entree #{error_id} ignoree.")


@router.post("/admin/bugs/{error_id}/duplicate", name="admin_bug_duplicate")
async def admin_bug_duplicate(
    request: Request,
    error_id: int,
    db: Session = Depends(get_db),
):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="journal.consulter")
    if isinstance(user, RedirectResponse):
        return user

    raw_target = str(form.get("duplicate_of_error_id", "")).strip()
    if not raw_target.isdigit():
        return redirect_to(f"/admin/bugs/{error_id}", msg="ID de bug cible invalide.")
    try:
        marquer_doublon(db, error_id, int(raw_target))
    except DuplicateTargetError as exc:
        return redirect_to(f"/admin/bugs/{error_id}", msg=str(exc))
    return redirect_to(
        f"/admin/bugs/{error_id}", msg=f"Entree #{error_id} marquee doublon de #{raw_target}."
    )


@router.post("/admin/bugs/{error_id}/links", name="admin_bug_links")
async def admin_bug_links(
    request: Request,
    error_id: int,
    db: Session = Depends(get_db),
):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="journal.consulter")
    if isinstance(user, RedirectResponse):
        return user

    mettre_a_jour_liens(
        db,
        error_id,
        fixed_in_version=str(form.get("fixed_in_version", "")).strip()[:30] or None,
        linked_github_issue=str(form.get("linked_github_issue", "")).strip()[:255] or None,
        linked_github_pr=str(form.get("linked_github_pr", "")).strip()[:255] or None,
        linked_commit_sha=str(form.get("linked_commit_sha", "")).strip()[:64] or None,
    )
    return redirect_to(f"/admin/bugs/{error_id}", msg="Liens mis a jour.")


@router.post("/admin/bugs/{error_id}/purge-occurrences", name="admin_bug_purge_occurrences")
async def admin_bug_purge_occurrences(
    request: Request,
    error_id: int,
    db: Session = Depends(get_db),
):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="journal.consulter")
    if isinstance(user, RedirectResponse):
        return user

    count = purger_occurrences(db, error_id)
    return redirect_to(f"/admin/bugs/{error_id}", msg=f"{count} occurrence(s) supprimee(s).")


@router.post("/admin/bugs/purge", name="admin_bugs_purge")
async def admin_bugs_purge(
    request: Request,
    db: Session = Depends(get_db),
):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="journal.consulter")
    if isinstance(user, RedirectResponse):
        return user

    count = purger_bugs(db)
    return redirect_to("/admin/bugs", msg=f"{count} entree(s) supprimee(s).")


@router.post("/admin/bugs/purge-resolved", name="admin_bugs_purge_resolved")
async def admin_bugs_purge_resolved(
    request: Request,
    db: Session = Depends(get_db),
):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="journal.consulter")
    if isinstance(user, RedirectResponse):
        return user

    raw_days = str(form.get("days", "")).strip()
    days = int(raw_days) if raw_days.isdigit() else 0
    count = purger_resolus_anciens(db, days)
    return redirect_to("/admin/bugs", msg=f"{count} bug(s) resolu(s) purge(s).")


@router.post("/admin/bugs/purge-ignored", name="admin_bugs_purge_ignored")
async def admin_bugs_purge_ignored(
    request: Request,
    db: Session = Depends(get_db),
):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="journal.consulter")
    if isinstance(user, RedirectResponse):
        return user

    count = purger_ignores(db)
    return redirect_to("/admin/bugs", msg=f"{count} bug(s) ignore(s) purge(s).")
