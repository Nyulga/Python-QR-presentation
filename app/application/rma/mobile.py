"""Cas d'usage RMA composables pour le contrat mobile S6.

Couche : application. Ces opérations sont les callbacks transactionnels de
``execute_idempotent`` : elles ne committent pas elles-mêmes, afin que
l'écriture métier et la preuve d'idempotence soient validées ensemble.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.application.rma.cases import create_case_core
from app.application.rma.items import add_item_core
from app.domain.models import RmaCase, RmaItem, User
from app.domain.repositories.rma import RmaRepository
from app.domain.rma.constants import DEFAULT_PRIORITY, ORIGIN_MOBILE_APP, STATUS_OPEN


def create_mobile_case_with_item(
    db: Session,
    user: User,
    *,
    client_id: int,
    client_name: str,
    product_id: int | None = None,
    serial: str | None = None,
    priority: str = DEFAULT_PRIORITY,
    contact: str | None = None,
    description: str | None = None,
    declared_fault: str | None = None,
) -> tuple[RmaCase, RmaItem]:
    """Crée un dossier ouvert et son premier produit, sans commit autonome."""
    repo = RmaRepository(db)
    case = create_case_core(
        db,
        user,
        repo,
        client_id=client_id,
        client_name=client_name,
        status=STATUS_OPEN,
        priority=priority,
        origin=ORIGIN_MOBILE_APP,
        contact=contact,
        description=description,
        origin_metadata={"channel": "mobile"},
    )
    item = add_item_core(
        db,
        user,
        case,
        repo,
        product_id=product_id,
        serial=serial,
        declared_fault=declared_fault,
    )
    return case, item


def add_mobile_item(
    db: Session,
    user: User,
    case: RmaCase,
    *,
    product_id: int | None = None,
    serial: str | None = None,
    declared_fault: str | None = None,
) -> RmaItem:
    """Ajoute un produit sans commit autonome (callback d'idempotence)."""
    return add_item_core(
        db,
        user,
        case,
        RmaRepository(db),
        product_id=product_id,
        serial=serial,
        declared_fault=declared_fault,
    )


__all__ = ["add_mobile_item", "create_mobile_case_with_item"]
