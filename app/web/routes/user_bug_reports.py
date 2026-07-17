"""Routes HTML : signalements utilisateurs (Lot 6).

Le formulaire « Signaler un bug » est ouvert à tout utilisateur connecté (pas
seulement superadmin) — cf. `require_web_user(request, db)` sans restriction
de rôle. La consultation/gestion des signalements reste superadmin uniquement.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.core.database import get_db
from app.core.logging import get_request_id
from app.core.security import safe_redirect_target, verify_csrf
from app.core.templating import render
from app.application.journaux import (
    LinkedBugNotFoundError,
    lier_signalement,
    marquer_signalement,
    purger_signalements,
    signaler_bug,
)
from app.domain.repositories import UserBugReportRepository
from app.domain.repositories.user_bug_report import STATUS_CHOICES
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import redirect_to

router = APIRouter()

_PER_PAGE = 50


@router.get("/report-bug", name="report_bug_form")
async def report_bug_form(
    request: Request,
    page: str = "",
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db)
    if isinstance(user, RedirectResponse):
        return user

    return render(
        request,
        "report_bug.html",
        {
            "title": "Signaler un bug",
            "user": user,
            "role": user.role,
            "return_page": safe_redirect_target(page, "/admin"),
        },
    )


@router.post("/report-bug", name="report_bug_submit")
async def report_bug_submit(
    request: Request,
    db: Session = Depends(get_db),
):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db)
    if isinstance(user, RedirectResponse):
        return user

    return_page = safe_redirect_target(form.get("return_page"), "/admin")
    what_was_doing = str(form.get("what_was_doing", "")).strip()
    what_was_expected = str(form.get("what_was_expected", "")).strip()
    what_was_obtained = str(form.get("what_was_obtained", "")).strip()
    if not what_was_doing:
        return redirect_to(
            "/report-bug", page=return_page, msg="Merci de decrire ce que vous faisiez."
        )

    signaler_bug(
        db,
        user_id=user.id,
        username=user.username,
        page=return_page,
        request_id=get_request_id(),
        what_was_doing=what_was_doing,
        what_was_expected=what_was_expected,
        what_was_obtained=what_was_obtained,
    )
    return redirect_to(return_page, msg="Merci, votre signalement a ete enregistre.")


@router.get("/admin/user-bug-reports", name="admin_user_bug_reports")
async def admin_user_bug_reports(
    request: Request,
    status: str = "",
    page: int = 1,
    msg: str = "",
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, permission="journal.consulter")
    if isinstance(user, RedirectResponse):
        return user

    page = max(1, page)
    offset = (page - 1) * _PER_PAGE
    repo = UserBugReportRepository(db)
    total = repo.count(status=status)
    entries = repo.list_recent(limit=_PER_PAGE, offset=offset, status=status)
    total_pages = max(1, (total + _PER_PAGE - 1) // _PER_PAGE)
    return render(
        request,
        "admin/user_bug_reports.html",
        {
            "title": "Signalements utilisateurs",
            "user": user,
            "role": user.role,
            "message": msg,
            "entries": entries,
            "total": total,
            "page": page,
            "total_pages": total_pages,
            "status_filter": status,
            "status_choices": STATUS_CHOICES,
        },
    )


@router.get("/admin/user-bug-reports/{report_id}", name="admin_user_bug_report_detail")
async def admin_user_bug_report_detail(
    request: Request,
    report_id: int,
    msg: str = "",
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, permission="journal.consulter")
    if isinstance(user, RedirectResponse):
        return user

    entry = UserBugReportRepository(db).find(report_id)
    if entry is None:
        return redirect_to("/admin/user-bug-reports", msg="Signalement introuvable.")
    return render(
        request,
        "admin/user_bug_report_detail.html",
        {
            "title": f"Signalement #{report_id}",
            "user": user,
            "role": user.role,
            "message": msg,
            "entry": entry,
        },
    )


@router.post("/admin/user-bug-reports/{report_id}/status", name="admin_user_bug_report_status")
async def admin_user_bug_report_status(
    request: Request,
    report_id: int,
    db: Session = Depends(get_db),
):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="journal.consulter")
    if isinstance(user, RedirectResponse):
        return user

    status = str(form.get("status", "reviewed")).strip()
    if status not in STATUS_CHOICES:
        status = "reviewed"
    marquer_signalement(db, report_id, status)
    return redirect_to(f"/admin/user-bug-reports/{report_id}", msg=f"Signalement marque '{status}'.")


@router.post("/admin/user-bug-reports/{report_id}/link", name="admin_user_bug_report_link")
async def admin_user_bug_report_link(
    request: Request,
    report_id: int,
    db: Session = Depends(get_db),
):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="journal.consulter")
    if isinstance(user, RedirectResponse):
        return user

    raw_target = str(form.get("error_log_id", "")).strip()
    error_log_id = int(raw_target) if raw_target.isdigit() else None
    try:
        lier_signalement(db, report_id, error_log_id)
    except LinkedBugNotFoundError as exc:
        return redirect_to(f"/admin/user-bug-reports/{report_id}", msg=str(exc))
    label = f"lie au bug #{error_log_id}" if error_log_id else "delie"
    return redirect_to(f"/admin/user-bug-reports/{report_id}", msg=f"Signalement {label}.")


@router.post("/admin/user-bug-reports/purge", name="admin_user_bug_reports_purge")
async def admin_user_bug_reports_purge(
    request: Request,
    db: Session = Depends(get_db),
):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="journal.consulter")
    if isinstance(user, RedirectResponse):
        return user

    count = purger_signalements(db)
    return redirect_to("/admin/user-bug-reports", msg=f"{count} signalement(s) supprime(s).")
