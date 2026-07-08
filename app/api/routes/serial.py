"""API JSON : generation et gestion des numeros de serie."""

from __future__ import annotations

import io
from html import escape
from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.auth import require_api_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.dates import format_local_datetime
from app.core.security import (
    ApiError,
    csrf_token,
    is_valid_serial_prefix,
    normalize_serial,
    safe_csv_cell,
    verify_api_csrf,
)
from app.domain.constants import (
    ADMIN_ROLES,
    UNASSIGNED_PRODUCT,
    UNASSIGNED_STATUS,
)
from app.domain.models import User
from app.domain.repositories import (
    AppSettingRepository,
    CategoryRepository,
    ProductLogger,
    ProductRepository,
    SerialGenerationRepository,
    product_dict,
)
from app.domain.services import build_public_token_url, SerialService

from app.api.routes.mobile_payloads import mobile_base_payload, require_mobile_role
from app.api.routes.request_parsing import request_data

router = APIRouter()
settings = get_settings()

DEFAULT_SERIAL_QUANTITY = 189


MAX_SERIAL_QUANTITY = 5000


def _parse_quantity(raw: object) -> tuple[int, str | None]:
    try:
        quantity = int(str(raw or "").strip())
    except ValueError:
        return 0, "Quantite invalide. Saisis un nombre entier."
    if quantity < 1:
        return quantity, "Quantite invalide. Minimum 1 numero."
    if quantity > MAX_SERIAL_QUANTITY:
        return quantity, f"Quantite invalide. Maximum {MAX_SERIAL_QUANTITY} numeros."
    return quantity, None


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
    generation = generations.find_for_export(generation_id, user)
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

    ProductLogger(db).log(
        user,
        generation.first_serial or f"generation-{generation.id}",
        "serials_exported",
        None,
        {"generation_id": generation.id, "rows": len(generations.items(generation.id))},
    )
    db.commit()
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
    user = require_mobile_role(require_api_user(request, db), ADMIN_ROLES)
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
    user = require_mobile_role(require_api_user(request, db), ADMIN_ROLES)

    products = ProductRepository(db)
    quantity, quantity_error = _parse_quantity(data.get("quantite"))
    prefix = normalize_serial(data.get("prefixe", ""))
    separator = ""
    start_raw = normalize_serial(data.get("numero_depart", ""))
    errors: list[str] = []
    result: list[dict[str, Any]] = []

    if not prefix:
        errors.append("Prefixe obligatoire.")
    elif not is_valid_serial_prefix(prefix):
        errors.append("Prefixe invalide. Utilise uniquement lettres, chiffres, tiret ou underscore.")
    if quantity_error:
        errors.append(quantity_error)
    try:
        SerialService.split_start(start_raw)
    except ValueError:
        errors.append(
            "Numero de depart invalide. Il doit se terminer par des chiffres, "
            "par exemple 00001 ou A00001."
        )

    generation = None
    if not errors:
        serials = SerialService(products).build_range(prefix, separator, start_raw, quantity)
        existing = products.existing_serials(serials)
        if existing:
            errors.append(
                "Generation annulee : doublon(s) deja presents : "
                + ", ".join(existing[:10])
                + ("..." if len(existing) > 10 else "")
            )
        else:
            for serial in serials:
                products.insert_generated(serial, user)
                result.append(
                    {
                        "serial": serial,
                        "produit": UNASSIGNED_PRODUCT,
                        "statut": UNASSIGNED_STATUS,
                        "url": _serial_url(serial, db),
                    }
                )
            generation = SerialGenerationRepository(db).create(user, prefix, serials)
            ProductLogger(db).log(
                user,
                serials[0],
                "serials_generated",
                None,
                {
                    "generation_id": generation.id,
                    "quantity": len(serials),
                    "prefix": prefix,
                    "separator": separator,
                    "first_serial": serials[0],
                    "last_serial": serials[-1],
                },
            )

    if errors:
        db.rollback()
    else:
        db.commit()

    return {
        "csrf_token": csrf_token(request),
        "message": f"{len(result)} numero(s) genere(s).",
        "errors": errors,
        "result": result,
        "generation_id": generation.id if generation else None,
    }


@router.get("/mobile/serials/manage", name="api_mobile_serials_manage")
async def mobile_serials_manage(request: Request, db: Session = Depends(get_db)):
    user = require_mobile_role(require_api_user(request, db), ADMIN_ROLES)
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
    user = require_mobile_role(require_api_user(request, db), ADMIN_ROLES)
    products = ProductRepository(db)
    logger = ProductLogger(db)
    action = str(data.get("action", ""))
    message = "Action inconnue."

    if action == "delete_serial":
        serial = normalize_serial(data.get("serial", ""))
        old = products.find_active_by_serial(serial) if serial else None
        count = products.soft_delete_by_serial(serial, user) if serial else 0
        if old:
            logger.log(user, serial, "deleted", product_dict(old), {"source": "mobile_serials"})
        message = f"{count} produit deplace dans la corbeille."

    elif action == "delete_prefixe":
        prefix = normalize_serial(data.get("delete_prefixe", ""))
        if not prefix or not is_valid_serial_prefix(prefix):
            raise ApiError(400, "Prefixe invalide.")
        count = products.soft_delete_by_prefix(prefix, user)
        logger.log(user, prefix, "bulk_deleted", None, {"type": "prefix", "prefix": prefix, "count": count})
        message = f"{count} produit(s) avec le prefixe {prefix} deplace(s) dans la corbeille."

    elif action == "delete_categorie":
        category = str(data.get("delete_categorie", "")).strip()
        count = products.soft_delete_by_category(category, user) if category else 0
        logger.log(
            user,
            category[:100] or "*",
            "bulk_deleted",
            None,
            {"type": "category", "category": category, "count": count},
        )
        message = f"{count} produit(s) de la categorie {category} deplace(s) dans la corbeille."

    elif action == "delete_plage":
        prefix = normalize_serial(data.get("plage_prefixe", ""))
        start_raw = str(data.get("plage_debut", "")).strip()
        end_raw = str(data.get("plage_fin", "")).strip()
        if not prefix or not is_valid_serial_prefix(prefix) or not start_raw.isdigit() or not end_raw.isdigit():
            raise ApiError(400, "Plage invalide.")
        start = int(start_raw)
        end = int(end_raw)
        if start <= 0 or end < start or (end - start) > 10000:
            raise ApiError(400, "Plage invalide ou trop grande. Maximum 10 000 numeros par action.")
        width = max(len(start_raw), len(end_raw))
        serials = [f"{prefix}{str(number).zfill(width)}" for number in range(start, end + 1)]
        count = products.soft_delete_by_serials(serials, user)
        logger.log(
            user,
            prefix,
            "bulk_deleted",
            None,
            {"type": "range", "prefix": prefix, "start": start_raw, "end": end_raw, "count": count},
        )
        message = f"{count} produit(s) deplace(s) dans la corbeille pour la plage."

    elif action == "restore_serial":
        serial = normalize_serial(data.get("serial", ""))
        old = products.find_any_by_serial(serial) if serial else None
        count = products.restore_serial(serial, user)
        if old:
            logger.log(user, serial, "restored", product_dict(old), {"restored": count})
        message = f"{count} produit restaure."

    elif action == "restore_all":
        count = products.restore_all(user)
        logger.log(user, "*", "bulk_restored", None, {"count": count})
        message = f"{count} produit(s) restaure(s)."

    elif action == "empty_trash":
        count = products.empty_trash()
        logger.log(user, "*", "deleted", None, {"permanent": True, "count": count})
        message = f"{count} produit(s) supprime(s) definitivement."

    db.commit()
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
    require_mobile_role(require_api_user(request, db), ADMIN_ROLES)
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
    user = require_mobile_role(require_api_user(request, db), ADMIN_ROLES)
    generation = SerialGenerationRepository(db).last_for_user(user)
    if generation is None:
        raise ApiError(404, "Aucune generation recente a exporter.")
    return _serial_generation_xls(db, user, generation.id)
