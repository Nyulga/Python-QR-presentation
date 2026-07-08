"""Routes HTML : journal des bugs (superadmin uniquement)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.core.database import get_db
from app.core.security import verify_csrf
from app.core.templating import render
from app.domain.repositories import ErrorLogRepository
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import redirect_to

router = APIRouter()

_PER_PAGE = 50


@router.get("/admin/bugs", name="admin_bugs")
async def admin_bugs(
    request: Request,
    source: str = "",
    q: str = "",
    only_unresolved: str = "",
    page: int = 1,
    msg: str = "",
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, ("superadmin",))
    if isinstance(user, RedirectResponse):
        return user

    page = max(1, page)
    offset = (page - 1) * _PER_PAGE
    unresolved = only_unresolved == "1"
    repo = ErrorLogRepository(db)
    total = repo.count(only_unresolved=unresolved, source=source, query=q)
    entries = repo.list_recent(
        limit=_PER_PAGE, offset=offset, only_unresolved=unresolved, source=source, query=q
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
            "page": page,
            "total_pages": total_pages,
            "source_filter": source,
            "q_filter": q,
            "only_unresolved": unresolved,
        },
    )


@router.get("/admin/bugs/{error_id}", name="admin_bug_detail")
async def admin_bug_detail(
    request: Request,
    error_id: int,
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, ("superadmin",))
    if isinstance(user, RedirectResponse):
        return user

    entry = ErrorLogRepository(db).find(error_id)
    if entry is None:
        return redirect_to("/admin/bugs", msg="Entree introuvable.")
    return render(
        request,
        "admin/bug_detail.html",
        {
            "title": f"Bug #{error_id}",
            "user": user,
            "role": user.role,
            "entry": entry,
        },
    )


@router.post("/admin/bugs/{error_id}/resolve", name="admin_bug_resolve")
async def admin_bug_resolve(
    request: Request,
    error_id: int,
    db: Session = Depends(get_db),
):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ("superadmin",))
    if isinstance(user, RedirectResponse):
        return user

    resolved = str(form.get("resolved", "1")) == "1"
    ErrorLogRepository(db).set_resolved(error_id, resolved)
    db.commit()
    label = "resolue" if resolved else "rouverte"
    return redirect_to("/admin/bugs", msg=f"Entree #{error_id} marquee {label}.")


@router.post("/admin/bugs/purge", name="admin_bugs_purge")
async def admin_bugs_purge(
    request: Request,
    db: Session = Depends(get_db),
):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ("superadmin",))
    if isinstance(user, RedirectResponse):
        return user

    count = ErrorLogRepository(db).purge_all()
    db.commit()
    return redirect_to("/admin/bugs", msg=f"{count} entree(s) supprimee(s).")
