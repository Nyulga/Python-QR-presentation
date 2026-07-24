"""Routes HTML : dossiers SAV / RMA (web interne, lot S3a).

Premiere surface UI utilisable du module SAV. Ces routes n'ecrivent AUCUNE
logique metier : elles exposent les cas d'usage S2 (``app/application/rma/``),
qui portent leur transaction et committent. Une route ne fait donc JAMAIS
``commit``/``rollback`` (garde-fou ``test_architecture_garde_fous``).

Invariant de securite (patron OBLIGATOIRE, cf. ``logs.py``/``logistique.py``) :
  - GET : ``require_web_user(..., permission="rma.xxx")`` d'abord ; introuvable
    -> redirection vers la liste avec un message.
  - POST : ``verify_csrf`` EN PREMIER, PUIS ``require_web_user``, PUIS le cas
    d'usage dans un ``try/except RmaDomainError`` -> flash (PRG 303). Une erreur
    METIER ne produit JAMAIS un 500 : elle redirige avec ``str(exc)``.

Prefixe ``/sav/dossiers`` : distinct de ``/sav`` (formulaire public d'admission),
qui n'est pas touche. ``/sav/dossiers/nouveau`` est declare AVANT
``/sav/dossiers/{case_id}`` pour ne pas etre capture comme un identifiant.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.core.database import get_db
from app.core.templating import render
from app.domain.repositories import ClientRepository, UserRepository
from app.domain.repositories.rma import RmaRepository
from app.domain.rma import constants
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import filter_int

router = APIRouter()

_PER_PAGE = 50


@router.get("/sav/dossiers", name="rma_list")
async def rma_list(
    request: Request,
    status: str = "",
    client_id: str = "",
    assignee_user_id: str = "",
    q: str = "",
    sort: str = "recent",
    page: int = 1,
    msg: str = "",
    db: Session = Depends(get_db),
):
    """Liste paginee + filtres (statut, client, affecte, recherche)."""
    user = require_web_user(request, db, permission="rma.view")
    if isinstance(user, RedirectResponse):
        return user

    status_filter = status if status in constants.STATUSES else ""
    client_filter = filter_int(client_id)
    assignee_filter = filter_int(assignee_user_id)
    search = str(q or "").strip()[:100]

    repo = RmaRepository(db)
    filters = dict(
        status=status_filter,
        client_id=client_filter or None,
        assignee_user_id=assignee_filter or None,
        query=search,
    )
    total = repo.count(**filters)
    total_pages = max(1, (total + _PER_PAGE - 1) // _PER_PAGE)
    current_page = min(max(int(page or 1), 1), total_pages)
    offset = (current_page - 1) * _PER_PAGE
    cases = repo.list_recent(limit=_PER_PAGE, offset=offset, sort=sort, **filters)

    return render(
        request,
        "rma/list.html",
        {
            "title": "Dossiers SAV",
            "user": user,
            "role": user.role,
            "message": msg,
            "cases": cases,
            "total": total,
            "page": current_page,
            "total_pages": total_pages,
            "status_filter": status_filter,
            "client_filter": client_filter,
            "assignee_filter": assignee_filter,
            "q_filter": search,
            "sort": sort,
            "clients": ClientRepository(db).active(),
            "assignees": UserRepository(db).all(),
            "statuses": constants.STATUSES,
            "status_labels": constants.STATUS_LABELS,
            "priority_labels": constants.PRIORITY_LABELS,
        },
    )
