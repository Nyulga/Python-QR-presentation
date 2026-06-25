"""Routes HTML : logistique (produits en stock, expedition, bundles)."""

from __future__ import annotations

import io

import qrcode
import qrcode.image.svg
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse, Response

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import normalize_serial, verify_csrf
from app.core.templating import render
from app.domain.constants import ADMIN_ROLES, SCAN_ROLES
from app.domain.labels import bundle_label_pdf
from app.domain.repositories import (
    AppSettingRepository,
    BundleRepository,
    CategoryRepository,
    ProductFieldRepository,
    ProductLogger,
    ProductRepository,
    TableColumnLayoutRepository,
)

from app.web.routes.common import filter_int, redirect_to, require_web_user

router = APIRouter()
settings = get_settings()

LOGISTIQUE_PER_PAGE = 100

_LOGISTIQUE_SYSTEM_LABELS = frozenset({
    "serial", "numero", "numeroserie", "produit", "soussemble", "sousensemble",
    "ordrefabrication", "client", "statut", "emplacement", "fiche",
})


def _norm_label(s: str) -> str:
    return "".join(c for c in str(s or "").lower() if c.isalnum())


def _bundle_public_url(db: Session, bundle_serial: str) -> str:
    base = AppSettingRepository(db).public_base_url(settings.mirror_base_url) or settings.base_url
    return f"{str(base or '').rstrip('/')}/bundle?sn={bundle_serial}"


@router.get("/logistique", name="logistique")
async def logistique(
    request: Request,
    q: str = "",
    product_family: str = "",
    product_type: str = "",
    page: int = 1,
    msg: str = "",
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    products = ProductRepository(db)
    categories_repo = CategoryRepository(db)
    search_query = str(q or "").strip()[:100]
    product_family_filter = filter_int(product_family)
    product_type_filter = filter_int(product_type)

    total = products.count_stock(search_query, product_type_filter, product_family_filter)
    total_pages = max(1, (total + LOGISTIQUE_PER_PAGE - 1) // LOGISTIQUE_PER_PAGE)
    current_page = min(max(int(page or 1), 1), total_pages)
    offset = (current_page - 1) * LOGISTIQUE_PER_PAGE
    rows = products.stock_list(
        search_query, LOGISTIQUE_PER_PAGE, offset, product_type_filter, product_family_filter
    )
    field_repo = ProductFieldRepository(db)
    logistique_fields = [
        f for f in field_repo.active_fields("logistique")
        if _norm_label(f.get("label", "")) not in _LOGISTIQUE_SYSTEM_LABELS
    ]
    logistique_system_fields = _logistique_system_fields(AppSettingRepository(db))
    return render(
        request,
        "logistique/index.html",
        {
            "title": "Logistique",
            "user": user,
            "role": user.role,
            "is_admin": user.role in ADMIN_ROLES,
            "message": msg,
            "products": rows,
            "query": search_query,
            "product_family_filter": product_family_filter,
            "product_type_filter": product_type_filter,
            "product_family_options": categories_repo.family_rows(),
            "product_categories": categories_repo.category_payload(),
            "bundles": BundleRepository(db).list_bundles(50),
            "logistique_fields": logistique_fields,
            "logistique_system_fields": logistique_system_fields,
            "custom_values": field_repo.values_for_products([int(row["id"]) for row in rows]),
            "page": current_page,
            "per_page": LOGISTIQUE_PER_PAGE,
            "total_pages": total_pages,
            "total_stock": total,
            "has_previous_page": current_page > 1,
            "has_next_page": current_page < total_pages,
            "previous_page": max(1, current_page - 1),
            "next_page": min(total_pages, current_page + 1),
        },
    )


@router.post("/logistique/ship", name="logistique_ship")
async def logistique_ship(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    serials = [normalize_serial(value) for value in form.getlist("serial[]")]
    serials = [s for s in serials if s]
    if not serials:
        return redirect_to("/logistique", msg="Aucun produit selectionne.")
    order_number = _order_number_from_form(form)
    if not order_number:
        return redirect_to("/logistique", msg="Numero de commande obligatoire avant expedition.")
    products = ProductRepository(db)
    logi_fields = _logistique_system_fields(AppSettingRepository(db))
    _apply_logistique_system_fields(form, serials, products, logi_fields, user)
    db.flush()
    missing = _serials_without_client(serials, products)
    if missing:
        db.rollback()
        return redirect_to(
            "/logistique",
            msg=f"Client obligatoire avant expedition. Renseigne-le pour : {', '.join(missing[:10])}.",
        )
    missing_fields = _serials_missing_logistique_fields(db, serials, products)
    if missing_fields:
        db.rollback()
        return redirect_to(
            "/logistique",
            msg=f"Champ(s) logistique obligatoire(s) non rempli(s) avant expedition pour : {', '.join(missing_fields[:10])}.",
        )
    count = products.set_emplacement(serials, "Expedie", user)
    ProductLogger(db).log(
        user,
        "*",
        "products_shipped",
        None,
        {"serials": serials, "count": count, "order_number": order_number},
    )
    db.commit()
    return redirect_to(
        "/logistique",
        msg=f"{count} produit(s) expedie(s) pour la commande {order_number}.",
    )


def _field_value(form, field: dict[str, object], base_name: str) -> str:  # type: ignore[no-untyped-def]
    if field.get("field_type") == "select" and field.get("options"):
        selected = str(form.get(f"{base_name}_select", "")).strip()
        if selected == "__manual__":
            selected = str(form.get(f"{base_name}_manual", "")).strip()
        return selected
    return str(form.get(base_name, "")).strip()


def _logistique_system_fields(settings_repo):  # type: ignore[no-untyped-def]
    """Champs fixes (client, emplacement...) regles sur l'etape "logistique" :
    ils s'affichent en menu deroulant + saisie libre sur la page Logistique."""
    options = settings_repo.product_system_field_options()
    stages = settings_repo.product_system_field_stages()
    labels = settings_repo.product_field_labels()
    return [
        {"key": key, "label": labels.get(key, key), "options": options.get(key, [])}
        for key in AppSettingRepository.SYSTEM_ATTRIBUTE_KEYS
        if key == "client" or stages.get(key) == "logistique"
    ]


def _resolve_system_value(form, field, base):  # type: ignore[no-untyped-def]
    """Valeur d'un champ fixe logistique : menu deroulant ou saisie libre."""
    if field.get("options"):
        selected = str(form.get(f"{base}_select", "")).strip()
        if selected == "__manual__":
            selected = str(form.get(f"{base}_manual", "")).strip()
        return selected
    return str(form.get(base, "")).strip()


def _apply_logistique_system_fields(form, serials, products, fields, user):  # type: ignore[no-untyped-def]
    """Affecte les champs fixes logistique : saisie par lot prioritaire, sinon
    valeur de la ligne. Les valeurs vides ne touchent pas l'existant."""
    for field in fields:
        key = field["key"]
        batch = _resolve_system_value(form, field, f"logistique_sysfield_{key}_batch")
        for serial in serials:
            row = _resolve_system_value(form, field, f"logistique_sysfield_{key}_{serial}")
            value = batch or row
            if value:
                products.set_system_field(serial, key, value, user)


def _serials_without_client(serials, products):  # type: ignore[no-untyped-def]
    """Numeros selectionnes qui n'ont toujours pas de client (apres application)."""
    rows = {row["serial"]: row for row in products.active_by_serials(serials)}
    return [s for s in serials if not str(rows.get(s, {}).get("client") or "").strip()]


def _serials_missing_logistique_fields(db, serials, products):  # type: ignore[no-untyped-def]
    """Numeros dont un champ obligatoire de l'etape "logistique" est vide (v2.2.0).

    Meme logique de blocage que le controle "client" : on valide l'etape logistique
    (expedition / bundle) seulement si les champs personnalises rattaches a cette
    etape sont renseignes. On s'appuie sur la valeur deja enregistree pour le produit.
    """
    field_repo = ProductFieldRepository(db)
    rows = {row["serial"]: row for row in products.active_by_serials(serials)}
    missing: list[str] = []
    for serial in serials:
        product_id = rows.get(serial, {}).get("id")
        existing = field_repo.values_for_product(int(product_id)) if product_id else {}
        if field_repo.missing_required_labels("logistique", {}, existing):
            missing.append(serial)
    return missing


def _order_number_from_form(form) -> str:  # type: ignore[no-untyped-def]
    """Numero de commande saisi dans l'action logistique.

    `bundle_label` reste lu en compatibilite avec les anciens formulaires/API.
    """
    return str(form.get("order_number") or form.get("bundle_label") or "").strip()[:150]


@router.post("/logistique/fields/save", name="logistique_fields_save")
async def logistique_fields_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    serials = [normalize_serial(value) for value in form.getlist("serial[]")]
    serials = list(dict.fromkeys(s for s in serials if s))
    if not serials:
        return redirect_to("/logistique", msg="Selectionne au moins un produit pour enregistrer les champs logistiques.")

    products = ProductRepository(db)
    _apply_logistique_system_fields(
        form, serials, products, _logistique_system_fields(AppSettingRepository(db)), user
    )
    field_repo = ProductFieldRepository(db)
    fields = field_repo.active_fields("logistique")
    rows_by_serial = {row["serial"]: row for row in products.active_by_serials(serials)}
    saved = 0
    logger = ProductLogger(db)
    for serial in serials:
        product = rows_by_serial.get(serial)
        if not product:
            continue
        values: dict[int, str] = {}
        for field in fields:
            field_id = int(field["id"])
            batch_value = _field_value(form, field, f"logistique_batch_custom_field_{field_id}")
            row_value = _field_value(form, field, f"logistique_custom_field_{field_id}_{serial}")
            values[field_id] = batch_value or row_value
        old, new, changed = field_repo.save_values(int(product["id"]), values, user) if values else ({}, {}, False)
        if changed:
            logger.log(user, serial, "custom_fields_updated", old, new)
            saved += 1
    db.commit()
    return redirect_to("/logistique", msg=f"{saved} fiche(s) logistique mise(s) a jour.")


@router.post("/logistique/bundle/create", name="logistique_bundle_create")
async def logistique_bundle_create(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    serials = [normalize_serial(value) for value in form.getlist("serial[]")]
    serials = [s for s in serials if s]
    if not serials:
        return redirect_to("/logistique", msg="Selectionne au moins un produit pour le bundle.")
    order_number = _order_number_from_form(form)
    if not order_number:
        return redirect_to("/logistique", msg="Numero de commande obligatoire avant de creer un bundle.")
    products = ProductRepository(db)
    logi_fields = _logistique_system_fields(AppSettingRepository(db))
    _apply_logistique_system_fields(form, serials, products, logi_fields, user)
    db.flush()
    missing = _serials_without_client(serials, products)
    if missing:
        db.rollback()
        return redirect_to(
            "/logistique",
            msg=f"Client obligatoire avant de creer un bundle. Renseigne-le pour : {', '.join(missing[:10])}.",
        )
    missing_fields = _serials_missing_logistique_fields(db, serials, products)
    if missing_fields:
        db.rollback()
        return redirect_to(
            "/logistique",
            msg=f"Champ(s) logistique obligatoire(s) non rempli(s) avant le bundle pour : {', '.join(missing_fields[:10])}.",
        )
    bundle = BundleRepository(db).create_bundle(serials, order_number, user)
    if bundle is None:
        return redirect_to("/logistique", msg="Creation du bundle impossible.")
    ProductLogger(db).log(
        user,
        bundle.serial,
        "bundle_created",
        None,
        {"products": serials, "count": len(serials), "order_number": order_number},
    )
    db.commit()
    return redirect_to(f"/logistique/bundle/{bundle.serial}", msg="Bundle cree.")


@router.get("/logistique/bundle/{serial}", name="logistique_bundle")
async def logistique_bundle(request: Request, serial: str, msg: str = "", db: Session = Depends(get_db)):
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    bundle = BundleRepository(db).find_by_serial(normalize_serial(serial))
    if bundle is None:
        return redirect_to("/logistique", msg="Bundle introuvable.")
    settings_repo = AppSettingRepository(db)
    column_repo = TableColumnLayoutRepository(db)
    default_bundle_columns = TableColumnLayoutRepository.bundle_product_columns(settings_repo.ui_texts())
    bundle_columns = column_repo.get_columns(
        user.id,
        TableColumnLayoutRepository.TABLE_BUNDLE_PRODUCTS,
        default_bundle_columns,
    )
    return render(
        request,
        "logistique/bundle.html",
        {
            "title": f"Bundle {bundle['serial']}",
            "user": user,
            "role": user.role,
            "is_admin": user.role in ADMIN_ROLES,
            "message": msg,
            "bundle": bundle,
            "bundle_public_url": _bundle_public_url(db, bundle["serial"]),
            "available_bundle_columns": column_repo.get_column_preferences(
                user.id,
                TableColumnLayoutRepository.TABLE_BUNDLE_PRODUCTS,
                default_bundle_columns,
            ),
            "bundle_columns": bundle_columns,
        },
    )


@router.get("/logistique/bundle/{serial}/qr.svg", name="logistique_bundle_qr")
async def logistique_bundle_qr(request: Request, serial: str, db: Session = Depends(get_db)):
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    clean = normalize_serial(serial)
    bundle = BundleRepository(db).find_by_serial(clean)
    if bundle is None:
        return Response("Bundle introuvable.", status_code=404, media_type="text/plain")
    img = qrcode.make(_bundle_public_url(db, clean), image_factory=qrcode.image.svg.SvgImage)
    buffer = io.BytesIO()
    img.save(buffer)
    return Response(buffer.getvalue(), media_type="image/svg+xml")


@router.get("/logistique/bundle/{serial}/label.pdf", name="logistique_bundle_label")
async def logistique_bundle_label(
    request: Request, serial: str, copies: str = "1", db: Session = Depends(get_db)
):
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    clean = normalize_serial(serial)
    bundle = BundleRepository(db).find_by_serial(clean)
    if bundle is None:
        return Response("Bundle introuvable.", status_code=404, media_type="text/plain")
    copies_n = max(1, min(filter_int(copies) or 1, 8))
    bundle_serial = bundle["serial"]
    pdf_bytes = bundle_label_pdf(
        bundle_serial,
        bundle.get("label") or "",
        bundle.get("item_count") or 0,
        _bundle_public_url(db, clean),
        copies=copies_n,
    )
    ProductLogger(db).log(
        user,
        bundle_serial,
        "bundle_label_exported",
        None,
        {"format": "Avery J8165", "copies": copies_n},
    )
    db.commit()
    filename = f"bundle-{bundle_serial}-J8165.pdf"
    return Response(
        pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
