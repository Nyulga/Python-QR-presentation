"""Routes HTML : generation et gestion des numeros de serie."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import (
    PlainTextResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)

from app.core.auth import role_has_permission
from app.core.config import get_settings
from app.core.database import get_db
from app.core.dates import format_local_datetime
from app.core.uow import transaction
from app.core.security import (
    is_valid_serial_prefix,
    normalize_serial,
    verify_csrf,
)
from app.core.templating import render
from app.domain.constants import (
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
from app.domain.services import build_public_token_url
from app.domain.services.serial_service import DEFAULT_SERIAL_PREFIX, MAX_SERIAL_LENGTH

from app.application.serials import (
    generer_numeros_serie,
    tracer_export_etiquettes_serials,
    tracer_export_serials,
)
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import redirect_to
from app.web.routes.xls_export import iter_xls_document

router = APIRouter()
settings = get_settings()

DEFAULT_SERIAL_QUANTITY = 189
SERIAL_GENERATIONS_PER_PAGE = 50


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


def _generation_result_rows(db: Session, generation_id: object) -> list[dict[str, Any]]:
    """Reconstruit les lignes de résultat d'une génération depuis la base.

    BUG-1 (recette prod) : la liste des résultats n'est plus stockée dans le cookie
    de session (un gros lot dépassait le tampon d'en-têtes du reverse proxy → page
    d'erreur). On ne mémorise que l'id de génération ; l'affichage relit les numéros
    ici. Numéros fraîchement générés → non affectés.
    """
    try:
        gen_id = int(generation_id)
    except (TypeError, ValueError):
        return []
    return [
        {
            "serial": item.serial,
            "produit": UNASSIGNED_PRODUCT,
            "statut": UNASSIGNED_STATUS,
            "url": _serial_url(item.serial, db),
        }
        for item in SerialGenerationRepository(db).items(gen_id)
    ]


@router.get("/serials/generate", name="serials_generate")
async def serials_generate(
    request: Request,
    prefixe: str = "",
    largeur: int = 0,
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, permission="series.generer")
    if isinstance(user, RedirectResponse):
        return user
    width = max(int(largeur or 7), 1)
    products = ProductRepository(db)
    last_generation = SerialGenerationRepository(db).last_for_user(user)
    return render(
        request,
        "serial/generate.html",
        {
            "title": "Generateur de numeros",
            "user": user,
            "role": user.role,
            # Plafond etiquette (lot R2) : affiche en aide de saisie, lu depuis
            # la constante metier pour ne jamais deriver de la regle appliquee.
            "max_serial_length": MAX_SERIAL_LENGTH,
            # Meme principe : l'aide de saisie annonce le prefixe reellement
            # applique quand le champ est laisse vide.
            "default_serial_prefix": DEFAULT_SERIAL_PREFIX,
            "prefix": "",
            "width": width,
            "next_number_raw": "",
            "last_serial_preview": last_generation.last_serial if last_generation else "",
            "message": request.session.pop("generate_message", ""),
            "errors": request.session.pop("generate_errors", []),
            "result": _generation_result_rows(
                db, request.session.pop("generate_result_gen_id", None)
            ),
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
    user = require_web_user(request, db, permission="series.generer")
    if isinstance(user, RedirectResponse):
        return user

    # Génération + insertion + journal + commit/rollback : couche application.
    serials, errors, generation_id = generer_numeros_serie(db, user, form)
    if generation_id:
        request.session["last_generation_id"] = generation_id
        # BUG-1 (recette prod) : on ne stocke QUE l'id de génération dans le cookie
        # de session — la liste complète (avec URLs) faisait exploser la taille du
        # cookie sur un gros lot → le reverse proxy renvoyait une page d'erreur. La
        # vue GET reconstruit les résultats depuis la base (``_generation_result_rows``).
        request.session["generate_result_gen_id"] = generation_id
    request.session["generate_message"] = f"{len(serials)} numero(s) genere(s)."
    request.session["generate_errors"] = errors
    return redirect_to("/serials/generate")


@router.get("/serials/generations", name="serials_generations")
async def serials_generations(
    request: Request,
    page: int = 1,
    db: Session = Depends(get_db),
):
    """Historique paginé des générations de numéros de série (D2)."""

    user = require_web_user(request, db, permission="series.generer")
    if isinstance(user, RedirectResponse):
        return user
    generations = SerialGenerationRepository(db)
    total = generations.count_all()
    total_pages = max(1, (total + SERIAL_GENERATIONS_PER_PAGE - 1) // SERIAL_GENERATIONS_PER_PAGE)
    current_page = min(max(int(page or 1), 1), total_pages)
    offset = (current_page - 1) * SERIAL_GENERATIONS_PER_PAGE
    rows = generations.list_paginated(SERIAL_GENERATIONS_PER_PAGE, offset)
    return render(
        request,
        "serial/generations.html",
        {
            "title": "Historique des générations de numéros",
            "user": user,
            "role": user.role,
            "generations": rows,
            "page": current_page,
            "per_page": SERIAL_GENERATIONS_PER_PAGE,
            "total_pages": total_pages,
            "total_generations": total,
            "has_previous_page": current_page > 1,
            "has_next_page": current_page < total_pages,
            "previous_page": max(1, current_page - 1),
            "next_page": min(total_pages, current_page + 1),
        },
    )


# Corbeille (1.42.0) : chaque action de ``/serials/action`` porte SA permission.
# Avant, les sept passaient par ``series.generer`` — le droit de générer des
# numéros commandait celui de les détruire, y compris définitivement. Trois
# niveaux : ciblé (numéro / plage) + restauration = ``produits.corbeille`` ;
# masse (préfixe / catégorie) = ``produits.corbeille_masse`` ; vidage définitif,
# seule action irréversible = ``produits.purger``.
# Cette table est la SOURCE UNIQUE : la route la lit pour garder, le gabarit
# ``serial/manage.html`` affiche chaque bloc sous la même permission. Une action
# absente de la table est une action inconnue → refusée par le cas par défaut.
SERIAL_ACTION_PERMISSIONS: dict[str, str] = {
    "delete_serial": "produits.corbeille",
    "delete_plage": "produits.corbeille",
    "restore_serial": "produits.corbeille",
    "restore_all": "produits.corbeille",
    "delete_prefixe": "produits.corbeille_masse",
    "delete_categorie": "produits.corbeille_masse",
    "empty_trash": "produits.purger",
}


@router.get("/serials/manage", name="serials_manage")
async def serials_manage(request: Request, msg: str = "", db: Session = Depends(get_db)):
    user = require_web_user(request, db, permission="produits.corbeille")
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
    action = str(form.get("action", ""))
    # La garde dépend de L'ACTION DEMANDÉE. Une action inconnue n'a pas de
    # permission associée : on exige alors ``produits.corbeille`` (le socle de
    # l'écran) avant de répondre « Action inconnue », plutôt que de laisser un
    # anonyme sonder la route.
    required_permission = SERIAL_ACTION_PERMISSIONS.get(action, "produits.corbeille")
    user = require_web_user(request, db, permission=required_permission)
    if isinstance(user, RedirectResponse):
        return user

    products = ProductRepository(db)
    logger = ProductLogger(db)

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


def _serial_row_cells(
    rows: Iterable[dict[str, Any]],
    db: Session,
    last_only: bool,
) -> Iterator[list[object]]:
    """Met en forme chaque ligne produit en cellules (spécifique aux séries).

    Isole la logique de colonnes propre à l'export séries ; l'enveloppe HTML du
    document est déléguée à ``iter_xls_document`` (module partagé ``xls_export``).
    """
    for row in rows:
        if last_only:
            yield [
                row.get("serial", ""),
                row.get("produit", ""),
                row.get("statut", ""),
                _serial_url(str(row.get("serial", "")), db),
            ]
        else:
            yield [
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


def _xls_table(headers: list[str], data_rows: list[list[object]]) -> str:
    """Document XLS matérialisé (table HTML) — enveloppe partagée ``xls_export``."""
    return "".join(iter_xls_document(headers, data_rows))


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
    yield from iter_xls_document(headers, _serial_row_cells(rows, db, last_only))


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
    user = require_web_user(request, db, permission="series.generer")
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
    user = require_web_user(request, db, permission="series.generer")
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
    user = require_web_user(request, db, permission="series.generer")
    if isinstance(user, RedirectResponse):
        return user
    return _serial_generation_xls_response(db, user, generation_id)


def _serial_generation_xls_response(db: Session, user: User, generation_id: int) -> Response:
    generations = SerialGenerationRepository(db)
    generation = generations.find_for_export(
        generation_id, user, can_export_any=role_has_permission(db, user.role, "series.generer")
    )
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

    tracer_export_serials(db, user, generation, len(rows))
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
    user = require_web_user(request, db, permission="series.generer")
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
    user = require_web_user(request, db, permission="series.generer")
    if isinstance(user, RedirectResponse):
        return user
    return _serial_labels_pdf_response(db, user, generation_id, produit)


def _serial_labels_pdf_response(
    db: Session, user: User, generation_id: int, product_name: str
) -> Response:
    """Planche PDF d'etiquettes L6008 d'une generation.

    ``product_name`` n'est plus IMPRIME depuis le lot R2 (l'etiquette porte la
    serie et le QR) : le parametre reste accepte et JOURNALISE, pour ne pas
    casser les liens/marque-pages existants et garder l'historique de
    tracabilite homogene.
    """
    generations = SerialGenerationRepository(db)
    generation = generations.find_for_export(
        generation_id, user, can_export_any=role_has_permission(db, user.role, "series.generer")
    )
    if generation is None:
        return PlainTextResponse("Generation introuvable.", status_code=404)

    serials = [row.serial for row in generations.items(generation.id)]
    # Etiquette L6008 = numero de serie (ligne haute, gras) + QR uniquement. Le
    # code de verification (ancien lot R1/R2) et son ``pepper`` ont ete supprimes
    # (refonte v1.31.0).
    pdf_bytes = serial_labels_pdf(
        serials,
        lambda serial: _serial_url(serial, db),
    )

    tracer_export_etiquettes_serials(db, user, generation, len(serials), product_name)
    filename = f"innled-qr-etiquettes-L6008-generation-{generation.id}.pdf"
    return Response(
        pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
