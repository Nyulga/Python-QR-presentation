"""Routes HTML : produits (liste, fiche, attributs, historique)."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.core.auth import current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    is_valid_serial,
    normalize_serial,
    verify_csrf,
)
from app.core.templating import render, route_path
from app.domain.constants import (
    QUALITY_OK,
    QUALITY_RESULT_LABELS,
    UNASSIGNED_PRODUCT,
)
from app.domain.repositories import (
    AppSettingRepository,
    BundleRepository,
    CategoryRepository,
    ProductFieldRepository,
    ProductLogger,
    ProductRepository,
    QualityControlRepository,
    ReferenceRepository,
    TableColumnLayoutRepository,
    product_dict,
)
from app.domain.public_mirror import read_public_assets, read_public_product
from app.domain.services import RolePolicy

from app.application.product import (
    enregistrer_colonnes_produits,
    mettre_produit_corbeille,
    reinitialiser_colonnes_produits,
    resoudre_alerte_produit,
)
from app.application.product_export import (
    collect_product_print_rows,
    column_headers,
    data_columns,
    iter_product_export_cells,
    resolve_visible_product_columns,
)
from app.application.reference_labels import attach_reference_labels
from app.web.routes.access_control import _public_feature_requires_login, _remember_login_redirect, require_web_user
from app.web.routes.routing import filter_int, redirect_to
from app.web.routes.rules_context import resolve_rules_family_context
from app.web.routes.xls_export import xls_streaming_response

router = APIRouter()
settings = get_settings()

PRODUCTS_PER_PAGE = 100
# Vue imprimable : borne de sécurité (mémoire NAS) — au-delà, l'écran invite à
# affiner les filtres ou à utiliser l'export XLS (non borné, en flux).
PRODUCTS_PRINT_MAX_ROWS = 5000


@router.get("/product", name="product_show")
async def product_show(request: Request, sn: str = "", db: Session = Depends(get_db)):
    serial = normalize_serial(sn)
    user = current_user(request, db)
    if not user and settings.mirror_database_url:
        mirror_product = read_public_product(serial)
        product_family_id = int((mirror_product or {}).get("product_family_id") or 0)
        login_error = request.session.pop("login_error", "")
        return render(
            request,
            "product/show.html",
            {
                "title": "Fiche produit publique",
                "serial": serial,
                "product": mirror_product,
                "public_assets": read_public_assets(product_family_id, mirror_product),
                "mirror_public": True,
                "user": None,
                "role": None,
                "login_error": login_error,
            },
        )
    if not user and _public_feature_requires_login(settings.public_qr_enabled, settings.require_authentication):
        _remember_login_redirect(request, route_path("/product", sn=serial))
        return redirect_to("/")

    products_repo = ProductRepository(db)
    product = products_repo.find_active_by_serial(serial) if serial else None
    # Fiche interne enrichie (v2.21.x) : détail produit + contrôle qualité +
    # champs perso (globaux + spécifiques du sous-ensemble) + traçabilité.
    detail = products_repo.detail_by_serial(serial) if product else None
    quality = QualityControlRepository(db).find_by_serial(serial) if product else None
    product_logs = ProductLogger(db).recent_for_serial(serial, 12) if product else []
    field_repo = ProductFieldRepository(db)
    fiche_fields: list[Any] = []
    field_values: dict[int, str] = {}
    if product:
        # Deux niveaux : globaux + spécifiques du sous-ensemble (communs) + ceux
        # propres à la référence du produit (v2.33.0).
        fiche_fields = field_repo.active_fields(
            None, product.sous_ensemble_id, product.reference_id
        )
        field_values = field_repo.values_for_product(product.id)
    login_error = request.session.pop("login_error", "")
    return render(
        request,
        "product/show.html",
        {
            "title": "Fiche produit",
            "serial": serial,
            "product": detail or product_dict(product),
            "quality_control": quality,
            "product_logs": product_logs,
            "fiche_fields": fiche_fields,
            "field_values": field_values,
            "quality_ok": QUALITY_OK,
            "quality_labels": QUALITY_RESULT_LABELS,
            "user": user,
            "role": user.role if user else None,
            "login_error": login_error,
        },
    )


@router.get("/products", name="products")
async def products(
    request: Request,
    msg: str = "",
    q: str = "",
    product_family: str = "",
    product_type: str = "",
    reference: str = "",
    page: int = 1,
    view: str = "",
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, permission="produits.consulter")
    if isinstance(user, RedirectResponse):
        return user
    # Vue "bundles" : l'onglet Produits permet aussi de consulter les bundles
    # créés (accès direct, sans passer par la page Logistique). (v2.4.0)
    bundles_view = str(view or "").strip().lower() == "bundles"
    settings_repo = AppSettingRepository(db)
    field_repo = ProductFieldRepository(db)
    products_repo = ProductRepository(db)
    search_query = str(q or "").strip()[:100]
    product_family_filter = filter_int(product_family)
    product_type_filter = filter_int(product_type)
    reference_filter = filter_int(reference)
    total_products = products_repo.count_active_filtered(
        search_query,
        product_type_filter,
        product_family_filter,
        reference_filter,
    )
    total_pages = max(1, (total_products + PRODUCTS_PER_PAGE - 1) // PRODUCTS_PER_PAGE)
    current_page = min(max(int(page or 1), 1), total_pages)
    offset = (current_page - 1) * PRODUCTS_PER_PAGE
    product_rows = products_repo.active_list(
        search_query,
        PRODUCTS_PER_PAGE,
        offset,
        product_type_filter,
        product_family_filter,
        reference_filter,
    )
    # Colonnes « Réf » / « Désignation » (v2.34.0) : enrichit les lignes (qui ne
    # portent que reference_id) avec le code + la désignation de la référence.
    attach_reference_labels(db, product_rows)
    custom_fields = field_repo.table_fields()
    product_labels = settings_repo.product_field_labels()
    default_product_columns = TableColumnLayoutRepository.product_columns(
        product_labels,
        custom_fields,
        settings_repo.ui_texts(),
    )
    column_repo = TableColumnLayoutRepository(db)
    product_columns = column_repo.get_columns(
        user.id,
        TableColumnLayoutRepository.TABLE_PRODUCTS,
        default_product_columns,
    )
    return render(
        request,
        "product/list.html",
        {
            "title": "Liste des produits",
            "user": user,
            "message": msg,
            "bundles_view": bundles_view,
            "bundles": BundleRepository(db).list_bundles(200) if bundles_view else [],
            "products": product_rows,
            "product_labels": product_labels,
            "custom_fields": custom_fields,
            "available_product_columns": column_repo.get_column_preferences(
                user.id,
                TableColumnLayoutRepository.TABLE_PRODUCTS,
                default_product_columns,
            ),
            "product_columns": product_columns,
            "query": search_query,
            "product_type_filter": product_type_filter,
            "product_family_filter": product_family_filter,
            "reference_filter": reference_filter,
            "reference_tree": ReferenceRepository(db).by_category_map(include_inactive=False),
            "product_family_options": CategoryRepository(db).family_rows(),
            "product_type_options": CategoryRepository(db).operator_categories(),
            "product_categories": CategoryRepository(db).category_payload(),
            "page": current_page,
            "per_page": PRODUCTS_PER_PAGE,
            "total_pages": total_pages,
            "total_products": total_products,
            "has_previous_page": current_page > 1,
            "has_next_page": current_page < total_pages,
            "previous_page": max(1, current_page - 1),
            "next_page": min(total_pages, current_page + 1),
            "custom_values_by_product": field_repo.values_for_products(
                [int(row["id"]) for row in product_rows]
            ),
        },
    )


@router.get("/products/export", name="products_export")
async def products_export(
    request: Request,
    q: str = "",
    product_family: str = "",
    product_type: str = "",
    reference: str = "",
    db: Session = Depends(get_db),
):
    """Export XLS de la **vue produits filtrée** (mêmes filtres + colonnes qu'à l'écran).

    Reprend exactement les filtres de ``GET /products`` (décision Q1 : pas de
    nouveaux filtres) et les colonnes configurées par l'utilisateur. Généré en
    flux (aucune matérialisation de la liste, cf. audit A02).
    """
    user = require_web_user(request, db, permission="produits.exporter")
    if isinstance(user, RedirectResponse):
        return user
    search = str(q or "").strip()[:100]
    product_family_filter = filter_int(product_family)
    product_type_filter = filter_int(product_type)
    reference_filter = filter_int(reference)
    columns = data_columns(resolve_visible_product_columns(db, user.id))
    headers = column_headers(columns)
    rows = iter_product_export_cells(
        db,
        search,
        product_type_filter,
        product_family_filter,
        reference_filter,
        columns,
    )
    return xls_streaming_response("innled_qr_produits_filtres.xls", headers, rows)


@router.get("/products/print", name="products_print")
async def products_print(
    request: Request,
    q: str = "",
    product_family: str = "",
    product_type: str = "",
    reference: str = "",
    db: Session = Depends(get_db),
):
    """Vue imprimable de la **vue produits filtrée** (mêmes filtres + colonnes).

    Page épurée sans pagination + CSS ``@media print`` : l'utilisateur déclenche
    l'impression navigateur (bouton « Imprimer » ou Ctrl-P). Bornée à
    ``PRODUCTS_PRINT_MAX_ROWS`` pour la mémoire (décision Q2 : impression = vue
    navigateur, pas de PDF serveur).
    """
    user = require_web_user(request, db, permission="produits.exporter")
    if isinstance(user, RedirectResponse):
        return user
    search = str(q or "").strip()[:100]
    product_family_filter = filter_int(product_family)
    product_type_filter = filter_int(product_type)
    reference_filter = filter_int(reference)
    columns = data_columns(resolve_visible_product_columns(db, user.id))
    headers = column_headers(columns)
    rows, truncated = collect_product_print_rows(
        db,
        search,
        product_type_filter,
        product_family_filter,
        reference_filter,
        columns,
        PRODUCTS_PRINT_MAX_ROWS,
    )
    return render(
        request,
        "product/print.html",
        {
            "title": "Impression des produits",
            "user": user,
            "headers": headers,
            "rows": rows,
            "truncated": truncated,
            "row_count": len(rows),
            "max_rows": PRODUCTS_PRINT_MAX_ROWS,
            # Filtres courants, pour le lien « Retour » vers la liste.
            "query": search,
            "product_family_filter": product_family_filter,
            "product_type_filter": product_type_filter,
            "reference_filter": reference_filter,
        },
    )


@router.post("/products/columns", name="product_columns_save")
async def product_columns_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="produits.consulter")
    if isinstance(user, RedirectResponse):
        return user

    settings_repo = AppSettingRepository(db)
    defaults = TableColumnLayoutRepository.product_columns(
        settings_repo.product_field_labels(),
        ProductFieldRepository(db).table_fields(),
        settings_repo.ui_texts(),
    )
    if str(form.get("action", "")).strip() == "reset":
        reinitialiser_colonnes_produits(db, user)
        return redirect_to("/products", msg="Affichage du tableau reinitialise.")

    default_ids = {str(column["id"]) for column in defaults}
    visible_ids = {str(value) for value in form.getlist("column_visible[]")}
    ordered_ids = [
        str(value).strip()
        for value in form.getlist("column_id[]")
        if str(value).strip() in default_ids
    ]
    for column in defaults:
        column_id = str(column["id"])
        if column_id not in ordered_ids:
            ordered_ids.append(column_id)
    forced_visible = {"serial", "action"}
    raw_columns = [
        {
            "id": column_id,
            "visible": column_id in visible_ids or column_id in forced_visible,
        }
        for column_id in ordered_ids
    ]
    _layout, errors = enregistrer_colonnes_produits(db, user, raw_columns, defaults)
    if errors:
        return redirect_to("/products", msg="Colonnes invalides : " + " ".join(errors))
    return redirect_to("/products", msg="Affichage du tableau mis a jour.")


@router.post("/products/trash", name="product_trash")
async def product_trash(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="produits.corbeille")
    if isinstance(user, RedirectResponse):
        return user

    serial = normalize_serial(form.get("serial", ""))
    if not serial:
        return redirect_to("/products", msg="Numero de serie manquant.")

    count, _existed = mettre_produit_corbeille(db, user, serial)
    return redirect_to("/products", msg=f"{count} produit deplace dans la corbeille.")


@router.post("/alerts/product/resolve", name="product_alert_resolve")
async def product_alert_resolve(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="produits.modifier")
    if isinstance(user, RedirectResponse):
        return user
    try:
        alert_id = int(str(form.get("alert_id", "0") or "0"))
    except ValueError:
        alert_id = 0
    resolved, serial = resoudre_alerte_produit(db, user, alert_id)
    if resolved:
        return redirect_to("/admin", msg=f"Alerte {serial} marquee traitee.")
    return redirect_to("/admin", msg="Alerte introuvable.")


@router.get("/products/attributes", name="product_attributes")
async def product_attributes(
    request: Request,
    msg: str = "",
    product_family_id: int | str = 0,
    category_id: int | str = 0,
    reference_id: int | str = 0,
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, permission="produits.modifier")
    if isinstance(user, RedirectResponse):
        return user
    settings_repo = AppSettingRepository(db)
    product_labels = settings_repo.product_field_labels()
    system_options = settings_repo.product_system_field_options()
    system_stages = settings_repo.product_system_field_stages()
    field_repo = ProductFieldRepository(db)
    categories_repo = CategoryRepository(db)
    rules_ctx = resolve_rules_family_context(
        categories_repo, product_family_id, ReferenceRepository(db)
    )

    # Sous-ensemble sélectionné (bloc « Informations spécifiques »). Doit appartenir
    # à la famille courante ; à défaut le premier sous-ensemble, sinon aucun.
    selected_family_id = rules_ctx["rules_selected_family_id"]
    family_subsets = rules_ctx["rules_subsets_by_family"].get(selected_family_id, [])
    subset_ids = {int(s["id"]) for s in family_subsets}
    selected_subset_id = filter_int(category_id)
    if selected_subset_id not in subset_ids:
        selected_subset_id = int(family_subsets[0]["id"]) if family_subsets else 0
    selected_subset = next(
        (s for s in family_subsets if int(s["id"]) == selected_subset_id), None
    )

    global_fields = field_repo.global_fields()
    # Deux niveaux (v2.33.0) : les champs spécifiques d'un sous-ensemble se
    # répartissent en COMMUNS (reference_id NULL, partagés par toutes ses
    # références) et PROPRES à une référence (reference_id renseigné).
    all_specific_fields = (
        field_repo.fields_for_category(selected_subset_id) if selected_subset_id else []
    )
    specific_fields = [f for f in all_specific_fields if not f.get("reference_id")]
    reference_fields_by_id: dict[int, list[dict[str, Any]]] = {}
    for field in all_specific_fields:
        rid = field.get("reference_id")
        if rid:
            reference_fields_by_id.setdefault(int(rid), []).append(field)

    # Référence sélectionnée pour l'aperçu cumulé (Lot C) : param ``reference_id``
    # sinon la première référence ACTIVE du sous-ensemble (à défaut la première,
    # sinon aucune). L'aperçu de droite cumule les infos communes du sous-ensemble
    # et les infos PROPRES à cette référence.
    sub_references = rules_ctx["references_by_category"].get(selected_subset_id, [])
    ref_ids = {int(r["id"]) for r in sub_references}
    selected_reference_id = filter_int(reference_id)
    if selected_reference_id not in ref_ids:
        active_refs = [r for r in sub_references if r.get("is_active")]
        fallback = active_refs[0] if active_refs else (sub_references[0] if sub_references else None)
        selected_reference_id = int(fallback["id"]) if fallback else 0
    selected_reference = next(
        (r for r in sub_references if int(r["id"]) == selected_reference_id), None
    )

    # Correctif UI v1.2.1 : plus de fenêtre dédiée — chaque carte article porte
    # les 4 champs (code/désignation article + code/désignation de la
    # COMMERCIALE liée) et les sections « Plaque signalétique » / « Publication
    # publique », qui lisent/écrivent les données de la COMMERCIALE. Chargements
    # groupés (jamais de N+1 dans la boucle des cartes) + nombre d'articles par
    # commerciale (hint « partagée par N »).
    from sqlalchemy import func, select

    from app.application.catalogue import (
        champs_perso_applicables_par_commerciale,
        publication_par_commerciale,
    )
    from app.domain.models import Reference
    from app.domain.repositories import CommercialReferenceRepository, NameplateRepository

    commercial_by_reference = CommercialReferenceRepository(db).codes_by_article_reference_ids(
        list(ref_ids)
    )
    commercial_ids = sorted({int(c["id"]) for c in commercial_by_reference.values()})
    commercial_usage: dict[int, int] = {cid: 0 for cid in commercial_ids}
    if commercial_ids:
        usage_rows = db.execute(
            select(Reference.commercial_reference_id, func.count())
            .where(Reference.commercial_reference_id.in_(commercial_ids))
            .group_by(Reference.commercial_reference_id)
        ).all()
        commercial_usage.update({int(cid): int(count) for cid, count in usage_rows})
    nameplate_specs_by_commercial = NameplateRepository(db).specs_by_commercial_reference_ids(
        commercial_ids
    )
    publication_by_commercial = publication_par_commerciale(
        db, commercial_ids, champs_perso_applicables_par_commerciale(db, commercial_ids)
    )

    # Aperçu fictif : lignes système toujours visibles + une ligne par champ
    # (global puis spécifique au sous-ensemble choisi). Le JS affiche/masque chaque
    # ligne selon la bascule « afficher sur la fiche ».
    # v2.34.2 : « Produit » (famille) et « Sous-ensemble » suivent la sélection ; le
    # n° de série est un exemple GÉNÉRIQUE (non lié à une famille). Statut / Client /
    # Date restent des exemples fixes (valeurs d'illustration).
    selected_family = rules_ctx.get("rules_selected_family") or {}
    preview_family = (
        (selected_subset or {}).get("family_name") or selected_family.get("name") or "—"
    )
    preview_serial = "SN000042"
    sheet_fixed_rows = [
        {"label": "Numero de serie", "value": preview_serial},
        {"label": "Produit", "value": preview_family},
        {"label": "Sous-ensemble", "value": selected_subset["nom"] if selected_subset else "—"},
    ]
    # Réf + Désignation mises en avant dans l'aperçu (Lot C).
    if selected_reference:
        sheet_fixed_rows.append(
            {"label": "Réf", "value": selected_reference["code"], "highlight": True}
        )
        sheet_fixed_rows.append(
            {
                "label": "Désignation",
                "value": selected_reference["designation"] or "—",
                "highlight": True,
            }
        )
    sheet_fixed_rows += [
        {"label": "Statut", "value": "Produit fabriqué"},
        {"label": "Client", "value": "Innled"},
        {"label": "Date fabrication", "value": "13/06/2026"},
    ]

    def _preview_row(field: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": int(field["id"]),
            "label": field["label"],
            "value": (field["options"][0] if field.get("options") else "Valeur exemple"),
            "is_active": bool(field.get("is_active")),
            "entry_stage": field.get("entry_stage", "general"),
        }

    return render(
        request,
        "product/attributes.html",
        {
            # INS-4 : titre d'onglet aligne sur l'entree de menu et le bandeau.
            "title": "References et fiche interne",
            "user": user,
            "role": user.role,
            "message": msg,
            **rules_ctx,
            "rules_active_tab": "internal",
            "product_labels": product_labels,
            "system_attribute_fields": [
                {
                    "key": key,
                    "label": product_labels.get(key, key),
                    "options": system_options.get(key, []),
                    "stage": system_stages.get(key, "general"),
                }
                for key in AppSettingRepository.SYSTEM_ATTRIBUTE_KEYS
            ],
            "system_field_stages": list(AppSettingRepository.SYSTEM_FIELD_STAGES),
            "global_attribute_classes": global_fields,
            "specific_attribute_classes": specific_fields,
            "reference_fields_by_id": reference_fields_by_id,
            "commercial_by_reference": commercial_by_reference,
            "commercial_usage": commercial_usage,
            "nameplate_specs_by_commercial": nameplate_specs_by_commercial,
            "publication_by_commercial": publication_by_commercial,
            "family_subsets": family_subsets,
            "selected_subset_id": selected_subset_id,
            "selected_subset": selected_subset,
            "selected_reference": selected_reference,
            "selected_reference_id": selected_reference_id,
            "preview_family": preview_family,
            "preview_serial": preview_serial,
            "sheet_fixed_rows": sheet_fixed_rows,
            "sheet_global_rows": [_preview_row(f) for f in global_fields],
            "sheet_specific_rows": [_preview_row(f) for f in specific_fields],
            "sheet_reference_rows": [
                _preview_row(f) for f in reference_fields_by_id.get(selected_reference_id, [])
            ],
        },
    )


@router.get("/products/create", name="product_create")
async def product_create(
    request: Request,
    sn: str = "",
    msg: str = "",
    product_family_id: int | str = 0,
    db: Session = Depends(get_db),
):
    serial = normalize_serial(sn)
    # Cas dynamique : scanner un n° existant pour l'affecter = opération d'atelier
    # (scan.utiliser) ; créer un produit sans n° de série = acte d'administration
    # (produits.creer). Deux permissions distinctes pour le même point d'entrée.
    required_permission = "scan.utiliser" if serial else "produits.creer"
    user = require_web_user(request, db, permission=required_permission)
    if isinstance(user, RedirectResponse):
        return user

    products = ProductRepository(db)
    categories = CategoryRepository(db)
    field_repo = ProductFieldRepository(db)
    quality_controls = QualityControlRepository(db)
    settings_repo = AppSettingRepository(db)
    policy = RolePolicy(user.role)
    product = products.find_active_by_serial(serial) if serial else None
    product_detail = products.detail_by_serial(serial) if product else None
    product_labels = settings_repo.product_field_labels()
    system_options = settings_repo.product_system_field_options()
    today = date.today()
    today_iso = today.isoformat()
    year_start_iso = today.replace(month=1, day=1).isoformat()
    raw_date_fab = str((product_detail or {}).get("date_fab") or "")
    date_fab_value = (
        raw_date_fab
        if len(raw_date_fab) == 10 and raw_date_fab[4] == "-" and raw_date_fab[7] == "-"
        else today_iso
    )
    return render(
        request,
        "product/create.html",
        {
            "title": "Referentiel produits",
            "today_iso": today_iso,
            "year_start_iso": year_start_iso,
            "date_fab_value": date_fab_value,
            "user": user,
            "role": user.role,
            "message": msg,
            "article_catalog_mode": not serial,
            "serial_recherche": serial,
            "product": product_detail,
            "product_labels": product_labels,
            "system_attribute_fields": [
                {
                    "key": key,
                    "label": product_labels.get(key, key),
                    "options": system_options.get(key, []),
                }
                for key in AppSettingRepository.SYSTEM_ATTRIBUTE_KEYS
            ],
            "custom_fields": field_repo.active_fields("general"),
            # Champs spécifiques saisis/affichés sur la fiche (toutes étapes) :
            # communs au sous-ensemble + propres à la référence du produit (deux
            # niveaux, v2.33.0). Un produit sans référence ne voit que les communs.
            "specific_custom_fields": (
                field_repo.active_specific_fields(
                    int(product_detail["sous_ensemble_id"]),
                    reference_id=int(product_detail.get("reference_id") or 0) or None,
                )
                if product_detail and product_detail.get("sous_ensemble_id")
                else []
            ),
            "specific_subset_name": (product_detail or {}).get("produit") if product_detail else "",
            "custom_values": field_repo.values_for_product(
                int(product_detail["id"]) if product_detail else None
            ),
            "quality_control": quality_controls.find_by_serial(serial) if product else None,
            "quality_ok": QUALITY_OK,
            "product_logs": ProductLogger(db).recent_for_serial(serial, 10) if product else [],
            "categories": policy.categories(categories),
            "product_families": categories.family_rows(),
            "product_categories": categories.all_rows(),
            "product_category_tree": categories.category_tree(),
            "unassigned_product": UNASSIGNED_PRODUCT,
            # Références pour la cascade d'affectation — nécessaires MÊME avec un n°
            # scanné (le bloc resolve_rules_family_context ci-dessous n'est ajouté
            # qu'en mode catalogue, sans n°).
            "references_by_category": ReferenceRepository(db).by_category_map(include_inactive=False),
            **(
                resolve_rules_family_context(categories, product_family_id, ReferenceRepository(db))
                if not serial
                else {}
            ),
            "rules_active_tab": "structure",
        },
    )


@router.get("/products/history", name="product_history")
async def product_history(request: Request, sn: str = "", db: Session = Depends(get_db)):
    user = require_web_user(request, db, permission="produits.consulter")
    if isinstance(user, RedirectResponse):
        return user
    serial = normalize_serial(sn)
    if not serial or not is_valid_serial(serial):
        raise HTTPException(status_code=400, detail="Numero de serie invalide.")
    product = ProductRepository(db).detail_by_serial(serial)
    logs = ProductLogger(db).recent_for_serial(serial, 100)
    quality_history = QualityControlRepository(db).history_for_serial(serial, 100)
    return render(
        request,
        "product/history.html",
        {
            "title": "Historique produit",
            "user": user,
            "serial": serial,
            "product": product,
            "logs": logs,
            "quality_history": quality_history,
        },
    )
