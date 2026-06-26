"""Routes HTML : dashboard admin et edition produit."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    is_valid_serial,
    normalize_serial,
    verify_csrf,
)
from app.core.templating import render
from app.domain.constants import (
    ADMIN_ROLES,
    FINISHED_MANUFACTURING_STATUS,
    MISSING_ARTICLE_CHOICE,
    QUALITY_IN_PROGRESS_STATUS,
    QUALITY_OK,
    QUALITY_RESULT_LABELS,
    SCAN_ROLES,
    STOCK_STATUS,
    UNASSIGNED_PRODUCT,
    UNASSIGNED_STATUS,
    is_missing_article_choice,
)
from app.domain.repositories import (
    AppSettingRepository,
    CategoryRepository,
    ProductAlertRepository,
    ProductFieldRepository,
    ProductLogger,
    ProductRepository,
    QualityControlRepository,
    QualityControlRuleRepository,
    UserShortcutRepository,
    product_dict,
)
from app.domain.services import ProductCatalogService, RolePolicy

from app.web.routes.common import (
    redirect_to,
    require_web_user,
    _selected_category,
)
from app.web.routes.shortcuts import resolve_shortcut_urls

router = APIRouter()
settings = get_settings()

def _product_system_value(form: Any, key: str, options: dict[str, list[str]]) -> str:
    # La date de fabrication est saisie via un calendrier (input type=date) : on lit
    # toujours directement le champ, sans passer par les choix rapides.
    if key == "date_fab":
        return str(form.get("date_fab", "")).strip()
    if options.get(key):
        selected = str(form.get(f"system_field_{key}_select", "")).strip()
        if selected == "__manual__":
            return str(form.get(f"system_field_{key}_manual", "")).strip()
        return selected
    return str(form.get(key, "")).strip()


@router.get("/admin", name="admin")
async def admin(request: Request, sn: str = "", msg: str = "", db: Session = Depends(get_db)):
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    products = ProductRepository(db)
    categories = CategoryRepository(db)
    quality_controls = QualityControlRepository(db)
    app_settings = AppSettingRepository(db)
    serial = normalize_serial(sn)
    product = products.find_active_by_serial(serial) if serial else None
    product_detail = products.detail_by_serial(serial) if product else None
    quality_control = quality_controls.find_by_serial(serial) if product else None
    quality_alerts = products.quality_candidates(10)
    is_admin = user.role in ADMIN_ROLES
    product_alerts = ProductAlertRepository(db).open_missing_article_alerts(20) if is_admin else []
    product_logger = ProductLogger(db)
    # Raccourcis personnels visibles de l'utilisateur (barre du tableau de bord).
    # Filtrés par droits effectifs dans le repository ; jamais d'URL libre. Les
    # chemins sont résolus par nom de route (filet : route absente => écartée).
    user_shortcuts = resolve_shortcut_urls(
        request, UserShortcutRepository(db).get_visible(user.id, user.role)
    )
    return render(
        request,
        "admin/index.html",
        {
            "title": "Accueil",
            "user": user,
            "role": user.role,
            "is_admin": is_admin,
            "user_shortcuts": user_shortcuts,
            "message": msg,
            "stats": products.stats(),
            "quality_stats": quality_controls.stats(),
            "quality_alerts": quality_alerts,
            "product_alerts": product_alerts,
            "quality_by_serial": quality_controls.find_by_serials(
                [row["serial"] for row in quality_alerts]
            ),
            "quality_control": quality_control,
            "quality_ok": QUALITY_OK,
            "quality_labels": QUALITY_RESULT_LABELS,
            "serial_recherche": serial,
            "product": product_detail,
            "product_logs": product_logger.recent_for_serial(serial, 10) if product else [],
            "recent_logs": product_logger.recent(12),
            "categories": categories.all(),
            "operator_categories": categories.operator_categories(),
            "unassigned_product": UNASSIGNED_PRODUCT,
            "home_welcome_message": app_settings.home_welcome_message(),
        },
    )


@router.get("/dashboard", name="dashboard")
async def dashboard(request: Request, msg: str = "", db: Session = Depends(get_db)):
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    return redirect_to("/admin", msg=msg)


@router.post("/admin/save", name="admin_save")
async def admin_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    products = ProductRepository(db)
    categories = CategoryRepository(db)
    quality_controls = QualityControlRepository(db)
    logger = ProductLogger(db)
    serial = normalize_serial(form.get("serial", ""))
    if not serial or not is_valid_serial(serial):
        raise HTTPException(status_code=400, detail="Numero de serie obligatoire.")

    if products.is_trashed(serial):
        return redirect_to(
            "/admin",
            sn=serial,
            msg="Ce numero est dans la corbeille. Restaure-le avant modification.",
        )

    old = products.find_active_by_serial(serial)
    old_snapshot = product_dict(old) if old else None
    policy = RolePolicy(user.role)
    if not old and not policy.is_admin:
        return redirect_to(
            "/admin",
            sn=serial,
            msg="Numero inconnu. Un administrateur doit d'abord generer ou creer ce numero.",
        )
    product_select = str(form.get("produit_select", "")).strip()
    product_new = str(form.get("produit_new", "")).strip()
    product_family_id = ProductCatalogService._to_int(form.get("product_family_id", "0"))
    product_name, product_category_id = _selected_category(
        categories,
        product_select,
        product_new if policy.is_admin else "",
        product_family_id,
    )
    selected_category = categories.category_by_id(product_category_id)
    if selected_category:
        product_family_id = product_family_id or int(selected_category.get("family_id") or 0)
    if not product_name:
        return redirect_to(
            "/products/create",
            sn=serial,
            msg="Choisis un sous-ensemble avant d'enregistrer.",
        )
    if is_missing_article_choice(product_name):
        ProductAlertRepository(db).create_missing_article(
            serial,
            user,
            MISSING_ARTICLE_CHOICE,
            str(form.get("commentaire", "")).strip(),
        )
        logger.log(
            user,
            serial,
            "missing_article_alert",
            old_snapshot,
            {"requested": MISSING_ARTICLE_CHOICE},
        )
        db.commit()
        return redirect_to(
            "/admin",
            sn=serial,
            msg="Alerte envoyee aux administrateurs : sous-ensemble a creer. Aucun controle qualite n'est demande.",
        )
    if product_name == UNASSIGNED_PRODUCT:
        raise HTTPException(status_code=403, detail="Action refusee pour ce role.")

    system_options = AppSettingRepository(db).product_system_field_options()
    status_value = _product_system_value(form, "statut", system_options)
    if not status_value:
        status_value = old.statut if old else UNASSIGNED_STATUS
    if (old and old.produit == UNASSIGNED_PRODUCT) or not old:
        status_value = QUALITY_IN_PROGRESS_STATUS
    client_value = _product_system_value(form, "client", system_options)
    date_fab_value = _product_system_value(form, "date_fab", system_options)
    # Emplacement automatise : la fiche interne ne le poste plus (lecture seule).
    # On conserve donc la valeur existante quand le formulaire ne l'envoie pas,
    # pour ne jamais l'ecraser. Le passage en stock ne se declenche que sur une
    # saisie explicite (compat. ascendante) ou via la page Fin de fabrication.
    emplacement_input = _product_system_value(form, "emplacement", system_options)
    emplacement_value = emplacement_input or (old.emplacement if old else "")
    ordre_fabrication_value = _product_system_value(form, "ordre_fabrication", system_options)

    wants_stock = status_value == STOCK_STATUS or emplacement_input == STOCK_STATUS
    if wants_stock:
        quality = quality_controls.find_by_serial(serial)
        if not QualityControlRuleRepository(db).product_ready_for_stock_ids(
            product_category_id or (old.sous_ensemble_id if old else None),
            product_family_id or (old.product_family_id if old else None),
            quality,
            product_name,
        ):
            return redirect_to(
                "/products/create",
                sn=serial,
                msg="Stock refuse : tous les controles qualite doivent etre termines et OK.",
            )
        current_status = old.statut if old else ""
        if current_status not in {FINISHED_MANUFACTURING_STATUS, STOCK_STATUS}:
            return redirect_to(
                "/products/create",
                sn=serial,
                msg="Stock refuse : la fiche fin de fabrication doit d'abord etre remplie.",
            )
        effective_date_fab = date_fab_value or (old.date_fab if old else "")
        effective_order = ordre_fabrication_value or (old.ordre_fabrication if old else "")
        if not effective_date_fab or not effective_order:
            return redirect_to(
                "/products/create",
                sn=serial,
                msg="Stock refuse : date de fabrication et ordre de fabrication sont obligatoires.",
            )
        if status_value == STOCK_STATUS:
            status_value = FINISHED_MANUFACTURING_STATUS

    if policy.is_admin:
        products.upsert_admin(
            {
                "serial": serial,
                "produit": product_name,
                "sous_ensemble_id": product_category_id,
                "product_family_id": product_family_id or None,
                "statut": status_value,
                "emplacement": emplacement_value,
                "ordre_fabrication": ordre_fabrication_value,
                "client": client_value,
                "date_fab": date_fab_value,
                "commentaire": str(form.get("commentaire", "")).strip(),
                "updated_by": user.username,
                "user_id": user.id,
            }
        )
        message = "Produit enregistre."
    else:
        products.upsert_operator(
            {
                "serial": serial,
                "produit": product_name,
                "sous_ensemble_id": product_category_id,
                "product_family_id": product_family_id or None,
                "statut": status_value,
                "emplacement": emplacement_value,
                "ordre_fabrication": ordre_fabrication_value,
                "client": client_value,
                "date_fab": date_fab_value,
                "commentaire": str(form.get("commentaire", "")).strip(),
                "updated_by": user.username,
                "user_id": user.id,
            }
        )
        message = "Produit cree / mis a jour par operateur."

    db.flush()
    db.expire_all()
    new = products.find_active_by_serial(serial)
    field_repo = ProductFieldRepository(db)
    custom_fields = field_repo.active_fields("general")
    custom_form_values: dict[int, str] = {}
    for field in custom_fields:
        field_id = int(field["id"])
        if field.get("field_type") == "select" and field.get("options"):
            selected_value = str(form.get(f"custom_field_{field_id}_select", "")).strip()
            if selected_value == "__manual__":
                selected_value = str(form.get(f"custom_field_{field_id}_manual", "")).strip()
            custom_form_values[field_id] = selected_value
        else:
            custom_form_values[field_id] = str(form.get(f"custom_field_{field_id}", "")).strip()
    custom_old, custom_new, custom_changed = (
        field_repo.save_values(new.id, custom_form_values, user) if new else ({}, {}, False)
    )
    if old and old.produit == UNASSIGNED_PRODUCT:
        action = "assigned"
    else:
        action = "updated" if old else "created"
    if old_snapshot and old_snapshot.get("produit") != product_name:
        quality_controls.reset_for_serial(serial, user)
    logger.log(user, serial, action, old_snapshot, new)
    if custom_changed:
        logger.log(user, serial, "custom_fields_updated", custom_old, custom_new)
    db.commit()
    return redirect_to("/products/create", sn=serial, msg=message)
