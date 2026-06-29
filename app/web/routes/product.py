"""Routes HTML : produits (liste, fiche, import, attributs, historique)."""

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
    ADMIN_ROLES,
    QUALITY_OK,
    QUALITY_RESULT_LABELS,
    SCAN_ROLES,
    UNASSIGNED_PRODUCT,
)
from app.domain.repositories import (
    AppSettingRepository,
    BundleRepository,
    CategoryRepository,
    ProductAlertRepository,
    ProductFieldRepository,
    ProductLogger,
    ProductRepository,
    QualityControlRepository,
    TableColumnLayoutRepository,
    product_dict,
)
from app.domain.public_mirror import read_public_assets, read_public_product
from app.domain.services import ProductCatalogService, ProductImportService, RolePolicy

from app.web.routes.common import (
    filter_int,
    redirect_to,
    require_web_user,
    resolve_rules_family_context,
    _remember_login_redirect,
    _public_feature_requires_login,
)

router = APIRouter()
settings = get_settings()

PRODUCTS_PER_PAGE = 100


def _product_settings_redirect(form: Any) -> str:
    target = str(form.get("redirect_to", "")).strip()
    if target in {"/products", "/products/attributes"}:
        return target
    return "/products/create"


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
        fiche_fields = field_repo.active_fields(None, product.sous_ensemble_id)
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
    page: int = 1,
    view: str = "",
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    is_admin = user.role in ADMIN_ROLES
    # Vue "bundles" : l'onglet Produits permet aussi de consulter les bundles
    # créés (accès direct, sans passer par la page Logistique). (v2.4.0)
    bundles_view = str(view or "").strip().lower() == "bundles"
    settings_repo = AppSettingRepository(db)
    field_repo = ProductFieldRepository(db)
    products_repo = ProductRepository(db)
    search_query = str(q or "").strip()[:100]
    product_family_filter = filter_int(product_family)
    product_type_filter = filter_int(product_type)
    total_products = products_repo.count_active_filtered(
        search_query,
        product_type_filter,
        product_family_filter,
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
    )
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
            "is_admin": is_admin,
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


@router.post("/products/columns", name="product_columns_save")
async def product_columns_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    settings_repo = AppSettingRepository(db)
    defaults = TableColumnLayoutRepository.product_columns(
        settings_repo.product_field_labels(),
        ProductFieldRepository(db).table_fields(),
        settings_repo.ui_texts(),
    )
    if str(form.get("action", "")).strip() == "reset":
        TableColumnLayoutRepository(db).reset_columns(user.id, TableColumnLayoutRepository.TABLE_PRODUCTS)
        db.commit()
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
    layout, errors = TableColumnLayoutRepository(db).save_columns(
        user.id,
        TableColumnLayoutRepository.TABLE_PRODUCTS,
        raw_columns,
        defaults,
    )
    if errors:
        db.rollback()
        return redirect_to("/products", msg="Colonnes invalides : " + " ".join(errors))
    ProductLogger(db).log(user, "*", "table_columns_visibility_updated", None, {"columns": layout})
    db.commit()
    return redirect_to("/products", msg="Affichage du tableau mis a jour.")


@router.post("/products/trash", name="product_trash")
async def product_trash(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    products = ProductRepository(db)
    logger = ProductLogger(db)
    serial = normalize_serial(form.get("serial", ""))
    if not serial:
        return redirect_to("/products", msg="Numero de serie manquant.")

    old = products.find_active_by_serial(serial)
    old_snapshot = product_dict(old) if old else None
    count = products.soft_delete_by_serial(serial, user)
    if old:
        logger.log(user, serial, "deleted", old_snapshot, {"source": "products_list"})
    db.commit()
    return redirect_to("/products", msg=f"{count} produit deplace dans la corbeille.")


@router.get("/products/import", name="products_import")
async def products_import(request: Request, db: Session = Depends(get_db)):
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    categories = RolePolicy(user.role).categories(CategoryRepository(db))
    return render(
        request,
        "product/import.html",
        {
            "title": "Import CSV produits",
            "user": user,
            "categories": categories,
            "summary": None,
            "error": "",
        },
    )


@router.post("/products/import", name="products_import_store")
async def products_import_store(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    categories_repo = CategoryRepository(db)
    categories = RolePolicy(user.role).categories(categories_repo)
    default_product = str(form.get("default_product", "")).strip()
    upload = form.get("csv_file")

    if upload is None or not hasattr(upload, "read"):
        return render(
            request,
            "product/import.html",
            {
                "title": "Import CSV produits",
                "user": user,
                "categories": categories,
                "summary": None,
                "error": "Aucun fichier CSV recu.",
            },
        )

    raw = await upload.read(settings.csv_max_bytes + 1)  # type: ignore[attr-defined]
    if len(raw) > settings.csv_max_bytes:
        error = "Fichier CSV trop volumineux."
        return render(
            request,
            "product/import.html",
            {
                "title": "Import CSV produits",
                "user": user,
                "categories": categories,
                "summary": None,
                "error": error,
            },
        )

    csv_text = raw.decode("utf-8-sig", errors="replace")
    if not csv_text.strip():
        return render(
            request,
            "product/import.html",
            {
                "title": "Import CSV produits",
                "user": user,
                "categories": categories,
                "summary": None,
                "error": "Le fichier CSV est vide.",
            },
        )

    service = ProductImportService(ProductRepository(db), categories_repo, ProductLogger(db))
    items = service.parse_csv(csv_text, default_product)
    if not items:
        return render(
            request,
            "product/import.html",
            {
                "title": "Import CSV produits",
                "user": user,
                "categories": categories,
                "summary": None,
                "error": "Aucune ligne exploitable dans le CSV.",
            },
        )

    summary = service.import_items(items, user, "created", "assigned")
    db.commit()
    return render(
        request,
        "product/import.html",
        {
            "title": "Import CSV produits",
            "user": user,
            "categories": categories,
            "summary": summary,
            "error": "",
        },
    )


@router.post("/alerts/product/resolve", name="product_alert_resolve")
async def product_alert_resolve(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    try:
        alert_id = int(str(form.get("alert_id", "0") or "0"))
    except ValueError:
        alert_id = 0
    resolved, serial = ProductAlertRepository(db).resolve(alert_id, user)
    if resolved:
        ProductLogger(db).log(user, serial, "article_alert_resolved", None, {"alert_id": alert_id})
        db.commit()
        return redirect_to("/admin", msg=f"Alerte {serial} marquee traitee.")
    db.rollback()
    return redirect_to("/admin", msg="Alerte introuvable.")


@router.post("/products/categories", name="product_categories_save")
async def product_categories_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    catalog = ProductCatalogService(
        CategoryRepository(db),
        ProductFieldRepository(db),
        ProductLogger(db),
    )
    result = catalog.save_product_categories(form, user)
    db.commit()
    fid = filter_int(form.get("product_family_id", 0))
    blocked = result["blocked"]
    suffix = f" Suppression bloquee pour : {', '.join(blocked)}." if blocked else ""
    msg_text = (
        "Referentiel mis a jour. "
        f"{result['renamed_families']} Produit(s) renomme(s). "
        f"{result['renamed_products']} sous-ensemble(s) rattache(s) renomme(s). "
        f"{result['deleted']} sous-ensemble(s) supprime(s).{suffix}"
        if result["renamed_families"]
        or result["new_family"]
        or result["renamed_products"]
        or result["new_category"]
        or result["deleted"]
        or blocked
        else "Aucune modification detectee."
    )
    redirect_params: dict = {"msg": msg_text}
    if fid:
        redirect_params["product_family_id"] = fid
    return redirect_to("/products/create", **redirect_params)


@router.post("/products/categories/delete", name="product_category_delete")
async def product_category_delete(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    catalog = ProductCatalogService(
        CategoryRepository(db),
        ProductFieldRepository(db),
        ProductLogger(db),
    )
    result = catalog.delete_product_category(
        ProductCatalogService._to_int(form.get("category_id", "0")),
        user,
    )
    fid = filter_int(form.get("product_family_id", 0))
    def _redir_create(msg: str) -> RedirectResponse:
        p: dict = {"msg": msg}
        if fid:
            p["product_family_id"] = fid
        return redirect_to("/products/create", **p)
    if result["deleted"]:
        db.commit()
        return _redir_create(f"Sous-ensemble {result['label']} supprime.")
    db.rollback()
    if result["label"] and result["usage_count"]:
        return _redir_create(
            f"Suppression impossible : {result['label']} "
            f"est utilisee par {result['usage_count']} produit(s)."
        )
    return _redir_create("Sous-ensemble introuvable.")


@router.post("/products/families/delete", name="product_family_delete")
async def product_family_delete(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    catalog = ProductCatalogService(
        CategoryRepository(db),
        ProductFieldRepository(db),
        ProductLogger(db),
    )
    result = catalog.delete_product_family(
        ProductCatalogService._to_int(form.get("family_id", "0")),
        user,
    )
    if result["deleted"]:
        db.commit()
        return redirect_to("/products/create", msg=f"Produit {result['label']} supprime.")
    db.rollback()
    if result["label"] and result["usage_count"]:
        return redirect_to(
            "/products/create",
            msg=(
                f"Suppression impossible : le Produit {result['label']} contient "
                f"{result['usage_count']} sous-ensemble(s)."
            ),
        )
    return redirect_to("/products/create", msg="Produit introuvable.")


def _apply_system_attributes(form, db: Session, user) -> None:
    """Enregistre les options + étapes des champs natifs (client, emplacement…).

    Partagé par /products/system-attributes et par /products/classes : le bloc
    « Informations standard » de la page de perso est désormais UN SEUL formulaire
    (champs natifs + champs perso globaux), avec un seul bouton « Enregistrer
    l'affichage » (attributes.html v2.23.1). Le marqueur ``save_system_fields``
    indique que ce formulaire porte aussi les champs natifs.
    """
    options: dict[str, list[str]] = {}
    for key in AppSettingRepository.SYSTEM_ATTRIBUTE_KEYS:
        values = [str(value or "").strip() for value in form.getlist(f"system_option_{key}[]")]
        new_value = str(form.get(f"system_new_option_{key}", "")).strip()
        if new_value:
            values.append(new_value)
        options[key] = values
    stages = {
        key: str(form.get(f"system_field_stage_{key}", "")).strip()
        for key in AppSettingRepository.SYSTEM_ATTRIBUTE_KEYS
    }
    settings_repo = AppSettingRepository(db)
    settings_repo.set_product_system_field_options(options, user)
    settings_repo.set_product_system_field_stages(stages, user)
    ProductLogger(db).log(user, "*", "product_system_attributes_updated", None, options)


@router.post("/products/classes", name="product_classes_save")
async def product_classes_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    catalog = ProductCatalogService(
        CategoryRepository(db),
        ProductFieldRepository(db),
        ProductLogger(db),
    )
    changed = catalog.save_attribute_classes(form, user)
    # Le bloc « Informations standard » unifié poste aussi les champs natifs.
    if form.get("save_system_fields"):
        _apply_system_attributes(form, db, user)
    db.commit()
    fid = filter_int(form.get("product_family_id", 0))
    cid = filter_int(form.get("category_id", 0))
    target = _product_settings_redirect(form)
    rp: dict = {"msg": f"Champs du tableau mis a jour : {changed} modification(s)."}
    if fid and target != "/products":
        rp["product_family_id"] = fid
    if cid and target == "/products/attributes":
        rp["category_id"] = cid
    return redirect_to(target, **rp)


@router.post("/products/classes/delete", name="product_class_delete")
async def product_class_delete(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    catalog = ProductCatalogService(
        CategoryRepository(db),
        ProductFieldRepository(db),
        ProductLogger(db),
    )
    result = catalog.delete_attribute_class(
        ProductCatalogService._to_int(form.get("field_id", "0")),
        user,
    )
    fid = filter_int(form.get("product_family_id", 0))
    cid = filter_int(form.get("category_id", 0))
    target = _product_settings_redirect(form)
    def _redir_attr(msg: str) -> RedirectResponse:
        p: dict = {"msg": msg}
        if fid and target != "/products":
            p["product_family_id"] = fid
        if cid and target == "/products/attributes":
            p["category_id"] = cid
        return redirect_to(target, **p)
    if result["deleted"]:
        db.commit()
        return _redir_attr(f"Champ {result['label']} supprime.")
    db.rollback()
    if result["label"] and result["usage_count"]:
        return _redir_attr(
            f"Suppression impossible : le champ {result['label']} "
            f"est utilise par {result['usage_count']} produit(s)."
        )
    return _redir_attr("Champ introuvable.")


@router.post("/products/system-attributes", name="product_system_attributes_save")
async def product_system_attributes_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    _apply_system_attributes(form, db, user)
    db.commit()
    fid = filter_int(form.get("product_family_id", 0))
    target = _product_settings_redirect(form)
    rp: dict = {"msg": "Champs de fiche mis a jour."}
    if fid and target != "/products":
        rp["product_family_id"] = fid
    return redirect_to(target, **rp)


@router.get("/products/attributes", name="product_attributes")
async def product_attributes(
    request: Request,
    msg: str = "",
    product_family_id: int | str = 0,
    category_id: int | str = 0,
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    settings_repo = AppSettingRepository(db)
    product_labels = settings_repo.product_field_labels()
    system_options = settings_repo.product_system_field_options()
    system_stages = settings_repo.product_system_field_stages()
    field_repo = ProductFieldRepository(db)
    categories_repo = CategoryRepository(db)
    rules_ctx = resolve_rules_family_context(categories_repo, product_family_id)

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
    specific_fields = (
        field_repo.fields_for_category(selected_subset_id) if selected_subset_id else []
    )

    # Aperçu fictif : lignes système toujours visibles + une ligne par champ
    # (global puis spécifique au sous-ensemble choisi). Le JS affiche/masque chaque
    # ligne selon la bascule « afficher sur la fiche ».
    sheet_fixed_rows = [
        {"label": "Numero de serie", "value": "MUZA0042"},
        {"label": "Produit", "value": "MUZA"},
        {"label": "Sous-ensemble", "value": selected_subset["nom"] if selected_subset else "Carte LED"},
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
        }

    return render(
        request,
        "product/attributes.html",
        {
            "title": "Personnalisation fiche produit interne",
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
            "family_subsets": family_subsets,
            "selected_subset_id": selected_subset_id,
            "selected_subset": selected_subset,
            "sheet_fixed_rows": sheet_fixed_rows,
            "sheet_global_rows": [_preview_row(f) for f in global_fields],
            "sheet_specific_rows": [_preview_row(f) for f in specific_fields],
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
    required_roles = SCAN_ROLES if serial else ADMIN_ROLES
    user = require_web_user(request, db, required_roles)
    if isinstance(user, RedirectResponse):
        return user
    is_admin = user.role in ADMIN_ROLES
    if not serial and not is_admin:
        return redirect_to("/admin", msg="Acces reserve aux administrateurs.")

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
            "is_admin": is_admin,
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
            # Champs spécifiques au sous-ensemble du produit (toutes étapes) :
            # saisis et affichés sur la fiche. (v2.17.0)
            "specific_custom_fields": (
                [
                    field
                    for field in field_repo.fields_for_category(
                        int((product_detail or {}).get("sous_ensemble_id") or 0)
                    )
                    if field.get("is_active")
                ]
                if product_detail and (product_detail.get("sous_ensemble_id"))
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
            **(resolve_rules_family_context(categories, product_family_id) if not serial else {}),
            "rules_active_tab": "structure",
        },
    )


@router.get("/products/history", name="product_history")
async def product_history(request: Request, sn: str = "", db: Session = Depends(get_db)):
    user = require_web_user(request, db, SCAN_ROLES)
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
