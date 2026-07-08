"""Routes HTML : generation et gestion des numeros de serie."""

from __future__ import annotations

import io
from collections.abc import Iterable, Iterator
from html import escape
from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import (
    PlainTextResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dates import format_local_datetime
from app.core.uow import transaction
from app.core.security import (
    is_valid_serial_prefix,
    normalize_serial,
    safe_csv_cell,
    verify_csrf,
)
from app.core.templating import render
from app.domain.constants import (
    ADMIN_ROLES,
    UNASSIGNED_PRODUCT,
    UNASSIGNED_STATUS,
)
from app.domain.models import User
from app.domain.labels import serial_labels_pdf
from app.domain.repositories import (
    AppSettingRepository,
    CategoryRepository,
    ProductLogger,
    ProductRepository,
    SerialGenerationRepository,
    product_dict,
)
from app.domain.services import build_public_token_url, SerialService

from app.web.routes.access_control import require_web_user
from app.web.routes.routing import redirect_to

router = APIRouter()
settings = get_settings()

DEFAULT_SERIAL_QUANTITY = 189


MAX_SERIAL_QUANTITY = 5000

# Largeur par defaut du numero sequentiel simple (sans prefixe ni famille).
SIMPLE_SERIAL_WIDTH = 7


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

    Récupère le jeton du produit (absent → lien vide : produit sans jeton, cas
    hérité non backfillé) et construit l'URL ``/p/{public_token}``. Le numéro de
    série n'apparaît plus dans l'URL.
    """
    settings_repo = AppSettingRepository(db)
    token = ProductRepository(db).public_tokens_for([serial]).get(serial, "")
    return build_public_token_url(
        token,
        settings.base_url,
        settings_repo.qr_url_template(),
        mirror_base_url=settings_repo.public_base_url(settings.mirror_base_url),
    )


@router.get("/serials/generate", name="serials_generate")
async def serials_generate(
    request: Request,
    prefixe: str = "",
    largeur: int = 0,
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    width = max(int(largeur or 7), 1)
    products = ProductRepository(db)
    last_generation = SerialGenerationRepository(db).last_for_user(user)
    # Familles produit proposees pour le nom imprime sur les etiquettes
    # (liste deroulante + saisie libre via <datalist>).
    product_families = [
        row["name"] for row in CategoryRepository(db).family_rows() if row.get("name")
    ]
    return render(
        request,
        "serial/generate.html",
        {
            "title": "Generateur de numeros",
            "user": user,
            "role": user.role,
            "product_families": product_families,
            "prefix": "",
            "width": width,
            "next_number_raw": "",
            "last_serial_preview": last_generation.last_serial if last_generation else "",
            "message": request.session.pop("generate_message", ""),
            "errors": request.session.pop("generate_errors", []),
            "result": request.session.pop("generate_result", []),
            "default_quantity": "",
            "quantity_placeholder": DEFAULT_SERIAL_QUANTITY,
            "last_generation": last_generation,
            "last_count": last_generation.quantity if last_generation else 0,
            "total_actifs": products.count_active(),
            "total_corbeille": products.count_trash(),
        },
    )


@router.post("/serials/generate", name="serials_generate_store")
async def serials_generate_store(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    products = ProductRepository(db)
    quantity, quantity_error = _parse_quantity(form.get("quantite"))
    prefix = normalize_serial(form.get("prefixe", ""))
    separator = ""
    start_raw = normalize_serial(form.get("numero_depart", ""))
    errors: list[str] = []
    result: list[dict[str, Any]] = []

    # Prefixe facultatif : sans prefixe, generation sequentielle simple
    # (ex. 00000001, 00000002...). S'il est fourni, il doit rester valide.
    if prefix and not is_valid_serial_prefix(prefix):
        errors.append("Prefixe invalide. Utilise uniquement lettres, chiffres, tiret ou underscore.")
    if quantity_error:
        errors.append(quantity_error)

    # Numero de depart facultatif : si vide, on calcule automatiquement le
    # prochain numero disponible pour ce prefixe (ou global si sans prefixe).
    if not start_raw:
        if not errors:
            start_raw = SerialService(products).next_parts(
                prefix, separator, preferred_width=SIMPLE_SERIAL_WIDTH
            )["raw"]
    else:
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
        if generation:
            request.session["last_generation_id"] = generation.id
    request.session["generate_message"] = f"{len(result)} numero(s) genere(s)."
    request.session["generate_errors"] = errors
    request.session["generate_result"] = result
    return redirect_to("/serials/generate")


@router.get("/serials/manage", name="serials_manage")
async def serials_manage(request: Request, msg: str = "", db: Session = Depends(get_db)):
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    products = ProductRepository(db)
    return render(
        request,
        "serial/manage.html",
        {
            "title": "Gestion series / corbeille",
            "user": user,
            "role": user.role,
            "message": msg,
            "categories": CategoryRepository(db).all(),
            "total_actifs": products.count_active(),
            "total_corbeille": products.count_trash(),
            "trash_rows": products.trash_list(),
        },
    )


@router.post("/serials/action", name="serials_action")
async def serials_action(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    products = ProductRepository(db)
    logger = ProductLogger(db)
    action = str(form.get("action", ""))

    if action == "delete_serial":
        serial = normalize_serial(form.get("serial", ""))
        with transaction(db):
            old = products.find_active_by_serial(serial) if serial else None
            count = products.soft_delete_by_serial(serial, user) if serial else 0
            if old:
                logger.log(user, serial, "deleted", product_dict(old), {"source": "serials_manage"})
        return redirect_to("/serials/manage", msg=f"{count} produit deplace dans la corbeille.")

    if action == "delete_prefixe":
        prefix = normalize_serial(form.get("delete_prefixe", ""))
        if not prefix or not is_valid_serial_prefix(prefix):
            return redirect_to("/serials/manage", msg="Prefixe invalide.")
        with transaction(db):
            count = products.soft_delete_by_prefix(prefix, user)
            logger.log(
                user,
                prefix,
                "bulk_deleted",
                None,
                {"type": "prefix", "prefix": prefix, "count": count},
            )
        return redirect_to(
            "/serials/manage",
            msg=f"{count} produit(s) avec le prefixe {prefix} deplace(s) dans la corbeille.",
        )

    if action == "delete_categorie":
        category = str(form.get("delete_categorie", "")).strip()
        with transaction(db):
            count = products.soft_delete_by_category(category, user) if category else 0
            logger.log(
                user,
                category[:100] or "*",
                "bulk_deleted",
                None,
                {"type": "category", "category": category, "count": count},
            )
        return redirect_to(
            "/serials/manage",
            msg=f"{count} produit(s) de la categorie {category} deplace(s) dans la corbeille.",
        )

    if action == "delete_plage":
        prefix = normalize_serial(form.get("plage_prefixe", ""))
        start_raw = str(form.get("plage_debut", "")).strip()
        end_raw = str(form.get("plage_fin", "")).strip()
        if (
            not prefix
            or not is_valid_serial_prefix(prefix)
            or not start_raw.isdigit()
            or not end_raw.isdigit()
        ):
            return redirect_to("/serials/manage", msg="Plage invalide.")
        start = int(start_raw)
        end = int(end_raw)
        if start <= 0 or end < start or (end - start) > 10000:
            return redirect_to(
                "/serials/manage",
                msg="Plage invalide ou trop grande. Maximum 10 000 numeros par action.",
            )
        width = max(len(start_raw), len(end_raw))
        serials = [f"{prefix}{str(number).zfill(width)}" for number in range(start, end + 1)]
        with transaction(db):
            count = products.soft_delete_by_serials(serials, user)
            logger.log(
                user,
                prefix,
                "bulk_deleted",
                None,
                {"type": "range", "prefix": prefix, "start": start_raw, "end": end_raw, "count": count},
            )
        return redirect_to("/serials/manage", msg=f"{count} produit(s) deplace(s) dans la corbeille pour la plage.")

    if action == "restore_serial":
        serial = normalize_serial(form.get("serial", ""))
        with transaction(db):
            old = products.find_any_by_serial(serial) if serial else None
            count = products.restore_serial(serial, user)
            if old:
                logger.log(user, serial, "restored", product_dict(old), {"restored": count})
        return redirect_to("/serials/manage", msg=f"{count} produit restaure.")

    if action == "restore_all":
        with transaction(db):
            count = products.restore_all(user)
            logger.log(user, "*", "bulk_restored", None, {"count": count})
        return redirect_to("/serials/manage", msg=f"{count} produit(s) restaure(s).")

    if action == "empty_trash":
        with transaction(db):
            count = products.empty_trash()
            logger.log(user, "*", "deleted", None, {"permanent": True, "count": count})
        return redirect_to("/serials/manage", msg=f"{count} produit(s) supprime(s) definitivement.")

    return redirect_to("/serials/manage", msg="Action inconnue.")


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


def _xls_stream(
    rows: Iterable[dict[str, Any]],
    headers: list[str],
    db: Session,
    last_only: bool = False,
) -> Iterator[str]:
    """Génère le document XLS (table HTML) **en flux**, ligne par ligne.

    Couplé à ``ProductRepository.export_rows_iter`` (lecture base par lots), cet
    export ne garde en mémoire ni la liste complète des produits ni tout le HTML :
    chaque ligne est rendue puis cédée immédiatement au client. Évite l'OOM sur
    les très gros exports (cf. audit A02). Lecture seule.
    """
    yield (
        "﻿"
        '<html><head><meta charset="utf-8">'
        "<style>table{border-collapse:collapse}td,th{border:1px solid #999;padding:4px}</style>"
        "</head><body><table><thead><tr>"
    )
    for header in headers:
        yield f"<th>{_xls_cell(header)}</th>"
    yield "</tr></thead><tbody>"
    for row in rows:
        if last_only:
            cells: list[object] = [
                row.get("serial", ""),
                row.get("produit", ""),
                row.get("statut", ""),
                _serial_url(str(row.get("serial", "")), db),
            ]
        else:
            cells = [
                row.get("serial", ""),
                row.get("produit", ""),
                row.get("statut", ""),
                row.get("client", ""),
                row.get("date_fab", ""),
                row.get("commentaire", ""),
                row.get("updated_by", ""),
                format_local_datetime(row.get("created_at", "")),
                format_local_datetime(row.get("updated_at", "")),
                format_local_datetime(row.get("deleted_at", "")),
                _serial_url(str(row.get("serial", "")), db),
            ]
        yield "<tr>" + "".join(f"<td>{_xls_cell(value)}</td>" for value in cells) + "</tr>"
    yield "</tbody></table></body></html>"


def _xls_response(
    filename: str,
    rows: Iterable[dict[str, Any]],
    headers: list[str],
    db: Session,
    last_only: bool = False,
) -> Response:
    """Réponse d'export XLS en **streaming** (cf. ``_xls_stream``).

    ``rows`` peut être un itérateur paresseux (``export_rows_iter``) : le document
    est produit et envoyé au fil de l'eau, sans matérialisation globale.
    """
    return StreamingResponse(
        _xls_stream(rows, headers, db, last_only),
        media_type="application/vnd.ms-excel; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/serials/export", name="serials_export")
async def serials_export(
    request: Request,
    trash: str = "0",
    unassigned: str = "0",
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    include_trash = trash == "1"
    only_unassigned = unassigned == "1"
    filename = "innled_qr_corbeille.xls" if include_trash else "innled_qr_produits_actifs.xls"
    if only_unassigned:
        filename = "innled_qr_numeros_non_affectes.xls"
    # Export en streaming, alimenté par une lecture base par lots : ne charge ni
    # toute la table ni tout le document en mémoire (audit A02).
    return _xls_response(
        filename,
        ProductRepository(db).export_rows_iter(include_trash, only_unassigned),
        [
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
        ],
        db,
    )


@router.get("/serials/export-last", name="serials_export_last")
async def serials_export_last(request: Request, db: Session = Depends(get_db)):
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    generation = SerialGenerationRepository(db).last_for_user(user)
    if generation is None:
        return PlainTextResponse("Aucune generation recente a exporter.", status_code=404)
    return _serial_generation_xls_response(db, user, generation.id)


@router.get("/serials/generations/{generation_id}/export", name="serials_generation_export")
async def serials_generation_export(
    request: Request,
    generation_id: int,
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    return _serial_generation_xls_response(db, user, generation_id)


def _serial_generation_xls_response(db: Session, user: User, generation_id: int) -> Response:
    generations = SerialGenerationRepository(db)
    generation = generations.find_for_export(generation_id, user)
    if generation is None:
        return PlainTextResponse("Generation introuvable.", status_code=404)

    rows = generations.items(generation.id)
    data_rows: list[list[object]] = []
    for row in rows:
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
        {"generation_id": generation.id, "rows": len(rows)},
    )
    db.commit()
    filename = f"innled-qr-serials-generation-{generation.id}.xls"
    return Response(
        _xls_table(
            ["serial", "qr_url", "generation_id", "generated_at", "generated_by", "prefix"],
            data_rows,
        ),
        media_type="application/vnd.ms-excel; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/serials/export-last-labels", name="serials_export_last_labels")
async def serials_export_last_labels(
    request: Request,
    produit: str = "",
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    generation = SerialGenerationRepository(db).last_for_user(user)
    if generation is None:
        return PlainTextResponse("Aucune generation recente a etiqueter.", status_code=404)
    return _serial_labels_pdf_response(db, user, generation.id, produit)


@router.get("/serials/generations/{generation_id}/labels", name="serials_generation_labels")
async def serials_generation_labels(
    request: Request,
    generation_id: int,
    produit: str = "",
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    return _serial_labels_pdf_response(db, user, generation_id, produit)


def _serial_labels_pdf_response(
    db: Session, user: User, generation_id: int, product_name: str
) -> Response:
    generations = SerialGenerationRepository(db)
    generation = generations.find_for_export(generation_id, user)
    if generation is None:
        return PlainTextResponse("Generation introuvable.", status_code=404)

    serials = [row.serial for row in generations.items(generation.id)]
    pdf_bytes = serial_labels_pdf(
        serials,
        product_name,
        lambda serial: _serial_url(serial, db),
    )

    ProductLogger(db).log(
        user,
        generation.first_serial or f"generation-{generation.id}",
        "serials_labels_exported",
        None,
        {
            "generation_id": generation.id,
            "rows": len(serials),
            "format": "Avery L6008",
            "produit": str(product_name or "")[:50],
        },
    )
    db.commit()
    filename = f"innled-qr-etiquettes-L6008-generation-{generation.id}.pdf"
    return Response(
        pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
