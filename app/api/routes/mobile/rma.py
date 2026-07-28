"""Contrat API mobile du module SAV / RMA (lot S6).

Couche présentation uniquement : CSRF, permissions, parsing et sérialisation
HTTP. Les écritures métier restent dans ``app.application.rma`` ; les deux
créations idempotentes sont transactionnées par ``execute_idempotent``.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.application.idempotence import execute_idempotent
from app.application.rma import (
    add_attachment,
    add_mobile_item,
    create_mobile_case_with_item,
    receive_item,
)
from app.core.auth import require_api_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.dates import app_timezone
from app.core.security import ApiError, csrf_token, verify_api_csrf
from app.domain.models import RmaAttachment, RmaCase, RmaItem
from app.domain.repositories import ClientRepository
from app.domain.repositories.rma import RmaRepository
from app.domain.rma.constants import (
    ATTACHMENT_KIND_PHOTO,
    DEFAULT_PRIORITY,
    PRIORITY_LABELS,
    STATUS_LABELS,
    VISIBILITY_INTERNAL,
)
from app.domain.rma.errors import (
    CaseNotEditableError,
    DuplicateItemSerialError,
    RmaDomainError,
)
from app.api.routes.request_parsing import request_data

router = APIRouter()
_DEFAULT_PAGE_SIZE = 20
_MAX_PAGE_SIZE = 50


def _optional_text(value: object) -> str | None:
    clean = str(value or "").strip()
    return clean or None


def _integer(value: object, field: str, *, required: bool = False) -> int | None:
    clean = str(value or "").strip()
    if not clean and not required:
        return None
    try:
        parsed = int(clean)
    except (TypeError, ValueError):
        raise ApiError(400, f"Champ {field} invalide.") from None
    if parsed <= 0:
        raise ApiError(400, f"Champ {field} invalide.")
    return parsed


def _received_at(value: object) -> datetime | None:
    clean = str(value or "").strip()
    if not clean:
        return None
    try:
        parsed = datetime.fromisoformat(clean.replace("Z", "+00:00"))
    except ValueError:
        raise ApiError(400, "Date de réception invalide.") from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=app_timezone())
    return parsed.astimezone(timezone.utc)


def _case_payload(case: RmaCase) -> dict[str, Any]:
    return {
        "id": case.id,
        "rma_number": case.rma_number,
        "status": case.status,
        "status_label": STATUS_LABELS.get(case.status, case.status),
        "priority": case.priority,
        "priority_label": PRIORITY_LABELS.get(case.priority, case.priority),
        "client_id": case.client_id,
        "client_name": case.client_name,
        "contact": case.contact,
        "description": case.description,
        "opened_at": case.opened_at.isoformat() if case.opened_at else None,
        "updated_at": case.updated_at.isoformat() if case.updated_at else None,
    }


def _item_payload(item: RmaItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "case_id": item.rma_case_id,
        "product_id": item.product_id,
        "serial": item.serial_normalized,
        "declared_fault": item.declared_fault,
        "received_at": item.received_at.isoformat() if item.received_at else None,
        "cosmetic_state": item.cosmetic_state,
        "accessories": item.accessories,
    }


def _attachment_payload(attachment: RmaAttachment) -> dict[str, Any]:
    return {
        "id": attachment.id,
        "case_id": attachment.rma_case_id,
        "item_id": attachment.rma_item_id,
        "kind": attachment.kind,
        "content_type": attachment.content_type,
        "filename": attachment.filename,
        "size_bytes": attachment.size_bytes,
    }


def _case_or_404(repo: RmaRepository, case_id: int) -> RmaCase:
    case = repo.find_by_id(case_id)
    if case is None:
        raise ApiError(404, "Dossier SAV introuvable.")
    return case


def _raise_domain_error(exc: RmaDomainError) -> None:
    status = 409 if isinstance(exc, (DuplicateItemSerialError, CaseNotEditableError)) else 400
    raise ApiError(status, str(exc)) from None


def _idempotent_response(outcome) -> Response:
    return Response(
        content=outcome.body,
        status_code=outcome.status_code,
        media_type="application/json",
        headers={"X-Idempotent-Replayed": "true" if outcome.replayed else "false"},
    )


@router.get("/mobile/rma/cases", name="api_mobile_rma_cases")
async def mobile_rma_cases(
    request: Request,
    db: Session = Depends(get_db),
    limit: int = _DEFAULT_PAGE_SIZE,
    offset: int = 0,
):
    """Liste courte et paginée des dossiers non terminaux."""
    require_api_user(request, db, permission="rma.view")
    page_size = max(1, min(int(limit or _DEFAULT_PAGE_SIZE), _MAX_PAGE_SIZE))
    page_offset = max(0, int(offset or 0))
    repo = RmaRepository(db)
    total = repo.count(active_only=True)
    cases = repo.list_recent(page_size, page_offset, active_only=True)
    return {
        "status": "ok",
        "cases": [_case_payload(case) for case in cases],
        "pagination": {
            "limit": page_size,
            "offset": page_offset,
            "total": total,
            "has_more": page_offset + len(cases) < total,
        },
        "csrf_token": csrf_token(request),
    }


@router.get("/mobile/rma/cases/{case_id}", name="api_mobile_rma_case_detail")
async def mobile_rma_case_detail(
    case_id: int, request: Request, db: Session = Depends(get_db)
):
    """Détail nécessaire au parcours J8165 : dossier et produits réceptionnables."""
    require_api_user(request, db, permission="rma.view")
    repo = RmaRepository(db)
    case = _case_or_404(repo, case_id)
    return {
        "status": "ok",
        "case": _case_payload(case),
        "items": [_item_payload(item) for item in repo.items_of(case.id)],
        "csrf_token": csrf_token(request),
    }


@router.post("/mobile/rma/cases", name="api_mobile_rma_case_create")
async def mobile_rma_case_create(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_api_user(request, db, permission="rma.create")

    client_id = _integer(data.get("client_id"), "client_id", required=True)
    product_id = _integer(data.get("product_id"), "product_id")
    serial = _optional_text(data.get("serial"))
    priority = str(data.get("priority") or DEFAULT_PRIORITY).strip()
    contact = _optional_text(data.get("contact"))
    description = _optional_text(data.get("description"))
    declared_fault = _optional_text(data.get("declared_fault"))

    def operation():
        client = ClientRepository(db).get(client_id)
        if client is None or not client.actif:
            raise ApiError(404, "Client introuvable.")
        case, item = create_mobile_case_with_item(
            db,
            user,
            client_id=client_id,
            client_name=client.nom,
            product_id=product_id,
            serial=serial,
            priority=priority,
            contact=contact,
            description=description,
            declared_fault=declared_fault,
        )
        return 201, {
            "status": "ok",
            "case": _case_payload(case),
            "item": _item_payload(item),
        }

    try:
        outcome = execute_idempotent(
            db,
            user=user,
            endpoint="mobile.rma.cases.create",
            idempotency_key=request.headers.get("Idempotency-Key"),
            request_payload={
                "client_id": client_id,
                "product_id": product_id,
                "serial": serial,
                "priority": priority,
                "contact": contact,
                "description": description,
                "declared_fault": declared_fault,
            },
            operation=operation,
        )
    except RmaDomainError as exc:
        _raise_domain_error(exc)
    return _idempotent_response(outcome)


@router.post("/mobile/rma/cases/{case_id}/items", name="api_mobile_rma_item_add")
async def mobile_rma_item_add(
    case_id: int, request: Request, db: Session = Depends(get_db)
):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_api_user(request, db, permission="rma.edit")
    case = _case_or_404(RmaRepository(db), case_id)
    product_id = _integer(data.get("product_id"), "product_id")
    serial = _optional_text(data.get("serial"))
    declared_fault = _optional_text(data.get("declared_fault"))

    def operation():
        item = add_mobile_item(
            db,
            user,
            case,
            product_id=product_id,
            serial=serial,
            declared_fault=declared_fault,
        )
        return 201, {
            "status": "ok",
            "case": _case_payload(case),
            "item": _item_payload(item),
        }

    try:
        outcome = execute_idempotent(
            db,
            user=user,
            endpoint=f"mobile.rma.cases.{case_id}.items.create",
            idempotency_key=request.headers.get("Idempotency-Key"),
            request_payload={
                "case_id": case_id,
                "product_id": product_id,
                "serial": serial,
                "declared_fault": declared_fault,
            },
            operation=operation,
        )
    except RmaDomainError as exc:
        _raise_domain_error(exc)
    return _idempotent_response(outcome)


@router.post(
    "/mobile/rma/cases/{case_id}/items/{item_id}/receive",
    name="api_mobile_rma_item_receive",
)
async def mobile_rma_item_receive(
    case_id: int, item_id: int, request: Request, db: Session = Depends(get_db)
):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_api_user(request, db, permission="rma.receive")
    repo = RmaRepository(db)
    case = _case_or_404(repo, case_id)
    item = repo.find_item(case.id, item_id)
    if item is None:
        raise ApiError(404, "Produit SAV introuvable.")
    try:
        received = receive_item(
            db,
            user,
            case,
            item,
            received_at=_received_at(data.get("received_at")),
            cosmetic_state=_optional_text(data.get("cosmetic_state")),
            accessories=_optional_text(data.get("accessories")),
        )
    except RmaDomainError as exc:
        _raise_domain_error(exc)
    return {
        "status": "ok",
        "case": _case_payload(case),
        "item": _item_payload(received),
        "csrf_token": csrf_token(request),
    }


@router.post(
    "/mobile/rma/cases/{case_id}/attachments",
    name="api_mobile_rma_attachment_add",
)
async def mobile_rma_attachment_add(
    case_id: int, request: Request, db: Session = Depends(get_db)
):
    form = await request.form()
    verify_api_csrf(request, form)
    user = require_api_user(request, db, permission="rma.manage_attachments")
    repo = RmaRepository(db)
    case = _case_or_404(repo, case_id)

    upload = form.get("photo")
    if not getattr(upload, "filename", "") or not hasattr(upload, "read"):
        raise ApiError(400, "Aucune photo fournie.")
    rma_item_id = _integer(form.get("rma_item_id"), "rma_item_id")
    if rma_item_id is not None and repo.find_item(case.id, rma_item_id) is None:
        raise ApiError(404, "Produit SAV introuvable.")

    content = await upload.read(get_settings().rma_attachment_max_bytes + 1)
    try:
        attachment = add_attachment(
            db,
            user,
            case,
            content=content,
            kind=ATTACHMENT_KIND_PHOTO,
            filename=getattr(upload, "filename", "") or None,
            visibility=VISIBILITY_INTERNAL,
            rma_item_id=rma_item_id,
        )
    except RmaDomainError as exc:
        _raise_domain_error(exc)
    return {
        "status": "ok",
        "attachment": _attachment_payload(attachment),
        "csrf_token": csrf_token(request),
    }
