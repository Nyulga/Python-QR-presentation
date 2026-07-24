"""Cas d'usage : produits d'un dossier SAV (ajout, retrait, réception, diagnostic).

Couche : application. Module métier : SAV / RMA.
Chaque fonction porte sa transaction (``core/uow.transaction``) et journalise.
L'ajout et le retrait branchent l'intégration du statut produit (``product_status``,
brief §5). Aucune vérification de permission ici (posée par S3/S6 en amont).
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.application.rma import product_status
from app.application.rma._shared import ensure_editable, record_event
from app.core.security import normalize_serial
from app.core.uow import transaction
from app.domain.models import RmaCase, RmaItem, User, utc_now
from app.domain.repositories.rma import RmaRepository
from app.domain.rma.constants import (
    EVENT_ITEM_ADDED,
    EVENT_ITEM_DIAGNOSED,
    EVENT_ITEM_RECEIVED,
    EVENT_ITEM_REMOVED,
)
from app.domain.rma.errors import DuplicateItemSerialError, ItemIdentifierRequiredError


def add_item_core(
    db: Session,
    user: User,
    case: RmaCase,
    repo: RmaRepository,
    *,
    product_id: int | None = None,
    serial: str | None = None,
    bundle_id: int | None = None,
    declared_fault: str | None = None,
) -> RmaItem:
    """Cœur de l'ajout d'un produit, SANS transaction (appelé DANS celle d'un
    cas d'usage : ``add_item`` public, ou ``convert_demande_to_case`` qui
    compose création + ajout en un seul tout-ou-rien).

    Résolution : ``product_id`` d'abord, sinon la série (normalisée). Si une
    fiche produit vivante est trouvée, l'item porte son id ET sa série
    normalisée ; sinon on ne garde que la série libre saisie (pièce non
    identifiée). Un ``product_id`` fourni mais introuvable est ignoré (pas de FK
    fantôme).

    Contraintes AVANT flush (brief §4) :
      - au moins un identifiant (``product_id`` résolu OU série) →
        ``ItemIdentifierRequiredError`` sinon ;
      - pas de doublon de série dans le dossier → ``DuplicateItemSerialError``
        (plutôt que de laisser remonter l'``IntegrityError`` de l'UNIQUE).

    Refuse un dossier terminal (``CaseNotEditableError``).
    """
    ensure_editable(case)

    serial_hint = normalize_serial(serial) if serial else None
    product = product_status.resolve_product(db, product_id=product_id, serial=serial_hint)
    if product is not None:
        final_product_id = product.id
        serial_normalized = normalize_serial(product.serial)
    else:
        final_product_id = None
        serial_normalized = serial_hint

    if final_product_id is None and not serial_normalized:
        raise ItemIdentifierRequiredError(
            "Un produit doit porter au moins un identifiant (fiche produit ou numéro de série)."
        )
    if serial_normalized and repo.serial_exists_in_case(case.id, serial_normalized):
        raise DuplicateItemSerialError(serial_normalized)

    previous_status = (
        product_status.capture_previous_status(repo, case, product, serial_normalized)
        if product is not None
        else None
    )
    item = repo.add_item(
        case,
        product_id=final_product_id,
        serial_normalized=serial_normalized,
        bundle_id=bundle_id,
        declared_fault=declared_fault,
        previous_product_status=previous_status,
    )
    if product is not None:
        product_status.engage_product(db, user, case, product)
    record_event(
        repo,
        case,
        user,
        EVENT_ITEM_ADDED,
        rma_item_id=item.id,
        description="Produit ajouté",
        new_values={
            "product_id": final_product_id,
            "serial": serial_normalized,
            "previous_product_status": previous_status,
        },
    )
    return item


def add_item(
    db: Session,
    user: User,
    case: RmaCase,
    *,
    product_id: int | None = None,
    serial: str | None = None,
    bundle_id: int | None = None,
    declared_fault: str | None = None,
) -> RmaItem:
    """Ajoute un produit au dossier ; engage son statut en ``SAV`` (§5).

    Voir ``add_item_core`` pour le détail ; cette fonction porte la transaction.
    """
    repo = RmaRepository(db)
    with transaction(db):
        return add_item_core(
            db,
            user,
            case,
            repo,
            product_id=product_id,
            serial=serial,
            bundle_id=bundle_id,
            declared_fault=declared_fault,
        )


def remove_item(db: Session, user: User, case: RmaCase, item: RmaItem) -> None:
    """Retire un produit du dossier ; restauration conditionnelle du statut (§5).

    La restauration (ou le maintien en ``SAV`` si un autre dossier actif retient
    la série) est faite AVANT la suppression physique de l'item, tant que sa
    série et son statut antérieur sont encore lisibles. Refuse un dossier
    terminal.
    """
    ensure_editable(case)
    repo = RmaRepository(db)
    with transaction(db):
        product_status.restore_or_hold_product(
            db, user, repo, case, item, reason=product_status.REASON_REMOVE
        )
        # Événement AVANT suppression : ``rma_item_id`` reste ``None`` (l'item
        # disparaît), les détails partent dans ``old_values`` pour la traçabilité.
        record_event(
            repo,
            case,
            user,
            EVENT_ITEM_REMOVED,
            description="Produit retiré",
            old_values={
                "product_id": item.product_id,
                "serial": item.serial_normalized,
                "previous_product_status": item.previous_product_status,
            },
        )
        repo.remove_item(item)


def receive_item(
    db: Session,
    user: User,
    case: RmaCase,
    item: RmaItem,
    *,
    received_at=None,
    cosmetic_state: str | None = None,
    accessories: str | None = None,
) -> RmaItem:
    """Enregistre la réception d'un produit (décision PO D8 : détails par item).

    Le passage du DOSSIER au statut ``RECEIVED`` reste une transition à part
    (``transition_status``) ; ici on ne renseigne que les détails de l'item :
    date de réception (défaut : maintenant), état esthétique, accessoires.
    """
    ensure_editable(case)
    repo = RmaRepository(db)
    with transaction(db):
        now = utc_now()
        item.received_at = received_at or now
        if cosmetic_state is not None:
            item.cosmetic_state = cosmetic_state
        if accessories is not None:
            item.accessories = accessories
        item.updated_at = now
        record_event(
            repo,
            case,
            user,
            EVENT_ITEM_RECEIVED,
            rma_item_id=item.id,
            description="Produit reçu",
            new_values={
                "received_at": item.received_at,
                "cosmetic_state": cosmetic_state,
                "accessories": accessories,
            },
        )
    return item


def diagnose_item(
    db: Session,
    user: User,
    case: RmaCase,
    item: RmaItem,
    *,
    diagnosis: str | None = None,
    action_taken: str | None = None,
    result: str | None = None,
    technician: User | None = None,
) -> RmaItem:
    """Renseigne le diagnostic / l'intervention d'un produit.

    ``technician`` (facultatif) trace qui a réalisé l'intervention (dénormalisé,
    comme partout : lisible après suppression du compte). Refuse un dossier
    terminal.
    """
    ensure_editable(case)
    repo = RmaRepository(db)
    with transaction(db):
        now = utc_now()
        if diagnosis is not None:
            item.diagnosis = diagnosis
        if action_taken is not None:
            item.action_taken = action_taken
        if result is not None:
            item.result = result
        if technician is not None:
            item.technician_user_id = technician.id
            item.technician_username = technician.username
        item.processed_at = now
        item.updated_at = now
        record_event(
            repo,
            case,
            user,
            EVENT_ITEM_DIAGNOSED,
            rma_item_id=item.id,
            description="Diagnostic renseigné",
            new_values={
                "diagnosis": diagnosis,
                "action_taken": action_taken,
                "result": result,
                "technician_username": getattr(technician, "username", None),
            },
        )
    return item


__all__ = ["add_item", "add_item_core", "diagnose_item", "receive_item", "remove_item"]
