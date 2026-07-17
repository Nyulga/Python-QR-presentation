"""Routes HTML : événements de sécurité (superadmin uniquement, Lot 5)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.core.database import get_db
from app.core.security import verify_csrf
from app.core.templating import render
from app.application.journaux import purger_evenements_securite, resoudre_evenement_securite
from app.domain.repositories import SecurityEventRepository
from app.domain.repositories.security_event import EVENT_TYPE_CHOICES, SEVERITY_CHOICES
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import redirect_to

router = APIRouter()

_PER_PAGE = 50


@router.get("/admin/security-events", name="admin_security_events")
async def admin_security_events(
    request: Request,
    event_type: str = "",
    severity: str = "",
    only_unresolved: str = "",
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
    repo = SecurityEventRepository(db)
    filters = dict(event_type=event_type, severity=severity, only_unresolved=unresolved)
    total = repo.count(**filters)
    entries = repo.list_recent(limit=_PER_PAGE, offset=offset, **filters)
    total_pages = max(1, (total + _PER_PAGE - 1) // _PER_PAGE)
    return render(
        request,
        "admin/security_events.html",
        {
            "title": "Événements de sécurité",
            "user": user,
            "role": user.role,
            "message": msg,
            "entries": entries,
            "total": total,
            "page": page,
            "total_pages": total_pages,
            "event_type_filter": event_type,
            "severity_filter": severity,
            "only_unresolved": unresolved,
            "event_type_choices": EVENT_TYPE_CHOICES,
            "severity_choices": SEVERITY_CHOICES,
        },
    )


@router.get("/admin/security-events/{event_id}", name="admin_security_event_detail")
async def admin_security_event_detail(
    request: Request,
    event_id: int,
    msg: str = "",
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, permission="journal.consulter")
    if isinstance(user, RedirectResponse):
        return user

    entry = SecurityEventRepository(db).find(event_id)
    if entry is None:
        return redirect_to("/admin/security-events", msg="Evenement introuvable.")
    return render(
        request,
        "admin/security_event_detail.html",
        {
            "title": f"Événement de sécurité #{event_id}",
            "user": user,
            "role": user.role,
            "message": msg,
            "entry": entry,
        },
    )


@router.post("/admin/security-events/{event_id}/resolve", name="admin_security_event_resolve")
async def admin_security_event_resolve(
    request: Request,
    event_id: int,
    db: Session = Depends(get_db),
):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="journal.consulter")
    if isinstance(user, RedirectResponse):
        return user

    resolved = str(form.get("resolved", "1")) == "1"
    resoudre_evenement_securite(db, event_id, resolved)
    label = "traite" if resolved else "rouvert"
    return redirect_to(f"/admin/security-events/{event_id}", msg=f"Evenement #{event_id} marque {label}.")


@router.post("/admin/security-events/purge", name="admin_security_events_purge")
async def admin_security_events_purge(
    request: Request,
    db: Session = Depends(get_db),
):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="journal.consulter")
    if isinstance(user, RedirectResponse):
        return user

    count = purger_evenements_securite(db)
    return redirect_to("/admin/security-events", msg=f"{count} evenement(s) supprime(s).")
