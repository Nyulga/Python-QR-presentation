"""Routes HTML : fiche fin de fabrication et entree en stock."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse, Response

from app.core.database import get_db
from app.core.security import normalize_serial, verify_csrf
from app.core.templating import render
from app.domain.constants import ADMIN_ROLES, FINISHED_MANUFACTURING_STATUS, SCAN_ROLES, STOCK_LOCATION
from app.domain.labels import manufacturing_finish_sheet_pdf
from app.domain.repositories import (
    BundleRepository,
    CategoryRepository,
    ManufacturingSheetRepository,
    ProductFieldRepository,
    ProductLogger,
    ProductRepository,
    ReferenceRepository,
    product_dict,
)
from app.web.routes.common import (
    attach_reference_labels,
    filter_int,
    redirect_to,
    require_web_user,
)

MANUFACTURING_SHEETS_PER_PAGE = 100


def _sheet_entry(
    row: dict[str, Any],
    serial: str,
    date_fab: str,
    ordre_fabrication: str,
    field_ids: list[int],
    values: dict[int, str],
) -> dict[str, Any]:
    """Construit une ligne d'instantane pour la fiche persistee."""

    return {
        "serial": serial,
        "product_family": row.get("product_family") or "",
        "sous_ensemble": row.get("produit") or "",
        # Réf + Désignation figées dans l'instantané → colonnes obligatoires du PDF.
        "reference_code": row.get("reference_code") or "",
        "reference_designation": row.get("reference_designation") or "",
        "date_fab": date_fab,
        "ordre_fabrication": ordre_fabrication,
        "values": {str(fid): str(values.get(fid, "") or "") for fid in field_ids},
    }

router = APIRouter()

MANUFACTURING_PER_PAGE = 50


def _selected_serials(values: list[object]) -> list[str]:
    serials = [normalize_serial(value) for value in values]
    return list(dict.fromkeys(serial for serial in serials if serial))


def _field_value(form: Any, field: dict[str, Any], base_name: str) -> str:
    if field.get("field_type") == "select" and field.get("options"):
        selected = str(form.get(f"{base_name}_select", "")).strip()
        if selected == "__manual__":
            selected = str(form.get(f"{base_name}_manual", "")).strip()
        return selected
    return str(form.get(base_name, "")).strip()


def _custom_values_for_product(
    form: Any,
    fields: list[dict[str, Any]],
    serial: str,
    *,
    row_prefix: str = "custom_field",
    batch_prefix: str = "batch_custom_field",
) -> dict[int, str]:
    values: dict[int, str] = {}
    for field in fields:
        field_id = int(field["id"])
        batch_value = _field_value(form, field, f"{batch_prefix}_{field_id}")
        row_value = _field_value(form, field, f"{row_prefix}_{field_id}_{serial}")
        values[field_id] = batch_value or row_value
    return values


@router.get("/fin-fabrication", name="manufacturing_finish")
async def manufacturing_finish(
    request: Request,
    q: str = "",
    product_family: str = "",
    product_type: str = "",
    reference: str = "",
    page: int = 1,
    msg: str = "",
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    products = ProductRepository(db)
    categories_repo = CategoryRepository(db)
    field_repo = ProductFieldRepository(db)
    search_query = str(q or "").strip()[:100]
    product_family_filter = filter_int(product_family)
    product_type_filter = filter_int(product_type)
    reference_filter = filter_int(reference)

    total_pending = products.count_manufacturing_sheet_candidates(
        search_query, product_type_filter, product_family_filter, reference_filter
    )
    total_ready_stock = products.count_ready_for_stock(
        search_query, product_type_filter, product_family_filter, reference_filter
    )
    total_pages = max(1, (max(total_pending, total_ready_stock) + MANUFACTURING_PER_PAGE - 1) // MANUFACTURING_PER_PAGE)
    current_page = min(max(int(page or 1), 1), total_pages)
    offset = (current_page - 1) * MANUFACTURING_PER_PAGE
    pending_rows = products.manufacturing_sheet_candidates_filtered(
        search_query,
        product_type_filter,
        product_family_filter,
        MANUFACTURING_PER_PAGE,
        offset,
        reference_filter,
    )
    ready_stock_rows = products.ready_for_stock_filtered(
        search_query,
        product_type_filter,
        product_family_filter,
        MANUFACTURING_PER_PAGE,
        offset,
        reference_filter,
    )
    # Colonnes Référence + Désignation des deux tableaux (v2.54.0).
    attach_reference_labels(db, pending_rows)
    attach_reference_labels(db, ready_stock_rows)
    all_product_ids = [int(row["id"]) for row in pending_rows + ready_stock_rows]
    custom_values = field_repo.values_for_products(all_product_ids)
    # Champs perso SPECIFIQUES au sous-ensemble, par produit (v2.23.5) : affiches
    # par ligne sur la fiche fin de fab (les globaux restent dans production_fields).
    # Deux niveaux (v2.33.0) : les champs propres à la référence du produit
    # s'ajoutent aux communs du sous-ensemble → cache par (sous-ensemble, référence).
    _spec_cache: dict[tuple[int, int], list] = {}

    def _specific_production(row: dict) -> list:
        cat = int(row.get("sous_ensemble_id") or 0)
        if not cat:
            return []
        ref = int(row.get("reference_id") or 0)
        key = (cat, ref)
        if key not in _spec_cache:
            _spec_cache[key] = field_repo.active_specific_fields(
                cat, "production", reference_id=ref or None
            )
        return _spec_cache[key]

    specific_production_by_product = {
        int(row["id"]): _specific_production(row) for row in pending_rows
    }
    # Filtre sur UNE référence → champs spécifiques (production) de cette réf en
    # saisie PAR LOT, à côté d'ordre de fabrication (v2.55.0).
    batch_specific_fields: list = []
    if reference_filter:
        ref = ReferenceRepository(db).by_id(reference_filter)
        if ref and ref.get("sous_ensemble_id"):
            batch_specific_fields = field_repo.active_specific_fields(
                int(ref["sous_ensemble_id"]), "production", reference_id=reference_filter
            )
    today_iso = date.today().isoformat()
    return render(
        request,
        "manufacturing/finish.html",
        {
            "title": "Fin fabrication",
            "user": user,
            "role": user.role,
            "is_admin": user.role in ADMIN_ROLES,
            "message": msg,
            "query": search_query,
            "product_family_filter": product_family_filter,
            "product_type_filter": product_type_filter,
            "reference_filter": reference_filter,
            "reference_tree": ReferenceRepository(db).by_category_map(include_inactive=False),
            "product_family_options": categories_repo.family_rows(),
            "product_categories": categories_repo.category_payload(),
            "pending_products": pending_rows,
            "ready_stock_products": ready_stock_rows,
            "production_fields": field_repo.active_fields("production"),
            "logistique_fields": field_repo.active_fields("logistique"),
            "specific_production_by_product": specific_production_by_product,
            "batch_specific_fields": batch_specific_fields,
            "custom_values": custom_values,
            "today_iso": today_iso,
            "page": current_page,
            "per_page": MANUFACTURING_PER_PAGE,
            "total_pages": total_pages,
            "total_pending": total_pending,
            "total_ready_stock": total_ready_stock,
            "has_previous_page": current_page > 1,
            "has_next_page": current_page < total_pages,
            "previous_page": max(1, current_page - 1),
            "next_page": min(total_pages, current_page + 1),
        },
    )


@router.post("/fin-fabrication/save", name="manufacturing_finish_save")
async def manufacturing_finish_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    serials = _selected_serials(form.getlist("serial[]"))
    if not serials:
        return redirect_to("/fin-fabrication", msg="Aucun produit selectionne.")

    products = ProductRepository(db)
    field_repo = ProductFieldRepository(db)
    logger = ProductLogger(db)
    production_fields = field_repo.active_fields("production")
    rows_by_serial = {row["serial"]: row for row in products.active_by_serials(serials)}
    # Réf + Désignation (colonnes obligatoires du PDF) : les lignes portent
    # reference_id → on résout code + désignation en un appel groupé.
    attach_reference_labels(db, list(rows_by_serial.values()))
    # Colonnes du PDF « Fiche de fin de fabrication » = champs GLOBAUX + champs
    # SPÉCIFIQUES marqués « afficher dans la fiche » (show_in_manufacturing_sheet),
    # pour les sous-ensembles présents dans la sélection. Opt-in : par défaut aucun
    # spécifique. (toggle récupéré de feat/batch-specific-sheet-fields)
    # Portée référence (v2.48.0) : on résout par (sous-ensemble, référence) du produit
    # afin d'inclure aussi les champs PROPRES à la référence marqués « afficher »
    # (pas seulement les champs communs du sous-ensemble, reference_id NULL).
    sheet_specific_fields: list[dict[str, Any]] = []
    _seen_sheet_ids: set[int] = set()
    _sheet_spec_cache: dict[tuple[int, int], list] = {}
    for _row in rows_by_serial.values():
        _cat = int(_row.get("sous_ensemble_id") or 0)
        if not _cat:
            continue
        _ref = int(_row.get("reference_id") or 0)
        _key = (_cat, _ref)
        if _key not in _sheet_spec_cache:
            _sheet_spec_cache[_key] = [
                f
                for f in field_repo.active_specific_fields(_cat, "production", _ref or None)
                if f.get("show_in_manufacturing_sheet")
            ]
        for f in _sheet_spec_cache[_key]:
            if int(f["id"]) not in _seen_sheet_ids:
                sheet_specific_fields.append(f)
                _seen_sheet_ids.add(int(f["id"]))
    sheet_fields = production_fields + sheet_specific_fields
    field_ids = [int(field["id"]) for field in sheet_fields]
    saved = 0
    errors: list[str] = []
    validated_entries: list[dict[str, Any]] = []
    batch_date = str(form.get("batch_date_fab", "")).strip()
    batch_order = str(form.get("batch_ordre_fabrication", "")).strip()

    for serial in serials:
        row = rows_by_serial.get(serial)
        if not row:
            errors.append(f"{serial} : produit introuvable.")
            continue
        date_fab = (batch_date or str(form.get(f"date_fab_{serial}", "")).strip())[:50]
        ordre_fabrication = (
            batch_order or str(form.get(f"ordre_fabrication_{serial}", "")).strip()
        )[:150]
        if not date_fab or not ordre_fabrication:
            errors.append(f"{serial} : date fabrication et ordre fabrication obligatoires.")
            continue
        old_product = products.find_active_by_serial(serial)
        old_snapshot = product_dict(old_product)
        # v2.2.0 : blocage si un champ obligatoire (rattache a l'etape
        # "fin de fabrication") n'est pas rempli. On accepte la valeur soumise
        # dans ce lot OU une valeur deja enregistree pour ce produit.
        # v2.19.0 : on inclut aussi les champs spécifiques au sous-ensemble du
        # produit (saisis sur la fiche) → eux aussi obligatoires en fin de fab.
        # v2.23.5 : on COLLECTE désormais ces champs spécifiques (en plus des
        # globaux) pour qu'ils soient enregistrés ET satisfassent le blocage
        # ci-dessous (sinon un champ spécifique obligatoire = deadlock).
        category_id = (old_product.sous_ensemble_id if old_product else None) or row.get("sous_ensemble_id")
        # Deux niveaux (v2.33.0) : inclure les champs propres à la référence du
        # produit → collectés ET exigés en fin de fab au même titre que les communs.
        reference_id = (old_product.reference_id if old_product else None) or row.get("reference_id")
        product_fields = production_fields + field_repo.active_specific_fields(
            category_id, "production", reference_id=reference_id
        )
        custom_values = _custom_values_for_product(form, product_fields, serial)
        missing = field_repo.missing_required_labels(
            "production",
            custom_values,
            field_repo.values_for_product(old_product.id) if old_product else {},
            category_id=category_id,
            reference_id=reference_id,
        )
        if missing:
            errors.append(f"{serial} : champ(s) obligatoire(s) a remplir : {', '.join(missing)}.")
            continue
        changed = products.finalize_manufacturing_sheet(serial, date_fab, ordre_fabrication, user)
        if not changed:
            errors.append(f"{serial} : fiche non validee, verifie que le controle qualite est OK.")
            continue
        db.flush()
        product = products.find_active_by_serial(serial)
        custom_old, custom_new, custom_changed = (
            field_repo.save_values(product.id, custom_values, user)
            if product and custom_values
            else ({}, {}, False)
        )
        db.flush()
        logger.log(user, serial, "manufacturing_sheet_completed", old_snapshot, products.find_active_by_serial(serial))
        if custom_changed:
            logger.log(user, serial, "custom_fields_updated", custom_old, custom_new)
        # Instantane pour la fiche persistee : valeurs finales enregistrees.
        final_values = field_repo.values_for_product(product.id) if product else {}
        validated_entries.append(
            _sheet_entry(row, serial, date_fab, ordre_fabrication, field_ids, final_values)
        )
        saved += 1

    # v2.6.0 : la validation cree AUSSI la fiche de fin de fabrication persistee
    # (snapshot du lot reellement valide), consultable dans l'onglet dedie.
    sheet_serial = ""
    if validated_entries:
        sheet = ManufacturingSheetRepository(db).create_from_entries(
            fields=sheet_fields,
            entries=validated_entries,
            user=user,
            ordre_fabrication=batch_order,
            date_fab=batch_date,
        )
        if sheet is not None:
            sheet_serial = sheet.serial
            logger.log(
                user,
                sheet_serial,
                "manufacturing_sheet_created",
                None,
                {"count": len(validated_entries), "ordre_fabrication": batch_order},
            )

    db.commit()
    msg = f"{saved} fiche(s) fin de fabrication validee(s)."
    if sheet_serial:
        msg += f" Fiche {sheet_serial} creee."
    if errors:
        msg += f" Erreurs : {' | '.join(errors)}"
    return redirect_to("/fin-fabrication", msg=msg)


@router.get("/fin-fabrication/fiches", name="manufacturing_sheets")
async def manufacturing_sheets(
    request: Request,
    q: str = "",
    msg: str = "",
    db: Session = Depends(get_db),
):
    """Onglet de consultation/recherche des fiches de fin de fabrication."""

    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    search_query = str(q or "").strip()[:100]
    sheets = ManufacturingSheetRepository(db).search(search_query, MANUFACTURING_SHEETS_PER_PAGE)
    return render(
        request,
        "manufacturing/sheets.html",
        {
            "title": "Fiches de fin de fabrication",
            "user": user,
            "role": user.role,
            "is_admin": user.role in ADMIN_ROLES,
            "message": msg,
            "query": search_query,
            "sheets": sheets,
        },
    )


@router.get("/fin-fabrication/fiches/{serial}.pdf", name="manufacturing_sheet_pdf")
async def manufacturing_sheet_pdf(request: Request, serial: str, db: Session = Depends(get_db)):
    """Regenere le PDF d'une fiche persistee a partir de son instantane fige."""

    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    clean = normalize_serial(serial)
    sheet = ManufacturingSheetRepository(db).find_by_serial(clean)
    if sheet is None:
        return redirect_to("/fin-fabrication/fiches", msg="Fiche introuvable.")

    created_at = sheet.get("created_at")
    generated_at = created_at.strftime("%d/%m/%Y %H:%M") if hasattr(created_at, "strftime") else ""
    pdf_bytes = manufacturing_finish_sheet_pdf(
        sheet["rows"],
        fields=sheet["fields"],
        sheet_serial=sheet["serial"],
        ordre_fabrication=sheet.get("ordre_fabrication") or "",
        date_fab=sheet.get("date_fab") or "",
        generated_by=sheet.get("created_by") or "",
        generated_at=generated_at,
    )
    filename = f"fiche-fin-fabrication-{sheet['serial']}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@router.post("/fin-fabrication/fiches/{serial}/delete", name="manufacturing_sheet_delete")
async def manufacturing_sheet_delete(request: Request, serial: str, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    clean = normalize_serial(serial)
    info = ManufacturingSheetRepository(db).delete(clean)
    if info is None:
        return redirect_to("/fin-fabrication/fiches", msg="Fiche introuvable.")
    ProductLogger(db).log(user, info["serial"], "manufacturing_sheet_deleted", info, None)
    db.commit()
    return redirect_to("/fin-fabrication/fiches", msg=f"Fiche {info['serial']} supprimee.")


@router.post("/fin-fabrication/stock", name="manufacturing_stock_save")
async def manufacturing_stock_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    serials = _selected_serials(form.getlist("serial[]"))
    if not serials:
        return redirect_to("/fin-fabrication", msg="Aucun produit selectionne pour entree en stock.")

    products = ProductRepository(db)
    field_repo = ProductFieldRepository(db)
    logger = ProductLogger(db)
    logistique_fields = field_repo.active_fields("logistique")
    rows_by_serial = {row["serial"]: row for row in products.active_by_serials(serials)}
    accepted: list[str] = []
    errors: list[str] = []

    for serial in serials:
        row = rows_by_serial.get(serial)
        if not row:
            errors.append(f"{serial} : produit introuvable.")
            continue
        if not row.get("date_fab") or not row.get("ordre_fabrication"):
            errors.append(f"{serial} : fiche fin de fabrication incomplete.")
            continue
        if row.get("statut") != FINISHED_MANUFACTURING_STATUS:
            errors.append(f"{serial} : statut fin de fabrication requis.")
            continue
        old_product = products.find_active_by_serial(serial)
        custom_values = _custom_values_for_product(
            form,
            logistique_fields,
            serial,
            row_prefix="stock_custom_field",
            batch_prefix="stock_batch_custom_field",
        )
        # NB v2.2.0 : les champs obligatoires de l'etape "logistique" ne sont PAS
        # exiges ici (l'entree en stock precede la phase logistique ; ces champs
        # se remplissent ensuite sur la page Logistique). Le blocage logistique est
        # applique a l'expedition/au bundle, comme le controle "client" existant.
        custom_old, custom_new, custom_changed = (
            field_repo.save_values(old_product.id, custom_values, user)
            if old_product and custom_values
            else ({}, {}, False)
        )
        if custom_changed:
            logger.log(user, serial, "custom_fields_updated", custom_old, custom_new)
        accepted.append(serial)

    count = products.set_emplacement(accepted, STOCK_LOCATION, user) if accepted else 0
    if count:
        logger.log(user, "*", "stock_entry", None, {"serials": accepted, "count": count})
    db.commit()
    suffix = f" Erreurs : {' | '.join(errors)}" if errors else ""
    return redirect_to("/fin-fabrication", msg=f"{count} produit(s) mis en stock.{suffix}")


@router.post("/fin-fabrication/bundle", name="manufacturing_bundle_create")
async def manufacturing_bundle_create(request: Request, db: Session = Depends(get_db)):
    """Regroupe des produits validés en bundle **et** les met en stock (v2.51.0).

    Alternative à l'« Entrée en stock » simple : même pré-requis (fiche fin de fab
    validée, statut « Produit fabriqué »), mais crée en plus un bundle (regroupement)
    identifié par un libellé libre. Contrairement à l'ancien bundle logistique, cela
    **n'expédie pas** : les produits partent en stock, groupés — l'expédition se fait
    ensuite via un bon de livraison en Logistique.
    """
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    serials = _selected_serials(form.getlist("serial[]"))
    if not serials:
        return redirect_to("/fin-fabrication", msg="Aucun produit sélectionné pour le bundle.")
    label = str(form.get("bundle_label", "")).strip()[:150]

    products = ProductRepository(db)
    field_repo = ProductFieldRepository(db)
    logger = ProductLogger(db)
    logistique_fields = field_repo.active_fields("logistique")
    rows_by_serial = {row["serial"]: row for row in products.active_by_serials(serials)}
    accepted: list[str] = []
    errors: list[str] = []

    for serial in serials:
        row = rows_by_serial.get(serial)
        if not row:
            errors.append(f"{serial} : produit introuvable.")
            continue
        if not row.get("date_fab") or not row.get("ordre_fabrication"):
            errors.append(f"{serial} : fiche fin de fabrication incomplete.")
            continue
        if row.get("statut") != FINISHED_MANUFACTURING_STATUS:
            errors.append(f"{serial} : statut fin de fabrication requis.")
            continue
        # Champs logistique éventuellement saisis (mêmes préfixes que l'entrée en
        # stock) : enregistrés s'ils sont fournis, non obligatoires ici.
        old_product = products.find_active_by_serial(serial)
        custom_values = _custom_values_for_product(
            form,
            logistique_fields,
            serial,
            row_prefix="stock_custom_field",
            batch_prefix="stock_batch_custom_field",
        )
        custom_old, custom_new, custom_changed = (
            field_repo.save_values(old_product.id, custom_values, user)
            if old_product and custom_values
            else ({}, {}, False)
        )
        if custom_changed:
            logger.log(user, serial, "custom_fields_updated", custom_old, custom_new)
        accepted.append(serial)

    if not accepted:
        suffix = f" Erreurs : {' | '.join(errors)}" if errors else ""
        return redirect_to("/fin-fabrication", msg=f"Aucun produit valide pour le bundle.{suffix}")

    bundle = BundleRepository(db).create_bundle(accepted, label, user)
    if bundle is None:
        return redirect_to("/fin-fabrication", msg="Creation du bundle impossible.")
    # Bundle en fin de fab : on GROUPE + on met en STOCK, sans expédier (v2.51.0).
    count = products.set_emplacement(accepted, STOCK_LOCATION, user)
    logger.log(
        user,
        bundle.serial,
        "bundle_created",
        None,
        {"products": accepted, "count": len(accepted), "label": label, "stocked": count},
    )
    db.commit()
    suffix = f" Erreurs : {' | '.join(errors)}" if errors else ""
    return redirect_to(
        f"/logistique/bundle/{bundle.serial}",
        msg=f"Bundle {bundle.serial} cree — {count} produit(s) en stock.{suffix}",
    )
