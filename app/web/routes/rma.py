"""Routes HTML : dossiers SAV / RMA (web interne, lots S3a, S3b puis S4).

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

Invariant de securite propre au lot S4 :
  - LIEN PUBLIC : le jeton ne sort JAMAIS de la page du dossier (derriere
    ``rma.view``). Ni le journal, ni un message de flash, ni un log ne portent
    sa valeur. Et une etiquette n'est jamais generee sur un jeton revoque : la
    route refuse plutot que de coller un QR mort sur un carton.

Trois invariants de securite propres au lot S3b :
  - ANTI-IDOR : toute sous-ressource (produit, commentaire, piece jointe) est
    chargee AVEC le dossier de l'URL dans le critere. Une ressource d'un autre
    dossier est introuvable (404 / flash), jamais servie.
  - LECTURE BORNEE a l'upload : ``await upload.read(<plafond> + 1)`` — un fichier
    geant n'est jamais charge entierement en memoire ; c'est le cas d'usage S2
    qui refuse ensuite au-dela du plafond (la validation n'est PAS dupliquee ici).
  - COMMENTAIRES INTERNES : le repository ne filtre pas sur ``visibility`` ; un
    utilisateur sans ``rma.view_internal_comments`` ne doit recevoir AUCUN
    commentaire ``internal``, ni dans le contexte ni dans le HTML.

Prefixe ``/sav/dossiers`` : distinct de ``/sav`` (formulaire public d'admission),
qui n'est pas touche. ``/sav/dossiers/nouveau`` est declare AVANT
``/sav/dossiers/{case_id}`` pour ne pas etre capture comme un identifiant.
``/sav/demandes`` (S3b) est un litteral d'un autre segment que ``dossiers`` : il
n'entre en collision ni avec ``/sav`` ni avec ``/sav/dossiers/{case_id}``.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse, Response

from app.application.rma import (
    add_attachment,
    add_comment,
    add_item,
    assign_case,
    cancel_case,
    close_case,
    collect_portal_sav_requests,
    convert_demande_to_case,
    create_case,
    delete_attachment,
    delete_comment,
    diagnose_item,
    receive_item,
    record_label_printed,
    regenerate_public_token,
    remove_item,
    reopen_case,
    revoke_public_token,
    transfer_portal_photos_to_case,
    transition_status,
    update_case,
)
from app.application.rma.portal_intake import (
    portal_photo_content,
    portal_photo_counts,
    portal_photos_for_demande,
)
from app.core.auth import user_has_permission
from app.core.config import get_settings
from app.core.database import get_db
from app.core.dates import app_timezone
from app.core.security import verify_csrf
from app.core.templating import render
from app.domain.labels.documents import rma_label_pdf
from app.domain.models import RmaCase, RmaItem
from app.domain.repositories import AppSettingRepository, ClientRepository, UserRepository
from app.domain.repositories.rma import RmaRepository
from app.domain.repositories.sav import SavRepository
from app.domain.rma import constants
from app.domain.rma.errors import RmaDomainError
from app.domain.rma.state_machine import ALLOWED_TRANSITIONS, is_terminal
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import filter_int, redirect_to

router = APIRouter()

_PER_PAGE = 50

# Vocabulaire de la table LEGACY ``demandes_sav`` (colonne ENUM ``statut``).
# Declare ici, en presentation : cette table n'a pas de module de domaine (elle
# precede la mission SAV) et ces valeurs ne servent qu'a borner le filtre de la
# liste et a l'afficher. La source de verite reste l'ENUM du modele.
_DEMANDE_STATUSES: tuple[str, ...] = ("nouvelle", "en_cours", "terminee", "annulee")
_DEMANDE_STATUS_LABELS: dict[str, str] = {
    "nouvelle": "Nouvelle",
    "en_cours": "En cours",
    "terminee": "Terminée",
    "annulee": "Annulée",
}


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


def _visible_comments(request: Request, db: Session, user, repo: RmaRepository, case_id: int):
    """Commentaires du dossier, PRIVÉS DES INTERNES si l'utilisateur n'y a pas droit.

    INVARIANT DE LA MISSION (brief §4) : ``comments_of`` ne filtre PAS sur la
    visibilité (c'est documenté dans le repository) — le filtrage appartient donc
    à la lecture. Sans ``rma.view_internal_comments``, aucun commentaire
    ``internal`` ne doit entrer dans le contexte de rendu : le masquer seulement
    côté template laisserait la donnée à portée d'un futur partiel HTML.
    """
    comments = repo.comments_of(case_id)
    if user_has_permission(request, db, user, "rma.view_internal_comments"):
        return comments, True
    return (
        [c for c in comments if c.visibility != constants.VISIBILITY_INTERNAL],
        False,
    )


@router.get("/sav/dossiers/{case_id}", name="rma_detail")
async def rma_detail(request: Request, case_id: int, msg: str = "", db: Session = Depends(get_db)):
    """Détail à sections (lecture) : en-tête, produits, commentaires, PJ, journal, actions."""
    user = require_web_user(request, db, permission="rma.view")
    if isinstance(user, RedirectResponse):
        return user

    repo = RmaRepository(db)
    case = repo.find_by_id(case_id)
    if case is None:
        return redirect_to("/sav/dossiers", msg="Dossier introuvable.")

    terminal = is_terminal(case.status)
    allowed = ALLOWED_TRANSITIONS.get(case.status, frozenset())
    comments, can_view_internal = _visible_comments(request, db, user, repo, case.id)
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
            "comments": comments,
            "can_view_internal_comments": can_view_internal,
            # Aperçu SANS binaire (projection dédiée) : un LONGBLOB ne transite
            # jamais par une liste — le contenu n'existe que sur la route de
            # téléchargement.
            "attachments": repo.attachments_preview(case.id),
            # Lien public à jeton (S4) : chaîne VIDE si révoqué. C'est le seul
            # endroit où le jeton s'affiche — derrière ``rma.view``, jamais dans
            # un flash ni dans le journal.
            "public_url": _rma_public_url(db, case),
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
            "visibilities": constants.VISIBILITIES,
            "visibility_labels": constants.VISIBILITY_LABELS,
            "default_visibility": constants.DEFAULT_VISIBILITY,
            "attachment_kinds": constants.ATTACHMENT_KINDS,
            "attachment_kind_labels": constants.ATTACHMENT_KIND_LABELS,
            "default_attachment_kind": constants.ATTACHMENT_KIND_PHOTO,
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


def _load_item(db: Session, case, item_id: object) -> RmaItem | None:
    """Produit du dossier COURANT, ou ``None`` (anti-IDOR).

    L'appartenance au dossier de l'URL est vérifiée systématiquement : un
    ``item_id`` d'un autre dossier est traité comme introuvable, jamais comme
    une cible valide.
    """
    identifier = filter_int(item_id)
    if not identifier:
        return None
    item = db.get(RmaItem, identifier)
    if item is None or item.rma_case_id != case.id:
        return None
    return item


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
    item = _load_item(db, case, item_id)
    if item is None:
        return redirect_to(_detail_path(case_id), msg="Produit introuvable.")
    try:
        remove_item(db, user, case, item)
    except RmaDomainError as exc:
        return redirect_to(_detail_path(case_id), msg=str(exc))
    return redirect_to(_detail_path(case_id), msg="Produit retiré.")


# ===========================================================================
# LOT S3b — réception / diagnostic, commentaires, pièces jointes, conversion.
# Même patron que ci-dessus, sans exception : CSRF puis permission puis cas
# d'usage S2 dans un try/except -> flash. Aucune logique métier ici.
# ===========================================================================


def _parse_local_datetime(raw: object) -> datetime | None:
    """Convertit une saisie ``datetime-local`` / ``date`` en instant UTC, ou ``None``.

    Le navigateur envoie une date-heure SANS fuseau, exprimée dans l'heure locale
    de l'atelier : on l'ancre dans le fuseau applicatif avant de la convertir en
    UTC, comme ``utc_now()`` (stockage UTC partout). Une saisie vide ou
    illisible retourne ``None`` — le cas d'usage retombe alors sur « maintenant »,
    plutôt que de rejeter la réception pour un champ de confort mal saisi.
    """
    value = str(raw or "").strip()
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=app_timezone())
    return parsed.astimezone(timezone.utc)


@router.post("/sav/dossiers/{case_id}/items/{item_id}/receive", name="rma_receive_item")
async def rma_receive_item(
    request: Request, case_id: int, item_id: int, db: Session = Depends(get_db)
):
    """Enregistre la réception d'un produit (cas d'usage ``receive_item``).

    Décision PO D8 : les détails de réception sont portés par le PRODUIT ; le
    passage du DOSSIER en ``RECEIVED`` reste une transition à part.
    """
    loaded = await _load_for_action(request, db, "rma.receive")
    if isinstance(loaded, RedirectResponse):
        return loaded
    form, user, case = loaded
    item = _load_item(db, case, item_id)
    if item is None:
        return redirect_to(_detail_path(case_id), msg="Produit introuvable.")
    try:
        receive_item(
            db,
            user,
            case,
            item,
            received_at=_parse_local_datetime(form.get("received_at")),
            cosmetic_state=str(form.get("cosmetic_state") or "").strip() or None,
            accessories=str(form.get("accessories") or "").strip() or None,
        )
    except RmaDomainError as exc:
        return redirect_to(_detail_path(case_id), msg=str(exc))
    return redirect_to(_detail_path(case_id), msg="Réception enregistrée.")


@router.post("/sav/dossiers/{case_id}/items/{item_id}/diagnose", name="rma_diagnose_item")
async def rma_diagnose_item(
    request: Request, case_id: int, item_id: int, db: Session = Depends(get_db)
):
    """Renseigne diagnostic / intervention d'un produit (cas d'usage ``diagnose_item``)."""
    loaded = await _load_for_action(request, db, "rma.diagnose")
    if isinstance(loaded, RedirectResponse):
        return loaded
    form, user, case = loaded
    item = _load_item(db, case, item_id)
    if item is None:
        return redirect_to(_detail_path(case_id), msg="Produit introuvable.")

    technician = None
    technician_id = filter_int(form.get("technician_user_id"))
    if technician_id:
        technician = UserRepository(db).find_by_id(technician_id)
        if technician is None:
            return redirect_to(_detail_path(case_id), msg="Utilisateur introuvable.")
    try:
        diagnose_item(
            db,
            user,
            case,
            item,
            diagnosis=str(form.get("diagnosis") or "").strip() or None,
            action_taken=str(form.get("action_taken") or "").strip() or None,
            result=str(form.get("result") or "").strip() or None,
            technician=technician,
        )
    except RmaDomainError as exc:
        return redirect_to(_detail_path(case_id), msg=str(exc))
    return redirect_to(_detail_path(case_id), msg="Diagnostic enregistré.")


# --- Commentaires -----------------------------------------------------------


@router.post("/sav/dossiers/{case_id}/comments", name="rma_add_comment")
async def rma_add_comment(request: Request, case_id: int, db: Session = Depends(get_db)):
    """Ajoute un commentaire au dossier (cas d'usage ``add_comment``).

    La visibilité par défaut reste ``internal`` (invariant du domaine : jamais
    public par accident) ; une valeur hors vocabulaire est refusée par le cas
    d'usage (``InvalidRmaValueError`` -> flash). Commenter reste permis sur un
    dossier clos (règle S2) : aucune garde d'éditabilité ici.
    """
    loaded = await _load_for_action(request, db, "rma.add_comments")
    if isinstance(loaded, RedirectResponse):
        return loaded
    form, user, case = loaded
    content = str(form.get("content") or "").strip()
    if not content:
        return redirect_to(_detail_path(case_id), msg="Commentaire vide.")
    try:
        add_comment(
            db,
            user,
            case,
            content=content,
            visibility=str(form.get("visibility") or constants.DEFAULT_VISIBILITY).strip(),
        )
    except RmaDomainError as exc:
        return redirect_to(_detail_path(case_id), msg=str(exc))
    return redirect_to(_detail_path(case_id), msg="Commentaire ajouté.")


@router.post("/sav/dossiers/{case_id}/comments/{comment_id}/delete", name="rma_delete_comment")
async def rma_delete_comment(
    request: Request, case_id: int, comment_id: int, db: Session = Depends(get_db)
):
    """Supprime LOGIQUEMENT un commentaire (cas d'usage ``delete_comment``).

    Deux gardes de lecture s'ajoutent à la permission :
      - le commentaire est chargé AVEC le dossier de l'URL (anti-IDOR) ;
      - un commentaire ``internal`` n'est pas supprimable par un utilisateur qui
        n'a pas le droit de le VOIR (``rma.view_internal_comments``) : sans cela,
        un identifiant forgé permettrait d'effacer un fil qu'on ne peut pas lire.
    """
    loaded = await _load_for_action(request, db, "rma.add_comments")
    if isinstance(loaded, RedirectResponse):
        return loaded
    _form, user, case = loaded
    comment = RmaRepository(db).find_comment(case.id, comment_id)
    if comment is None:
        return redirect_to(_detail_path(case_id), msg="Commentaire introuvable.")
    if comment.visibility == constants.VISIBILITY_INTERNAL and not user_has_permission(
        request, db, user, "rma.view_internal_comments"
    ):
        return redirect_to(_detail_path(case_id), msg="Commentaire introuvable.")
    try:
        delete_comment(db, user, case, comment)
    except RmaDomainError as exc:
        return redirect_to(_detail_path(case_id), msg=str(exc))
    return redirect_to(_detail_path(case_id), msg="Commentaire supprimé.")


# --- Pièces jointes ---------------------------------------------------------

# Caractères conservés dans un nom de fichier servi en en-tête HTTP. Le nom est
# DÉJÀ assaini à l'upload par le cas d'usage S2 ; on le ré-assainit au service
# (défense en profondeur : lignes écrites avant S3b, ou par un autre chemin).
# Le jeu ASCII restreint interdit par construction guillemet, CR/LF et point-
# virgule — aucune injection d'en-tête, aucun encodage RFC 5987 nécessaire.
_FILENAME_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _upload_read_cap() -> int:
    """Borne de lecture d'un upload : le plafond le PLUS HAUT des settings, +1.

    On lit au plus cette quantité (jamais le fichier entier) ; le cas d'usage S2
    applique ensuite le plafond RÉEL selon la nature (photo vs document) et
    refuse proprement. Le ``+1`` garantit qu'un fichier pile au plafond reste
    distinguable d'un fichier trop gros.
    """
    settings = get_settings()
    return max(settings.rma_attachment_max_bytes, settings.rma_document_max_bytes) + 1


def _safe_download_name(filename: object, attachment_id: int) -> str:
    """Nom de fichier sûr pour l'en-tête ``Content-Disposition``."""
    base = str(filename or "").split("/")[-1].split("\\")[-1]
    base = _FILENAME_SAFE_RE.sub("-", base).strip("-")[:200]
    return base or f"piece-jointe-{attachment_id}"


@router.post("/sav/dossiers/{case_id}/attachments", name="rma_add_attachment")
async def rma_add_attachment(request: Request, case_id: int, db: Session = Depends(get_db)):
    """Téléverse une pièce jointe (cas d'usage ``add_attachment``, multipart).

    La route ne valide RIEN du contenu (magic bytes, taille, quota, vocabulaire) :
    tout cela appartient au cas d'usage S2, qui lève ``AttachmentValidationError``
    / ``InvalidRmaValueError`` -> flash. La seule précaution ici est la LECTURE
    BORNÉE (``_upload_read_cap``), pour ne jamais charger un fichier géant en
    mémoire avant de le refuser.
    """
    loaded = await _load_for_action(request, db, "rma.manage_attachments")
    if isinstance(loaded, RedirectResponse):
        return loaded
    form, user, case = loaded

    upload = form.get("file")
    if not getattr(upload, "filename", "") or not hasattr(upload, "read"):
        return redirect_to(_detail_path(case_id), msg="Aucun fichier fourni.")

    # Rattachement facultatif à un produit : l'item doit appartenir AU dossier.
    rma_item_id = None
    if str(form.get("rma_item_id") or "").strip():
        item = _load_item(db, case, form.get("rma_item_id"))
        if item is None:
            return redirect_to(_detail_path(case_id), msg="Produit introuvable.")
        rma_item_id = item.id

    content = await upload.read(_upload_read_cap())
    try:
        add_attachment(
            db,
            user,
            case,
            content=content,
            kind=str(form.get("kind") or constants.ATTACHMENT_KIND_PHOTO).strip(),
            filename=getattr(upload, "filename", "") or None,
            visibility=str(form.get("visibility") or constants.DEFAULT_VISIBILITY).strip(),
            rma_item_id=rma_item_id,
        )
    except RmaDomainError as exc:
        return redirect_to(_detail_path(case_id), msg=str(exc))
    return redirect_to(_detail_path(case_id), msg="Pièce jointe ajoutée.")


@router.get("/sav/dossiers/{case_id}/attachments/{attachment_id}", name="rma_attachment_download")
async def rma_attachment_download(
    request: Request, case_id: int, attachment_id: int, db: Session = Depends(get_db)
):
    """Sert le binaire d'une pièce jointe (interne, authentifié + permission).

    ANTI-IDOR : le dossier de l'URL fait partie du critère de lecture
    (``get_attachment_content``). Une pièce inexistante, supprimée logiquement,
    ou appartenant à un AUTRE dossier renvoie 404 — jamais son contenu, et sans
    révéler laquelle des trois situations s'applique.

    Le ``media_type`` servi est celui STOCKÉ (déduit des magic bytes à l'upload),
    jamais deviné depuis le nom de fichier. ``Content-Disposition: attachment``
    (choix déclaré) : une pièce d'un dossier SAV se télécharge, elle n'a pas à
    être rendue dans l'onglet ; combiné à ``nosniff``, aucun contenu ne peut être
    interprété par le navigateur dans le contexte du site.
    """
    user = require_web_user(request, db, permission="rma.manage_attachments")
    if isinstance(user, RedirectResponse):
        return user
    result = RmaRepository(db).get_attachment_content(case_id, attachment_id)
    if result is None:
        return Response(status_code=404)
    content, content_type, filename = result
    return Response(
        content=content,
        media_type=content_type,
        headers={
            "Content-Disposition": (
                f'attachment; filename="{_safe_download_name(filename, attachment_id)}"'
            ),
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post(
    "/sav/dossiers/{case_id}/attachments/{attachment_id}/delete", name="rma_delete_attachment"
)
async def rma_delete_attachment(
    request: Request, case_id: int, attachment_id: int, db: Session = Depends(get_db)
):
    """Supprime LOGIQUEMENT une pièce jointe (cas d'usage ``delete_attachment``).

    ``find_attachment`` porte la garde anti-IDOR (dossier dans le critère) et
    exclut les pièces déjà supprimées ; le binaire n'est pas chargé (``defer``).
    """
    loaded = await _load_for_action(request, db, "rma.manage_attachments")
    if isinstance(loaded, RedirectResponse):
        return loaded
    _form, user, case = loaded
    attachment = RmaRepository(db).find_attachment(case.id, attachment_id)
    if attachment is None:
        return redirect_to(_detail_path(case_id), msg="Pièce jointe introuvable.")
    try:
        delete_attachment(db, user, case, attachment)
    except RmaDomainError as exc:
        return redirect_to(_detail_path(case_id), msg=str(exc))
    return redirect_to(_detail_path(case_id), msg="Pièce jointe supprimée.")


# --- Demandes publiques ``/sav`` et conversion en dossier (décision PO D2) ---
# ⚠️ ORDRE : ``/sav/demandes`` est un LITTÉRAL sur un segment distinct de
# ``dossiers`` — aucune collision possible ni avec ``/sav`` (formulaire public,
# routeur ``sav``, inclus AVANT celui-ci) ni avec ``/sav/dossiers/{case_id}``.
# Le chemin littéral reste déclaré avant le chemin paramétré du même groupe.


@router.get("/sav/demandes", name="rma_demandes")
async def rma_demandes(
    request: Request,
    statut: str = "",
    page: int = 1,
    msg: str = "",
    db: Session = Depends(get_db),
):
    """Liste paginée des demandes SAV (filtre statut), boîte relevée à l'ouverture.

    Lot S8 — la RELÈVE de la boîte aux lettres portail est déclenchée ICI, à
    l'ouverture de l'écran. Deux déclencheurs coexistent (le second est la boucle
    de fond de ``app/main.py``), pour deux besoins distincts :

    - ICI : l'opérateur qui ouvre sa boîte voit l'état FRAIS, sans attendre le
      prochain passage de la boucle ;
    - la boucle de fond : le COMPTEUR du menu (P-3) reste significatif pour
      quelqu'un qui n'ouvre jamais cet écran.

    Les deux appellent le MÊME cas d'usage idempotent : les déclencher en même
    temps ne duplique rien (verrou de ligne côté portail). Relever une boîte
    n'est PAS créer un dossier — D9 est intact (aucun ``RmaCase`` n'est créé).

    Best-effort : le cas d'usage avale ses propres pannes (portail non configuré
    ou injoignable = état neutre), l'écran s'affiche dans tous les cas.
    """
    user = require_web_user(request, db, permission="rma.view")
    if isinstance(user, RedirectResponse):
        return user

    collect_portal_sav_requests(db)

    statut_filter = statut if statut in _DEMANDE_STATUSES else ""
    repo = SavRepository(db)
    total = repo.count(statut=statut_filter)
    total_pages = max(1, (total + _PER_PAGE - 1) // _PER_PAGE)
    current_page = min(max(int(page or 1), 1), total_pages)
    demandes = repo.list_recent(
        limit=_PER_PAGE, offset=(current_page - 1) * _PER_PAGE, statut=statut_filter
    )
    return render(
        request,
        "rma/demandes.html",
        {
            "title": "Demandes SAV",
            "user": user,
            "role": user.role,
            "message": msg,
            "demandes": demandes,
            "total": total,
            "page": current_page,
            "total_pages": total_pages,
            "statut_filter": statut_filter,
            "statuts": _DEMANDE_STATUSES,
            "statut_labels": _DEMANDE_STATUS_LABELS,
            # Photos jointes par le client (lot S8) : UNE requête portail pour
            # toute la page. Vide si le portail n'est pas configuré.
            "photo_counts": portal_photo_counts([d.id for d in demandes]),
        },
    )


@router.get("/sav/demandes/{demande_id}/convertir", name="rma_demande_convert_form")
async def rma_demande_convert_form(
    request: Request, demande_id: int, msg: str = "", db: Session = Depends(get_db)
):
    """Formulaire de conversion d'une demande en dossier RMA (choix du client).

    Une demande publique ne porte pas de client (juste un nom / e-mail libres) :
    le rattachement est un choix humain, d'où cet écran intermédiaire.
    """
    user = require_web_user(request, db, permission="rma.create")
    if isinstance(user, RedirectResponse):
        return user
    demande = SavRepository(db).get(demande_id)
    if demande is None:
        return redirect_to("/sav/demandes", msg="Demande introuvable.")
    return render(
        request,
        "rma/convertir.html",
        {
            "title": "Convertir une demande SAV",
            "user": user,
            "role": user.role,
            "message": msg,
            "demande": demande,
            "clients": ClientRepository(db).active(),
            "priorities": constants.PRIORITIES,
            "priority_labels": constants.PRIORITY_LABELS,
            "default_priority": constants.DEFAULT_PRIORITY,
            "statut_labels": _DEMANDE_STATUS_LABELS,
            # Lot S8 : les photos jointes par le client, lues DEPUIS LA BASE
            # PORTAIL (elles n'entrent dans la base principale qu'à la
            # conversion, faute de dossier auquel les rattacher avant). L'humain
            # qui décide voit les preuves avant de convertir.
            "portal_photos": portal_photos_for_demande(demande_id),
        },
    )


@router.get(
    "/sav/demandes/{demande_id}/photos/{photo_id}", name="rma_demande_photo"
)
async def rma_demande_photo(
    request: Request, demande_id: int, photo_id: int, db: Session = Depends(get_db)
):
    """Sert une photo jointe par le client, LUE DANS LA BASE PORTAIL (lot S8).

    Ces photos n'entrent dans la base principale qu'à la CONVERSION (aucune table
    de la base principale ne peut porter une pièce jointe de ``demandes_sav``, et
    créer un dossier plus tôt violerait D9) : avant cela, l'unique façon de les
    montrer à l'humain qui décide est de les servir depuis la boîte portail.

    ANTI-IDOR : la demande de l'URL fait partie du critère de lecture — une photo
    d'une AUTRE demande, ou inexistante, renvoie 404 sans distinguer les deux cas.

    Le ``media_type`` servi est celui STOCKÉ (déduit des magic bytes au dépôt),
    jamais deviné depuis le nom de fichier ; le nom est ré-assaini pour l'en-tête
    (défense en profondeur) et ``nosniff`` interdit toute réinterprétation par le
    navigateur. ``inline`` assumé : l'intérêt d'une photo de panne est d'être
    REGARDÉE dans l'écran de décision.
    """
    user = require_web_user(request, db, permission="rma.view")
    if isinstance(user, RedirectResponse):
        return user
    photo = portal_photo_content(demande_id, photo_id)
    if photo is None or not photo.content:
        return Response(status_code=404)
    return Response(
        content=photo.content,
        media_type=photo.content_type,
        headers={
            "Content-Disposition": (
                f'inline; filename="{_safe_download_name(photo.original_filename, photo.id)}"'
            ),
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/sav/demandes/{demande_id}/convertir", name="rma_demande_convert")
async def rma_demande_convert(
    request: Request, demande_id: int, db: Session = Depends(get_db)
):
    """Convertit la demande en dossier RMA (cas d'usage ``convert_demande_to_case``).

    Le cas d'usage est ATOMIQUE (création + produit + bascule de la demande) ;
    la route n'ouvre aucune transaction. Année NON transmise : ``create_case_core``
    la dérive de l'horloge applicative (source unique du reset annuel, D5).
    """
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="rma.create")
    if isinstance(user, RedirectResponse):
        return user

    convert_path = f"/sav/demandes/{demande_id}/convertir"
    client = ClientRepository(db).get(filter_int(form.get("client_id")))
    if client is None:
        return redirect_to(convert_path, msg="Client introuvable.")
    try:
        case = convert_demande_to_case(
            db,
            user,
            demande_id,
            client_id=client.id,
            client_name=client.nom,
            priority=str(form.get("priority") or constants.DEFAULT_PRIORITY).strip(),
        )
    except RmaDomainError as exc:
        # Couvre aussi ``DemandeAlreadyConvertedError`` (garde anti-double-
        # conversion, lot S8) : un double-clic revient sur l'écran avec « déjà
        # convertie en dossier RMA-… », jamais un second dossier, jamais un 500.
        return redirect_to(convert_path, msg=str(exc))

    # Photos du client → pièces jointes du dossier (lot S8). APRÈS la conversion :
    # c'est le premier instant où un dossier existe (D9 interdit d'en créer un
    # avant). Idempotent et best-effort — une photo qui ne passe pas ne défait pas
    # une conversion réussie, elle reste consultable côté demande.
    attached = transfer_portal_photos_to_case(db, user, case, demande_id)
    suffix = f" {attached} photo(s) client attachée(s)." if attached else ""
    return redirect_to(
        _detail_path(case.id),
        msg=f"Demande convertie en dossier {case.rma_number}.{suffix}",
    )


# ===========================================================================
# LOT S4 — étiquette du dossier (planche J8165) et maîtrise du lien public.
#
# Découpage des permissions, ASSUMÉ (cf. brief S4 §3.4) :
#   - ``rma.print_label`` pour IMPRIMER : geste d'atelier, un opérateur peut
#     l'avoir sans pouvoir décider quoi que ce soit sur le dossier ;
#   - ``rma.edit`` pour TOUCHER AU LIEN PUBLIC : couper ou déplacer l'accès
#     client est une décision sur le dossier.
# Une permission dédiée aurait imposé une migration de seed : délibérément
# évité (le registre 0024 suffit, aucune migration dans ce lot).
#
# ⚠️ Le QR porte l'URL DÉFINITIVE ``{base}/r/{jeton}``, dont la page publique
# n'arrive qu'en S5 : jusque-là, scanner l'étiquette donne un 404. C'est un
# choix, pas un oubli — une étiquette est collée sur un carton, elle ne se
# ré-imprime pas quand la page arrive. Recommandation PO : ne pas imprimer
# d'étiquettes de PRODUCTION avant S5.
# ===========================================================================


def _rma_public_url(db: Session, case: RmaCase) -> str:
    """Lien public à **jeton opaque** du dossier, ou chaîne vide s'il est révoqué.

    Calqué sur ``_bundle_public_url`` (logistique) : le domaine public se lit
    dans les réglages (override en base) avec repli sur la configuration —
    JAMAIS d'URL de production en dur dans le dépôt.

    Jeton ``NULL`` (dossier révoqué) → chaîne vide, et surtout PAS un
    ``.../r/`` tronqué : un lien cassé imprimé sur un carton est pire que pas
    de lien du tout. Les appelants traitent la chaîne vide comme « pas de lien ».
    """
    if not case.public_token:
        return ""
    app_settings = get_settings()
    base = (
        AppSettingRepository(db).public_base_url(app_settings.mirror_base_url)
        or app_settings.base_url
    )
    return f"{str(base or '').rstrip('/')}/r/{case.public_token}"


@router.get("/sav/dossiers/{case_id}/label.pdf", name="rma_label")
async def rma_label(
    request: Request, case_id: int, copies: str = "1", db: Session = Depends(get_db)
):
    """Planche d'étiquettes J8165 du dossier (QR vers la page publique S5).

    REFUS EXPLICITE si le lien public est révoqué : ni régénération silencieuse
    (le PO aurait révoqué pour rien), ni PDF au QR vide ou pointant sur un
    ``/r/`` tronqué. On redirige avec un message qui dit quoi faire.

    ``copies`` est borné à [1, 8] (une planche J8165 = 8 étiquettes), comme
    l'étiquette de bundle. La trace ``label.printed`` est écrite par le cas
    d'usage ``record_label_printed`` : aucune transaction ici.
    """
    user = require_web_user(request, db, permission="rma.print_label")
    if isinstance(user, RedirectResponse):
        return user
    case = RmaRepository(db).find_by_id(case_id)
    if case is None:
        return redirect_to("/sav/dossiers", msg="Dossier introuvable.")

    qr_url = _rma_public_url(db, case)
    if not qr_url:
        return redirect_to(
            _detail_path(case_id), msg="Lien public révoqué — régénérez-le avant d'imprimer."
        )

    copies_n = max(1, min(filter_int(copies) or 1, 8))
    serials = [
        item.serial_normalized
        for item in RmaRepository(db).items_of(case.id)
        if item.serial_normalized
    ]
    pdf_bytes = rma_label_pdf(case.rma_number, case.client_name, serials, qr_url, copies=copies_n)
    record_label_printed(db, user, case, copies=copies_n)
    filename = f"sav-{case.rma_number}-J8165.pdf"
    return Response(
        pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/sav/dossiers/{case_id}/token/regenerate", name="rma_token_regenerate")
async def rma_token_regenerate(request: Request, case_id: int, db: Session = Depends(get_db)):
    """Régénère le lien public (cas d'usage ``regenerate_public_token``).

    L'ancienne URL cesse de fonctionner. Le nouveau jeton n'est PAS repris dans
    le message de retour : le lien complet ne s'affiche que sur la page du
    dossier, derrière ``rma.view``.
    """
    loaded = await _load_for_action(request, db, "rma.edit")
    if isinstance(loaded, RedirectResponse):
        return loaded
    _form, user, case = loaded
    try:
        regenerate_public_token(db, user, case)
    except RmaDomainError as exc:
        return redirect_to(_detail_path(case_id), msg=str(exc))
    return redirect_to(
        _detail_path(case_id),
        msg="Lien public régénéré — les étiquettes déjà imprimées ne sont plus valides.",
    )


@router.post("/sav/dossiers/{case_id}/token/revoke", name="rma_token_revoke")
async def rma_token_revoke(request: Request, case_id: int, db: Session = Depends(get_db)):
    """Révoque le lien public (cas d'usage ``revoke_public_token``, idempotent)."""
    loaded = await _load_for_action(request, db, "rma.edit")
    if isinstance(loaded, RedirectResponse):
        return loaded
    _form, user, case = loaded
    try:
        revoke_public_token(db, user, case)
    except RmaDomainError as exc:
        return redirect_to(_detail_path(case_id), msg=str(exc))
    return redirect_to(_detail_path(case_id), msg="Lien public révoqué — aucune URL n'est valide.")
