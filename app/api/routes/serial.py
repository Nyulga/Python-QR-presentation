"""API JSON : generation et gestion des numeros de serie."""

from __future__ import annotations

import io
from html import escape
from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.auth import require_api_user, role_has_permission
from app.core.config import get_settings
from app.core.database import get_db
from app.core.dates import format_local_datetime
from app.core.security import (
    ApiError,
    csrf_token,
    safe_csv_cell,
    verify_api_csrf,
)
from app.domain.constants import (
    UNASSIGNED_PRODUCT,
    UNASSIGNED_STATUS,
)
from app.domain.models import User
from app.domain.repositories import (
    AppSettingRepository,
    CategoryRepository,
    ProductRepository,
    SerialGenerationRepository,
)
from app.domain.services import build_public_token_url

from app.application.serials import (
    executer_action_serials_mobile,
    generer_numeros_serie_mobile,
    tracer_export_serials,
)
from app.api.routes.mobile_payloads import mobile_base_payload
from app.api.routes.request_parsing import request_data

router = APIRouter()
settings = get_settings()

DEFAULT_SERIAL_QUANTITY = 189


def _serial_url(serial: str, db: Session) -> str:
    """Lien QR public d'un numéro de série, à **jeton opaque** (LOT 4).

    Le numéro de série n'apparaît plus dans l'URL : on résout le jeton du produit
    et on construit ``/p/{public_token}``. Jeton absent → lien vide.
    """
    settings_repo = AppSettingRepository(db)
    token = ProductRepository(db).public_tokens_for([serial]).get(serial, "")
    return build_public_token_url(
        token,
        settings.base_url,
        settings_repo.qr_url_template(),
        mirror_base_url=settings_repo.public_base_url(settings.mirror_base_url),
    )


def _xls_cell(value: object) -> str:
    return escape(safe_csv_cell(value), quote=True)


def _xls_table(headers: list[str], data_rows: list[list[object]]) -> str:
    buffer = io.StringIO()
    buffer.write(
        "\ufeff"
        '<html><head><meta charset="utf-8">'
        "<style>table{border-collapse:collapse}td,th{border:1px solid #999;padding:4px}</style>"
        "</head><body><table>"
    )
    buffer.write("<thead><tr>")
    for header in headers:
        buffer.write(f"<th>{_xls_cell(header)}</th>")
    buffer.write("</tr></thead><tbody>")
    for row in data_rows:
        buffer.write("<tr>")
        for value in row:
            buffer.write(f"<td>{_xls_cell(value)}</td>")
        buffer.write("</tr>")
    buffer.write("</tbody></table></body></html>")
    return buffer.getvalue()


def _mobile_xls(
    filename: str,
    rows: list[dict[str, Any]],
    db: Session,
    last_only: bool = False,
) -> dict[str, str]:
    data_rows: list[list[object]] = []
    if last_only:
        headers = ["Serial", "Produit", "Statut", "Lien QR"]
        for row in rows:
            serial = str(row.get("serial", ""))
            data_rows.append(
                [
                    serial,
                    row.get("produit", ""),
                    row.get("statut", ""),
                    _serial_url(serial, db),
                ]
            )
    else:
        headers = [
            "Serial",
            "Produit",
            "Statut",
            "Client",
            "Date fabrication",
            "Commentaire",
            "Mis a jour par",
            "Cree le",
            "Mis a jour le",
            "Supprime le",
            "Lien QR",
        ]
        for row in rows:
            serial = str(row.get("serial", ""))
            data_rows.append(
                [
                    serial,
                    row.get("produit", ""),
                    row.get("statut", ""),
                    row.get("client", ""),
                    row.get("date_fab", ""),
                    row.get("commentaire", ""),
                    row.get("updated_by", ""),
                    format_local_datetime(row.get("created_at", "")),
                    format_local_datetime(row.get("updated_at", "")),
                    format_local_datetime(row.get("deleted_at", "")),
                    _serial_url(serial, db),
                ]
            )
    xls_text = _xls_table(headers, data_rows)
    return {"filename": filename, "xls": xls_text, "csv": xls_text}


def _serial_generation_xls(db: Session, user: User, generation_id: int) -> dict[str, str]:
    generations = SerialGenerationRepository(db)
    generation = generations.find_for_export(
        generation_id, user, can_export_any=role_has_permission(db, user.role, "series.generer")
    )
    if generation is None:
        raise ApiError(404, "Generation introuvable.")

    data_rows: list[list[object]] = []
    for row in generations.items(generation.id):
        data_rows.append(
            [
                row.serial,
                _serial_url(row.serial, db),
                generation.id,
                format_local_datetime(generation.created_at),
                generation.created_by_username,
                generation.prefix,
            ]
        )

    # Trace d'audit de l'export + transaction déléguées au cas d'usage (le rendu du
    # fichier XLS reste ici, en présentation).
    tracer_export_serials(db, user, generation, len(data_rows))
    xls_text = _xls_table(
        ["serial", "qr_url", "generation_id", "generated_at", "generated_by", "prefix"],
        data_rows,
    )
    return {
        "filename": f"innled-qr-serials-generation-{generation.id}.xls",
        "xls": xls_text,
        "csv": xls_text,
    }


@router.get("/mobile/serials/generate", name="api_mobile_serials_generate")
async def mobile_serials_generate(
    request: Request,
    prefixe: str = "",
    largeur: int = 7,
    db: Session = Depends(get_db),
):
    user = require_api_user(request, db, permission="series.generer")
    separator = ""
    width = max(int(largeur or 7), 1)
    products = ProductRepository(db)
    last_generation = SerialGenerationRepository(db).last_for_user(user)
    payload = mobile_base_payload(request, user, CategoryRepository(db))
    payload.update(
        {
            "prefix": "",
            "separator": separator,
            "width": width,
            "next_number_raw": "",
            "next_serial_preview": last_generation.last_serial if last_generation else "",
            "default_quantity": 0,
            "quantity_placeholder": DEFAULT_SERIAL_QUANTITY,
            "last_generation_id": last_generation.id if last_generation else None,
            "last_count": last_generation.quantity if last_generation else 0,
            "total_actifs": products.count_active(),
            "total_corbeille": products.count_trash(),
        }
    )
    return payload


@router.post("/mobile/serials/generate", name="api_mobile_serials_generate_store")
async def mobile_serials_generate_store(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_api_user(request, db, permission="series.generer")

    serials, errors, generation_id = generer_numeros_serie_mobile(db, user, data)
    # Lignes affichées (avec lien QR à jeton opaque) construites en présentation ;
    # non vides seulement en cas de succès (``serials`` vide si erreurs).
    result = [
        {
            "serial": serial,
            "produit": UNASSIGNED_PRODUCT,
            "statut": UNASSIGNED_STATUS,
            "url": _serial_url(serial, db),
        }
        for serial in serials
    ]
    return {
        "csrf_token": csrf_token(request),
        "message": f"{len(result)} numero(s) genere(s).",
        "errors": errors,
        "result": result,
        "generation_id": generation_id,
    }


@router.get("/mobile/serials/manage", name="api_mobile_serials_manage")
async def mobile_serials_manage(request: Request, db: Session = Depends(get_db)):
    user = require_api_user(request, db, permission="series.generer")
    products = ProductRepository(db)
    payload = mobile_base_payload(request, user, CategoryRepository(db))
    payload.update(
        {
            "total_actifs": products.count_active(),
            "total_corbeille": products.count_trash(),
            "trash_rows": products.trash_list(),
        }
    )
    return payload


@router.post("/mobile/serials/action", name="api_mobile_serials_action")
async def mobile_serials_action(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_api_user(request, db, permission="series.generer")
    # Dispatch de l'action + transaction portés par le cas d'usage ; la route
    # recharge ensuite le contexte « Gérer » et attache le message.
    message = executer_action_serials_mobile(db, user, data)
    payload = await mobile_serials_manage(request, db=db)
    payload["message"] = message
    payload["csrf_token"] = csrf_token(request)
    return payload


@router.get("/mobile/serials/export", name="api_mobile_serials_export")
async def mobile_serials_export(
    request: Request,
    trash: str = "0",
    unassigned: str = "0",
    db: Session = Depends(get_db),
):
    require_api_user(request, db, permission="series.generer")
    include_trash = trash == "1"
    only_unassigned = unassigned == "1"
    filename = "innled_qr_corbeille.xls" if include_trash else "innled_qr_produits_actifs.xls"
    if only_unassigned:
        filename = "innled_qr_numeros_non_affectes.xls"
    return _mobile_xls(
        filename,
        ProductRepository(db).export_rows(include_trash, only_unassigned),
        db,
    )


@router.get("/mobile/serials/export-last", name="api_mobile_serials_export_last")
async def mobile_serials_export_last(request: Request, db: Session = Depends(get_db)):
    user = require_api_user(request, db, permission="series.generer")
    generation = SerialGenerationRepository(db).last_for_user(user)
    if generation is None:
        raise ApiError(404, "Aucune generation recente a exporter.")
    return _serial_generation_xls(db, user, generation.id)
