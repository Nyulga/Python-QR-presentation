"""Cas d'usage : dossiers SAV (création, édition, affectation, transitions).

Couche : application. Module métier : SAV / RMA.
Chaque fonction porte sa transaction (``core/uow.transaction``), valide le
vocabulaire et la machine à états AVANT d'écrire, journalise l'événement adéquat,
et — pour la clôture / l'annulation / la réouverture — branche l'intégration du
statut produit (``product_status``, brief §5). Aucune permission vérifiée ici.

Décision de conception — STATUT INITIAL : un dossier est créé en ``DRAFT`` par
défaut (point d'entrée naturel de la machine à états : ``DRAFT → OPEN``). Cela
laisse assembler le dossier (produits, contact) avant de l'« ouvrir ». La
création accepte ``OPEN`` explicitement (intake déjà qualifié, p.ex. conversion
d'une demande publique) ; aucun autre statut initial n'est permis (on n'entre
jamais au milieu du cycle de vie).
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.application.rma import product_status
from app.application.rma._shared import (
    _UNSET,
    default_year,
    ensure_editable,
    record_event,
)
from app.core.uow import transaction
from app.domain.models import RmaCase, User, utc_now
from app.domain.repositories.rma import RmaRepository
from app.domain.rma.constants import (
    DEFAULT_ORIGIN,
    DEFAULT_PRIORITY,
    EVENT_ASSIGNED,
    EVENT_CASE_CANCELLED,
    EVENT_CASE_CLOSED,
    EVENT_CASE_CREATED,
    EVENT_CASE_REOPENED,
    EVENT_CASE_UPDATED,
    EVENT_PRIORITY_CHANGED,
    EVENT_STATUS_CHANGED,
    ORIGINS,
    PRIORITIES,
    RESOLUTIONS,
    STATUS_CANCELLED,
    STATUS_CLOSED,
    STATUS_DRAFT,
    STATUS_OPEN,
    STATUS_RECEIVED,
)
from app.domain.rma.errors import (
    InvalidRmaValueError,
    ResolutionRequiredError,
)
from app.domain.rma.state_machine import (
    REOPEN_TARGET_STATUS,
    assert_transition,
    is_reopening,
)

# Statuts qu'un dossier peut porter À SA CRÉATION (cf. docstring du module).
_INITIAL_STATUSES = (STATUS_DRAFT, STATUS_OPEN)


def create_case(
    db: Session,
    user: User,
    *,
    client_id: int,
    client_name: str,
    year: int | None = None,
    status: str = STATUS_DRAFT,
    priority: str = DEFAULT_PRIORITY,
    origin: str = DEFAULT_ORIGIN,
    contact: str | None = None,
    description: str | None = None,
    demande_sav_id: int | None = None,
    origin_metadata: dict | None = None,
) -> RmaCase:
    """Crée un dossier SAV (client OBLIGATOIRE, origine interne par défaut).

    ``year`` : file de numérotation ; par défaut l'année courante (UTC). Le
    numéro ``RMA-AAAA-XXXXXX`` et le jeton public sont posés par le repository.
    Émet ``EVENT_CASE_CREATED`` (``origin_metadata`` : contexte d'origine, p.ex.
    la conversion d'une demande publique).
    """
    repo = RmaRepository(db)
    with transaction(db):
        return create_case_core(
            db,
            user,
            repo,
            client_id=client_id,
            client_name=client_name,
            year=year,
            status=status,
            priority=priority,
            origin=origin,
            contact=contact,
            description=description,
            demande_sav_id=demande_sav_id,
            origin_metadata=origin_metadata,
        )


def create_case_core(
    db: Session,
    user: User,
    repo: RmaRepository,
    *,
    client_id: int,
    client_name: str,
    year: int | None = None,
    status: str = STATUS_DRAFT,
    priority: str = DEFAULT_PRIORITY,
    origin: str = DEFAULT_ORIGIN,
    contact: str | None = None,
    description: str | None = None,
    demande_sav_id: int | None = None,
    origin_metadata: dict | None = None,
) -> RmaCase:
    """Cœur de la création d'un dossier, SANS transaction (appelé DANS celle d'un
    cas d'usage : ``create_case`` public, ou ``convert_demande_to_case``).

    Valide le vocabulaire AVANT d'écrire, réserve le numéro + jeton, journalise
    ``EVENT_CASE_CREATED``.
    """
    if not client_id or not str(client_name or "").strip():
        raise InvalidRmaValueError("client", client_id, ())
    if status not in _INITIAL_STATUSES:
        raise InvalidRmaValueError("status", status, _INITIAL_STATUSES)
    if priority not in PRIORITIES:
        raise InvalidRmaValueError("priority", priority, PRIORITIES)
    if origin not in ORIGINS:
        raise InvalidRmaValueError("origin", origin, ORIGINS)

    opened_at = utc_now() if status == STATUS_OPEN else None
    case = repo.create_case(
        year=year if year is not None else default_year(),
        client_id=client_id,
        client_name=str(client_name).strip(),
        status=status,
        priority=priority,
        origin=origin,
        contact=contact,
        description=description,
        opened_at=opened_at,
        demande_sav_id=demande_sav_id,
        created_by_user_id=getattr(user, "id", None),
        created_by_username=getattr(user, "username", None),
    )
    record_event(
        repo,
        case,
        user,
        EVENT_CASE_CREATED,
        description="Dossier créé",
        new_values={"status": status, "priority": priority, "origin": origin},
        event_metadata=origin_metadata,
    )
    return case


def update_case(
    db: Session,
    user: User,
    case: RmaCase,
    *,
    priority: str = _UNSET,
    description: str = _UNSET,
    contact: str = _UNSET,
) -> RmaCase:
    """Édite les champs libres d'un dossier (priorité, description, contact).

    Sentinelle ``_UNSET`` : seuls les champs FOURNIS sont touchés (passer
    ``None`` efface). Un changement de priorité émet ``EVENT_PRIORITY_CHANGED`` ;
    tout autre changement émet ``EVENT_CASE_UPDATED``. Sans changement effectif :
    no-op. Refuse un dossier terminal.
    """
    ensure_editable(case)
    if priority is not _UNSET and priority not in PRIORITIES:
        raise InvalidRmaValueError("priority", priority, PRIORITIES)

    repo = RmaRepository(db)
    with transaction(db):
        priority_change: tuple[str, str] | None = None
        field_changes: dict[str, tuple] = {}
        if priority is not _UNSET and priority != case.priority:
            priority_change = (case.priority, priority)
            case.priority = priority
        if description is not _UNSET and description != case.description:
            field_changes["description"] = (case.description, description)
            case.description = description
        if contact is not _UNSET and contact != case.contact:
            field_changes["contact"] = (case.contact, contact)
            case.contact = contact

        if priority_change is None and not field_changes:
            return case  # rien à faire (commit vide, sans effet)

        case.updated_at = utc_now()
        if priority_change is not None:
            record_event(
                repo,
                case,
                user,
                EVENT_PRIORITY_CHANGED,
                description="Priorité modifiée",
                old_values={"priority": priority_change[0]},
                new_values={"priority": priority_change[1]},
            )
        if field_changes:
            record_event(
                repo,
                case,
                user,
                EVENT_CASE_UPDATED,
                description="Informations modifiées",
                old_values={k: v[0] for k, v in field_changes.items()},
                new_values={k: v[1] for k, v in field_changes.items()},
            )
    return case


def assign_case(db: Session, user: User, case: RmaCase, assignee: User | None) -> RmaCase:
    """Affecte (ou désaffecte, si ``assignee`` est ``None``) le dossier à un agent.

    Émet ``EVENT_ASSIGNED``. Refuse un dossier terminal.
    """
    ensure_editable(case)
    repo = RmaRepository(db)
    with transaction(db):
        old = {
            "assignee_user_id": case.assignee_user_id,
            "assignee_username": case.assignee_username,
        }
        case.assignee_user_id = getattr(assignee, "id", None)
        case.assignee_username = getattr(assignee, "username", None)
        case.updated_at = utc_now()
        record_event(
            repo,
            case,
            user,
            EVENT_ASSIGNED,
            description="Dossier affecté",
            old_values=old,
            new_values={
                "assignee_user_id": case.assignee_user_id,
                "assignee_username": case.assignee_username,
            },
        )
    return case


def transition_status(db: Session, user: User, case: RmaCase, target: str) -> RmaCase:
    """Applique une transition NOMINALE du cycle de vie (hors clôture/annulation/
    réouverture, qui ont leurs cas d'usage dédiés).

    Valide via ``assert_transition`` (lève ``UnknownStatusError`` /
    ``TransitionNotAllowedError`` / ``ResolutionRequiredError``), pose les
    horodatages (``opened_at`` au passage OPEN, ``received_at`` au passage
    RECEIVED — ``closed_at`` est du ressort de ``close_case``), émet
    ``EVENT_STATUS_CHANGED``.
    """
    if target in (STATUS_CLOSED, STATUS_CANCELLED) or is_reopening(case.status, target):
        raise InvalidRmaValueError(
            "target",
            target,
            (),
        )
    assert_transition(case.status, target, has_resolution=bool(case.resolution))

    repo = RmaRepository(db)
    with transaction(db):
        old_status = case.status
        now = utc_now()
        case.status = target
        case.updated_at = now
        if target == STATUS_OPEN and case.opened_at is None:
            case.opened_at = now
        if target == STATUS_RECEIVED and case.received_at is None:
            case.received_at = now
        record_event(
            repo,
            case,
            user,
            EVENT_STATUS_CHANGED,
            description="Statut modifié",
            old_values={"status": old_status},
            new_values={"status": target},
        )
    return case


def close_case(db: Session, user: User, case: RmaCase, *, resolution: str) -> RmaCase:
    """Clôture un dossier : résolution OBLIGATOIRE + restauration produit (§5).

    Émet ``EVENT_CASE_CLOSED``. Pour chaque item à produit résolu, restaure le
    statut antérieur si plus aucun autre dossier actif ne retient la série, sinon
    laisse en ``SAV``. Le tout dans une seule transaction (atomicité).
    """
    if not resolution:
        raise ResolutionRequiredError(case.status, STATUS_CLOSED)
    if resolution not in RESOLUTIONS:
        raise InvalidRmaValueError("resolution", resolution, RESOLUTIONS)
    assert_transition(case.status, STATUS_CLOSED, has_resolution=True)

    repo = RmaRepository(db)
    with transaction(db):
        old_status = case.status
        now = utc_now()
        case.resolution = resolution
        case.status = STATUS_CLOSED
        case.closed_at = now
        case.updated_at = now
        for item in repo.items_of(case.id):
            product_status.restore_or_hold_product(
                db, user, repo, case, item, reason=product_status.REASON_CLOSE
            )
        record_event(
            repo,
            case,
            user,
            EVENT_CASE_CLOSED,
            description="Dossier clôturé",
            old_values={"status": old_status},
            new_values={"status": STATUS_CLOSED, "resolution": resolution},
        )
    return case


def cancel_case(db: Session, user: User, case: RmaCase) -> RmaCase:
    """Annule un dossier depuis tout statut non terminal + restauration produit (§5).

    Émet ``EVENT_CASE_CANCELLED``. Même restauration conditionnelle que la
    clôture (un produit encore retenu par un autre dossier actif reste en
    ``SAV``).
    """
    assert_transition(case.status, STATUS_CANCELLED, has_resolution=True)

    repo = RmaRepository(db)
    with transaction(db):
        old_status = case.status
        now = utc_now()
        case.status = STATUS_CANCELLED
        case.updated_at = now
        for item in repo.items_of(case.id):
            product_status.restore_or_hold_product(
                db, user, repo, case, item, reason=product_status.REASON_CANCEL
            )
        record_event(
            repo,
            case,
            user,
            EVENT_CASE_CANCELLED,
            description="Dossier annulé",
            old_values={"status": old_status},
            new_values={"status": STATUS_CANCELLED},
        )
    return case


def reopen_case(db: Session, user: User, case: RmaCase) -> RmaCase:
    """Rouvre un dossier clôturé (``CLOSED → UNDER_DIAGNOSIS``).

    Efface ``resolution`` et ``closed_at``, repasse les produits concernés en
    ``SAV`` (le dossier redevient actif), émet ``EVENT_CASE_REOPENED``.
    ``previous_product_status`` de chaque item est CONSERVÉ pour la prochaine
    clôture.
    """
    target = REOPEN_TARGET_STATUS
    assert_transition(case.status, target, has_resolution=True)
    # Ceinture + bretelles : seule une réouverture atteint cette cible depuis
    # CLOSED ; garantit qu'on n'efface la résolution que dans ce cas précis.
    if not is_reopening(case.status, target):  # pragma: no cover - garde défensive
        raise InvalidRmaValueError("target", target, ())

    repo = RmaRepository(db)
    with transaction(db):
        old_status = case.status
        old_resolution = case.resolution
        now = utc_now()
        case.status = target
        case.resolution = None
        case.closed_at = None
        case.updated_at = now
        for item in repo.items_of(case.id):
            product_status.re_engage_product(db, user, case, item)
        record_event(
            repo,
            case,
            user,
            EVENT_CASE_REOPENED,
            description="Dossier rouvert",
            old_values={"status": old_status, "resolution": old_resolution},
            new_values={"status": target},
        )
    return case


__all__ = [
    "assign_case",
    "cancel_case",
    "close_case",
    "create_case",
    "create_case_core",
    "reopen_case",
    "transition_status",
    "update_case",
]
