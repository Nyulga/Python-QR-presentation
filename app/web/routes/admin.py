"""Routes HTML : dashboard admin et edition produit."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.core.auth import user_has_permission
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    is_valid_serial,
    normalize_serial,
    verify_csrf,
)
from app.core.templating import render, route_path
from app.domain.constants import (
    QUALITY_IN_PROGRESS_STATUS,
    QUALITY_OK,
    QUALITY_RESULT_LABELS,
    UNASSIGNED_PRODUCT,
    UNASSIGNED_STATUS,
    is_missing_article_choice,
)
from app.domain.product_save import (
    ProductSaveCommand,
    ProductSaveService,
    ProductStockTransitionError,
)
from app.domain.repositories import (
    AppSettingRepository,
    CategoryRepository,
    ErrorLogRepository,
    ProductAlertRepository,
    ProductFieldRepository,
    ProductLogger,
    ProductRepository,
    QualityControlRepository,
    ReferenceRepository,
    UserQuickViewRepository,
    product_dict,
)
from app.domain.services import ProductCatalogService

from app.web.routes.access_control import require_web_user
from app.application.catalogue import _selected_category
from app.application.product import enregistrer_produit, signaler_article_manquant
from app.application.raccourcis import enregistrer_vue_rapide
from app.web.routes.routing import redirect_to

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
    user = require_web_user(request, db, permission="scan.utiliser")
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
    can_modify_products = user_has_permission(request, db, user, "produits.modifier")
    product_alerts = ProductAlertRepository(db).open_missing_article_alerts(20) if can_modify_products else []
    product_logger = ProductLogger(db)
    # Vue rapide personnalisable : chaque utilisateur masque les boutons qu'il ne
    # veut pas voir. On ne stocke que les clés masquées (le reste = visible).
    stats = products.stats()
    qstats = quality_controls.stats()
    quick_view_all = [
        {"key": "non_affecte", "label": "Non affectés", "url": route_path("/products", q=UNASSIGNED_PRODUCT), "count": stats["non_affecte"], "icon": "tag", "color": "orange"},
        {"key": "stock", "label": "En stock", "url": route_path("/products", q="Stock"), "count": stats["stock"], "icon": "inventory_2", "color": "ok"},
        {"key": "sav", "label": "En SAV", "url": route_path("/products", q="SAV"), "count": stats["sav"], "icon": "build", "color": "warn"},
        # Corbeille (1.42.0) : la tuile mène à ``/serials/manage``, désormais gardée
        # par ``produits.corbeille``. Sans cette permission, elle menait à un 403 —
        # un bouton qui échoue. Elle suit donc la permission de sa destination,
        # comme la tuile « Bugs ouverts » suit ``journal.consulter`` plus bas.
        *(
            [{"key": "corbeille", "label": "Corbeille", "url": "/serials/manage", "count": stats["corbeille"], "icon": "delete", "color": "danger"}]
            if user_has_permission(request, db, user, "produits.corbeille")
            else []
        ),
        {"key": "qc_ok", "label": "Contrôles OK", "url": "/quality/passed", "count": qstats.get("ok", 0), "icon": "check_circle", "color": "ok"},
        {"key": "qc_a_traiter", "label": "QC à traiter", "url": "/quality", "count": qstats.get("a_traiter", 0), "icon": "warning", "color": "danger"},
        {"key": "non_conforme", "label": "Qualités non OK", "url": "/quality/failed", "count": stats["non_conforme"], "icon": "cancel", "color": "danger"},
    ]
    if user_has_permission(request, db, user, "journal.consulter"):
        # Badge journal des bugs (spec §10.1) : réservé à la permission de la page.
        bug_counters = ErrorLogRepository(db).dashboard_counters()
        quick_view_all.append({
            "key": "bugs",
            "label": (
                f"Bugs ouverts ({bug_counters['critical']} critique(s))"
                if bug_counters["critical"]
                else "Bugs ouverts"
            ),
            "url": "/admin/bugs",
            "count": bug_counters["open"],
            "icon": "bug_report",
            "color": "danger" if bug_counters["critical"] else "warn" if bug_counters["open"] else "ok",
        })
    hidden_qv = UserQuickViewRepository(db).get_hidden(user.id)
    for _item in quick_view_all:
        _item["hidden"] = _item["key"] in hidden_qv
    return render(
        request,
        "admin/index.html",
        {
            "title": "Accueil",
            "user": user,
            "role": user.role,
            "quick_view_items": quick_view_all,
            "message": msg,
            "stats": stats,
            "quality_stats": qstats,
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


@router.post("/admin/quick-view", name="admin_quick_view_save")
async def admin_quick_view_save(request: Request, db: Session = Depends(get_db)):
    """Enregistre la Vue rapide personnalisée de l'utilisateur."""
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="scan.utiliser")
    if isinstance(user, RedirectResponse):
        return user
    # Cases cochées = boutons VISIBLES ; le cas d'usage persiste le complément.
    visible = {str(k) for k in form.getlist("qv_visible")}
    enregistrer_vue_rapide(db, user.id, visible)
    return redirect_to("/admin", msg="Vue rapide mise à jour.")


@router.get("/dashboard", name="dashboard")
async def dashboard(request: Request, msg: str = "", db: Session = Depends(get_db)):
    user = require_web_user(request, db, permission="scan.utiliser")
    if isinstance(user, RedirectResponse):
        return user
    return redirect_to("/admin", msg=msg)


@router.post("/admin/save", name="admin_save")
async def admin_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="scan.utiliser")
    if isinstance(user, RedirectResponse):
        return user

    products = ProductRepository(db)
    categories = CategoryRepository(db)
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
    # RBAC (Lot R4) : créer un produit inconnu = permission produits.creer (avant :
    # nom de rôle en dur, cf. ADMIN_ROLES) ; créer un nouveau sous-ensemble à la
    # volée = referentiel.gerer (surface distincte, cf. product/create.html).
    can_create_products = user_has_permission(request, db, user, "produits.creer")
    can_manage_referentiel = user_has_permission(request, db, user, "referentiel.gerer")
    if not old and not can_create_products:
        return redirect_to(
            "/admin",
            sn=serial,
            msg="Numero inconnu. Un administrateur doit d'abord generer ou creer ce numero.",
        )
    product_select = str(form.get("produit_select", "")).strip()
    product_new = str(form.get("produit_new", "")).strip()
    product_family_id = ProductCatalogService._to_int(form.get("product_family_id", "0"))
    reference_id = ProductCatalogService._to_int(form.get("reference_id", "0")) or None
    product_name, product_category_id = _selected_category(
        categories,
        product_select,
        product_new if can_manage_referentiel else "",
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
        signaler_article_manquant(db, user, serial, str(form.get("commentaire", "")).strip(), old_snapshot)
        return redirect_to(
            "/admin",
            sn=serial,
            msg="Alerte envoyee aux administrateurs : sous-ensemble a creer. Aucun controle qualite n'est demande.",
        )
    if product_name == UNASSIGNED_PRODUCT:
        raise HTTPException(status_code=403, detail="Action refusee pour ce role.")

    # Point c (référence obligatoire à l'affectation — activé PO 2026-07-03) : parité
    # web du contrôle mobile (cf. app/api/routes/product.py). Un produit affecté à un
    # sous-ensemble ayant au moins une référence ACTIVE doit porter une référence de ce
    # sous-ensemble. Backward-safe : rien si l'affectation (sous-ens + réf) est
    # INCHANGÉE (même si la référence a depuis été archivée). Erreurs = redirection
    # vers la fiche avec message (pas d'ApiError côté web).
    unchanged_assignment = (
        old is not None
        and old.reference_id is not None
        and reference_id == old.reference_id
        and product_category_id == old.sous_ensemble_id
    )
    if product_category_id and not unchanged_assignment:
        available_references = ReferenceRepository(db).list_for_sous_ensemble(product_category_id)
        if not available_references:
            return redirect_to(
                "/products/create",
                sn=serial,
                msg="Aucune référence disponible : un administrateur doit d'abord en créer une.",
            )
        if reference_id is None:
            return redirect_to("/products/create", sn=serial, msg="Référence obligatoire.")
        if all(int(ref["id"]) != reference_id for ref in available_references):
            return redirect_to(
                "/products/create", sn=serial, msg="Référence invalide pour ce sous-ensemble."
            )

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

    # A09 : validation stock partagée web/mobile (cf. app/domain/product_save.py).
    try:
        status_value = ProductSaveService(db).resolve_stock_transition(
            serial=serial,
            product_name=product_name,
            status_value=status_value,
            emplacement_input=emplacement_input,
            product_category_id=product_category_id,
            product_family_id=product_family_id,
            date_fab_value=date_fab_value,
            ordre_fabrication_value=ordre_fabrication_value,
            old=old,
            reference_id=reference_id,
        )
    except ProductStockTransitionError as exc:
        return redirect_to("/products/create", sn=serial, msg=exc.message)

    field_repo = ProductFieldRepository(db)
    # Champs globaux (étape "general") + champs spécifiques du produit (toutes
    # étapes : ils se saisissent sur la fiche). Deux niveaux (v2.33.0) : communs
    # du sous-ensemble + propres à la référence choisie (jamais les autres réfs).
    custom_fields = list(field_repo.active_fields("general"))
    if product_category_id:
        custom_fields += field_repo.active_specific_fields(
            product_category_id, reference_id=reference_id
        )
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

    # ANO-4 : la sauvegarde elle-même peut refuser (changement de type produit sur
    # une série sortie de l'entreprise). Même traduction que le refus de mise en
    # stock ci-dessus — ``ProductChangeRefusedError`` hérite de la même exception.
    try:
        result = enregistrer_produit(
            db,
            ProductSaveCommand(
                serial=serial,
                product_name=product_name,
                product_category_id=product_category_id,
                product_family_id=product_family_id or None,
                reference_id=reference_id,
                status_value=status_value,
                emplacement_value=emplacement_value,
                client_value=client_value,
                date_fab_value=date_fab_value,
                ordre_fabrication_value=ordre_fabrication_value,
                commentaire=str(form.get("commentaire", "")).strip(),
                is_admin=can_create_products,
                user=user,
                custom_form_values=custom_form_values,
            ),
        )
    except ProductStockTransitionError as exc:
        return redirect_to("/products/create", sn=serial, msg=exc.message)
    return redirect_to("/products/create", sn=serial, msg=result.message)
