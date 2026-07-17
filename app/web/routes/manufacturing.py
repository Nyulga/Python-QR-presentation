"""Routes HTML : fiche fin de fabrication et entree en stock."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse, Response

from app.application.manufacturing import (
    creer_bundle_fin_fab,
    mettre_en_stock,
    supprimer_fiche_fabrication,
    valider_fiches_fabrication,
)
from app.core.database import get_db
from app.core.security import normalize_serial, verify_csrf
from app.core.templating import render
from app.domain.constants import ADMIN_ROLES
from app.domain.labels import manufacturing_finish_sheet_pdf
from app.domain.repositories import (
    CategoryRepository,
    ManufacturingSheetRepository,
    ProductFieldRepository,
    ProductRepository,
    ReferenceRepository,
)
from app.application.reference_labels import attach_reference_labels
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import filter_int, redirect_to

MANUFACTURING_SHEETS_PER_PAGE = 100

router = APIRouter()

MANUFACTURING_PER_PAGE = 50


def _selected_serials(values: list[object]) -> list[str]:
    serials = [normalize_serial(value) for value in values]
    return list(dict.fromkeys(serial for serial in serials if serial))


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
    user = require_web_user(request, db, permission="scan.utiliser")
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
    user = require_web_user(request, db, permission="scan.utiliser")
    if isinstance(user, RedirectResponse):
        return user

    serials = _selected_serials(form.getlist("serial[]"))
    if not serials:
        return redirect_to("/fin-fabrication", msg="Aucun produit selectionne.")

    # Validation + finalisation + fiche persistée + commit : couche application.
    result = valider_fiches_fabrication(db, form, user, serials)
    msg = f"{result.saved} fiche(s) fin de fabrication validee(s)."
    if result.sheet_serial:
        msg += f" Fiche {result.sheet_serial} creee."
    if result.errors:
        msg += f" Erreurs : {' | '.join(result.errors)}"
    return redirect_to("/fin-fabrication", msg=msg)


@router.get("/fin-fabrication/fiches", name="manufacturing_sheets")
async def manufacturing_sheets(
    request: Request,
    q: str = "",
    msg: str = "",
    db: Session = Depends(get_db),
):
    """Onglet de consultation/recherche des fiches de fin de fabrication."""

    user = require_web_user(request, db, permission="scan.utiliser")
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

    user = require_web_user(request, db, permission="scan.utiliser")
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
    user = require_web_user(request, db, permission="fabrication.valider")
    if isinstance(user, RedirectResponse):
        return user
    info = supprimer_fiche_fabrication(db, user, serial)
    if info is None:
        return redirect_to("/fin-fabrication/fiches", msg="Fiche introuvable.")
    return redirect_to("/fin-fabrication/fiches", msg=f"Fiche {info['serial']} supprimee.")


@router.post("/fin-fabrication/stock", name="manufacturing_stock_save")
async def manufacturing_stock_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="scan.utiliser")
    if isinstance(user, RedirectResponse):
        return user

    serials = _selected_serials(form.getlist("serial[]"))
    if not serials:
        return redirect_to("/fin-fabrication", msg="Aucun produit selectionne pour entree en stock.")

    # Contrôles d'éligibilité + enregistrement champs + mise en stock + commit : application.
    count, errors = mettre_en_stock(db, form, user, serials)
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
    user = require_web_user(request, db, permission="scan.utiliser")
    if isinstance(user, RedirectResponse):
        return user

    serials = _selected_serials(form.getlist("serial[]"))
    if not serials:
        return redirect_to("/fin-fabrication", msg="Aucun produit sélectionné pour le bundle.")
    label = str(form.get("bundle_label", "")).strip()[:150]

    # Éligibilité + champs + création bundle + mise en stock + commit : couche application.
    result = creer_bundle_fin_fab(db, form, user, serials, label)
    suffix = f" Erreurs : {' | '.join(result.errors)}" if result.errors else ""
    if result.statut == "aucun_valide":
        return redirect_to("/fin-fabrication", msg=f"Aucun produit valide pour le bundle.{suffix}")
    if result.statut == "echec_creation":
        return redirect_to("/fin-fabrication", msg="Creation du bundle impossible.")
    return redirect_to(
        f"/logistique/bundle/{result.bundle_serial}",
        msg=f"Bundle {result.bundle_serial} cree — {result.count} produit(s) en stock.{suffix}",
    )
