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

from app.application.rma import (
    add_item,
    assign_case,
    cancel_case,
    close_case,
    create_case,
    remove_item,
    reopen_case,
    transition_status,
    update_case,
)
from app.core.database import get_db
from app.core.security import verify_csrf
from app.core.templating import render
from app.domain.models import RmaItem
from app.domain.repositories import ClientRepository, UserRepository
from app.domain.repositories.rma import RmaRepository
from app.domain.rma import constants
from app.domain.rma.errors import RmaDomainError
from app.domain.rma.state_machine import ALLOWED_TRANSITIONS, is_terminal
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import filter_int, redirect_to

router = APIRouter()

_PER_PAGE = 50


def _detail_path(case_id: int) -> str:
    """Cible de retour (PRG 303) vers le détail d'un dossier."""
    return f"/sav/dossiers/{case_id}"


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


# ⚠️ ``/sav/dossiers/nouveau`` DOIT être déclaré AVANT ``/sav/dossiers/{case_id}``
# (sinon « nouveau » serait capturé comme un identifiant — cf. leçon .pdf/{serial}).
@router.get("/sav/dossiers/nouveau", name="rma_create_form")
async def rma_create_form(request: Request, msg: str = "", db: Session = Depends(get_db)):
    """Formulaire de création d'un dossier."""
    user = require_web_user(request, db, permission="rma.create")
    if isinstance(user, RedirectResponse):
        return user
    return render(
        request,
        "rma/create.html",
        {
            "title": "Nouveau dossier SAV",
            "user": user,
            "role": user.role,
            "message": msg,
            "clients": ClientRepository(db).active(),
            "priorities": constants.PRIORITIES,
            "priority_labels": constants.PRIORITY_LABELS,
            "default_priority": constants.DEFAULT_PRIORITY,
            "origins": constants.ORIGINS,
            "origin_labels": constants.ORIGIN_LABELS,
            "default_origin": constants.DEFAULT_ORIGIN,
        },
    )


@router.post("/sav/dossiers/nouveau", name="rma_create")
async def rma_create(request: Request, db: Session = Depends(get_db)):
    """Crée un dossier (client obligatoire) + un produit initial facultatif, PRG."""
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="rma.create")
    if isinstance(user, RedirectResponse):
        return user

    client = ClientRepository(db).get(filter_int(form.get("client_id")))
    if client is None:
        return redirect_to("/sav/dossiers/nouveau", msg="Client introuvable.")

    priority = str(form.get("priority") or constants.DEFAULT_PRIORITY)
    origin = str(form.get("origin") or constants.DEFAULT_ORIGIN)
    description = str(form.get("description") or "").strip() or None
    contact = str(form.get("contact") or "").strip() or None
    # Année NON transmise : ``create_case`` la dérive de l'horloge APPLICATIVE
    # (``default_year`` = ``utc_now().year``), jamais dans le domaine. Source
    # unique du reset annuel du numéro RMA-AAAA-XXXXXX (décision PO D5).
    try:
        case = create_case(
            db,
            user,
            client_id=client.id,
            client_name=client.nom,
            priority=priority,
            origin=origin,
            description=description,
            contact=contact,
        )
    except RmaDomainError as exc:
        return redirect_to("/sav/dossiers/nouveau", msg=str(exc))

    # Produit initial FACULTATIF (un seul champ de saisie ici ; le détail permet
    # d'en ajouter d'autres). Le dossier est déjà créé : un échec d'ajout ne
    # l'annule pas, on redirige vers le détail avec le message d'erreur métier.
    serial = str(form.get("item_serial") or "").strip()
    product_id = filter_int(form.get("item_product_id")) or None
    declared_fault = str(form.get("item_declared_fault") or "").strip() or None
    if serial or product_id:
        try:
            add_item(
                db,
                user,
                case,
                product_id=product_id,
                serial=serial or None,
                declared_fault=declared_fault,
            )
        except RmaDomainError as exc:
            return redirect_to(
                _detail_path(case.id), msg=f"Dossier créé, produit non ajouté : {exc}"
            )
    return redirect_to(_detail_path(case.id), msg=f"Dossier {case.rma_number} créé.")


def _nominal_targets(status: str) -> list[str]:
    """Cibles proposées au select de transition : les transitions NOMINALES
    seulement (la clôture, l'annulation et la réouverture ont leurs actions
    dédiées — ``transition_status`` les refuse)."""
    return sorted(
        target
        for target in ALLOWED_TRANSITIONS.get(status, frozenset())
        if target not in (constants.STATUS_CLOSED, constants.STATUS_CANCELLED)
    )


@router.get("/sav/dossiers/{case_id}", name="rma_detail")
async def rma_detail(request: Request, case_id: int, msg: str = "", db: Session = Depends(get_db)):
    """Détail à sections (lecture) : en-tête, produits, journal, actions."""
    user = require_web_user(request, db, permission="rma.view")
    if isinstance(user, RedirectResponse):
        return user

    repo = RmaRepository(db)
    case = repo.find_by_id(case_id)
    if case is None:
        return redirect_to("/sav/dossiers", msg="Dossier introuvable.")

    terminal = is_terminal(case.status)
    allowed = ALLOWED_TRANSITIONS.get(case.status, frozenset())
    return render(
        request,
        "rma/detail.html",
        {
            "title": case.rma_number,
            "user": user,
            "role": user.role,
            "message": msg,
            "case": case,
            "items": repo.items_of(case.id),
            "events": repo.events_of(case.id),
            "terminal": terminal,
            # Actions possibles selon la machine à états (miroir des cas d'usage :
            # l'UI ne propose que ce que le serveur accepterait).
            "nominal_targets": _nominal_targets(case.status),
            "can_close": constants.STATUS_CLOSED in allowed,
            "can_reopen": case.status == constants.STATUS_CLOSED,
            # Vocabulaire des selects / de l'affichage.
            "assignees": UserRepository(db).all(),
            "priorities": constants.PRIORITIES,
            "resolutions": constants.RESOLUTIONS,
            "status_labels": constants.STATUS_LABELS,
            "priority_labels": constants.PRIORITY_LABELS,
            "origin_labels": constants.ORIGIN_LABELS,
            "resolution_labels": constants.RESOLUTION_LABELS,
            "event_labels": constants.EVENT_LABELS,
        },
    )


# ---------------------------------------------------------------------------
# Actions de cycle de vie (POST) — patron OBLIGATOIRE identique partout :
#   1) verify_csrf EN PREMIER ; 2) require_web_user(permission) ;
#   3) charger le dossier (introuvable -> flash) ;
#   4) cas d'usage S2 dans un try/except RmaDomainError -> flash (PRG 303).
# Aucune de ces routes n'ouvre de transaction ni ne commit (les cas d'usage le
# font) : garde-fou ``test_architecture_garde_fous`` (zéro commit en présentation).
# ---------------------------------------------------------------------------
async def _load_for_action(request, db, permission):
    """Facteur commun : CSRF + permission + chargement du dossier.

    Retourne ``(form, user, case)`` en cas de succès, ou une ``RedirectResponse``
    (non connecté, ou dossier introuvable) à renvoyer telle quelle. La 403 de
    permission et la 419 de CSRF sont levées comme exceptions (gérées par les
    handlers de ``app.main``).
    """
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission=permission)
    if isinstance(user, RedirectResponse):
        return user
    case = RmaRepository(db).find_by_id(request.path_params["case_id"])
    if case is None:
        return redirect_to("/sav/dossiers", msg="Dossier introuvable.")
    return form, user, case


@router.post("/sav/dossiers/{case_id}/edit", name="rma_edit")
async def rma_edit(request: Request, case_id: int, db: Session = Depends(get_db)):
    """Édite priorité / description / contact (cas d'usage ``update_case``)."""
    loaded = await _load_for_action(request, db, "rma.edit")
    if isinstance(loaded, RedirectResponse):
        return loaded
    form, user, case = loaded
    try:
        update_case(
            db,
            user,
            case,
            priority=str(form.get("priority") or "").strip(),
            contact=str(form.get("contact") or "").strip() or None,
            description=str(form.get("description") or "").strip() or None,
        )
    except RmaDomainError as exc:
        return redirect_to(_detail_path(case_id), msg=str(exc))
    return redirect_to(_detail_path(case_id), msg="Dossier mis à jour.")


@router.post("/sav/dossiers/{case_id}/assign", name="rma_assign")
async def rma_assign(request: Request, case_id: int, db: Session = Depends(get_db)):
    """Affecte (ou désaffecte) le dossier (cas d'usage ``assign_case``)."""
    loaded = await _load_for_action(request, db, "rma.assign")
    if isinstance(loaded, RedirectResponse):
        return loaded
    form, user, case = loaded
    assignee_id = filter_int(form.get("assignee_user_id"))
    assignee = UserRepository(db).find_by_id(assignee_id) if assignee_id else None
    if assignee_id and assignee is None:
        return redirect_to(_detail_path(case_id), msg="Utilisateur introuvable.")
    try:
        assign_case(db, user, case, assignee)
    except RmaDomainError as exc:
        return redirect_to(_detail_path(case_id), msg=str(exc))
    msg = f"Dossier affecté à {assignee.username}." if assignee else "Affectation retirée."
    return redirect_to(_detail_path(case_id), msg=msg)


@router.post("/sav/dossiers/{case_id}/transition", name="rma_transition")
async def rma_transition(request: Request, case_id: int, db: Session = Depends(get_db)):
    """Applique une transition NOMINALE (cas d'usage ``transition_status``)."""
    loaded = await _load_for_action(request, db, "rma.transition")
    if isinstance(loaded, RedirectResponse):
        return loaded
    form, user, case = loaded
    try:
        transition_status(db, user, case, str(form.get("target") or ""))
    except RmaDomainError as exc:
        return redirect_to(_detail_path(case_id), msg=str(exc))
    return redirect_to(_detail_path(case_id), msg="Statut mis à jour.")


@router.post("/sav/dossiers/{case_id}/close", name="rma_close")
async def rma_close(request: Request, case_id: int, db: Session = Depends(get_db)):
    """Clôture le dossier — résolution obligatoire (cas d'usage ``close_case``)."""
    loaded = await _load_for_action(request, db, "rma.close")
    if isinstance(loaded, RedirectResponse):
        return loaded
    form, user, case = loaded
    try:
        close_case(db, user, case, resolution=str(form.get("resolution") or ""))
    except RmaDomainError as exc:
        return redirect_to(_detail_path(case_id), msg=str(exc))
    return redirect_to(_detail_path(case_id), msg="Dossier clôturé.")


@router.post("/sav/dossiers/{case_id}/cancel", name="rma_cancel")
async def rma_cancel(request: Request, case_id: int, db: Session = Depends(get_db)):
    """Annule le dossier (cas d'usage ``cancel_case``)."""
    loaded = await _load_for_action(request, db, "rma.cancel")
    if isinstance(loaded, RedirectResponse):
        return loaded
    _form, user, case = loaded
    try:
        cancel_case(db, user, case)
    except RmaDomainError as exc:
        return redirect_to(_detail_path(case_id), msg=str(exc))
    return redirect_to(_detail_path(case_id), msg="Dossier annulé.")


@router.post("/sav/dossiers/{case_id}/reopen", name="rma_reopen")
async def rma_reopen(request: Request, case_id: int, db: Session = Depends(get_db)):
    """Rouvre un dossier clôturé (cas d'usage ``reopen_case``)."""
    loaded = await _load_for_action(request, db, "rma.reopen")
    if isinstance(loaded, RedirectResponse):
        return loaded
    _form, user, case = loaded
    try:
        reopen_case(db, user, case)
    except RmaDomainError as exc:
        return redirect_to(_detail_path(case_id), msg=str(exc))
    return redirect_to(_detail_path(case_id), msg="Dossier rouvert.")


@router.post("/sav/dossiers/{case_id}/items", name="rma_add_item")
async def rma_add_item(request: Request, case_id: int, db: Session = Depends(get_db)):
    """Ajoute un produit au dossier (cas d'usage ``add_item`` : passage en SAV)."""
    loaded = await _load_for_action(request, db, "rma.edit")
    if isinstance(loaded, RedirectResponse):
        return loaded
    form, user, case = loaded
    try:
        add_item(
            db,
            user,
            case,
            product_id=filter_int(form.get("product_id")) or None,
            serial=str(form.get("serial") or "").strip() or None,
            declared_fault=str(form.get("declared_fault") or "").strip() or None,
        )
    except RmaDomainError as exc:
        return redirect_to(_detail_path(case_id), msg=str(exc))
    return redirect_to(_detail_path(case_id), msg="Produit ajouté.")


@router.post("/sav/dossiers/{case_id}/items/{item_id}/remove", name="rma_remove_item")
async def rma_remove_item(
    request: Request, case_id: int, item_id: int, db: Session = Depends(get_db)
):
    """Retire un produit du dossier (cas d'usage ``remove_item`` : restauration)."""
    loaded = await _load_for_action(request, db, "rma.edit")
    if isinstance(loaded, RedirectResponse):
        return loaded
    _form, user, case = loaded
    item = db.get(RmaItem, item_id)
    if item is None or item.rma_case_id != case.id:
        return redirect_to(_detail_path(case_id), msg="Produit introuvable.")
    try:
        remove_item(db, user, case, item)
    except RmaDomainError as exc:
        return redirect_to(_detail_path(case_id), msg=str(exc))
    return redirect_to(_detail_path(case_id), msg="Produit retiré.")
