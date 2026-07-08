"""Routes HTML : parametres (interface, mirror sync, fiche publique, QC)."""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse, Response

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    verify_csrf,
)
from app.core.templating import render
from app.domain.constants import (
    ADMIN_ROLES,
    UNASSIGNED_PRODUCT,
    is_missing_article_choice,
)
from app.domain.repositories import (
    AppSettingRepository,
    CategoryRepository,
    DistributeurRepository,
    ProductFieldRepository,
    ProductLogger,
    QualityControlRuleRepository,
    ReferenceRepository,
)
from app.domain.mirror_sync import MirrorSyncService
from app.domain.public_assets import PublicAssetManager
from app.domain.services import build_public_token_url

from app.web.routes.access_control import require_web_user
from app.web.routes.public_sheet_preview import _public_sheet_preview_rows
from app.web.routes.routing import filter_int, redirect_to
from app.web.routes.rules_context import resolve_rules_family_context

router = APIRouter()
settings = get_settings()

async def _public_asset_update_from_form(form: Any, key: str) -> dict[str, Any]:
    upload = form.get(f"asset_{key}_file")
    file_payload = None
    if upload is not None and getattr(upload, "filename", ""):
        content = await upload.read()
        file_payload = {
            "filename": getattr(upload, "filename", ""),
            "content_type": getattr(upload, "content_type", ""),
            "content": content,
        }
    return {
        "enabled": str(form.get(f"asset_{key}_enabled", "")).strip() == "1",
        "title": str(form.get(f"asset_{key}_title", "")).strip(),
        "external_url": str(form.get(f"asset_{key}_url", "")).strip(),
        "mail_subject_template": str(form.get(f"asset_{key}_mail_subject", "")).strip(),
        "mail_body_header_template": str(form.get(f"asset_{key}_mail_header", "")).strip(),
        "file": file_payload,
    }


def _quality_target_rows(
    categories_repo: CategoryRepository,
    references_by_category: dict[int, list[dict[str, Any]]] | None = None,
) -> list[dict[str, Any]]:
    references_by_category = references_by_category or {}
    targets: list[dict[str, Any]] = []
    for family in categories_repo.family_rows():
        targets.append(
            {
                "target_name": QualityControlRuleRepository.family_target_key(family["id"]),
                "display_name": family["name"],
                "scope": "product",
                "scope_label": "Produit complet",
                "family_name": family["name"],
                "product_family_id": family["id"],
                "sous_ensemble_id": None,
                "reference_id": None,
            }
        )
    for category in categories_repo.category_payload():
        cat_id = int(category["id"])
        targets.append(
            {
                "target_name": QualityControlRuleRepository.subset_target_key(cat_id),
                "display_name": category["nom"],
                "scope": "subset",
                "scope_label": "Sous-ensemble",
                "family_name": category.get("family_name") or "",
                "product_family_id": category.get("family_id"),
                "sous_ensemble_id": cat_id,
                "reference_id": None,
            }
        )
        # Références du sous-ensemble : portée QC plus fine, EN PLUS du sous-ensemble
        # (le résolveur cumule sous-ensemble + référence au moment du contrôle).
        for ref in references_by_category.get(cat_id, []):
            code = str(ref.get("code") or "").strip()
            designation = str(ref.get("designation") or "").strip()
            label = code if not designation else f"{code} — {designation}"
            targets.append(
                {
                    "target_name": QualityControlRuleRepository.reference_target_key(ref["id"]),
                    "display_name": label or code or f"Réf {ref['id']}",
                    "scope": "reference",
                    "scope_label": "Référence",
                    "family_name": category.get("family_name") or "",
                    "product_family_id": category.get("family_id"),
                    "sous_ensemble_id": cat_id,
                    "reference_id": int(ref["id"]),
                }
            )
    return targets


@router.post("/settings/home-message", name="settings_home_message")
async def settings_home_message(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    message = str(form.get("home_welcome_message", "")).strip()
    AppSettingRepository(db).set(AppSettingRepository.HOME_WELCOME_MESSAGE, message, user)
    db.commit()
    return redirect_to("/admin", msg="Message d'accueil mis a jour.")


@router.get("/settings/interface", name="settings_interface")
async def settings_interface(request: Request, msg: str = "", db: Session = Depends(get_db)):
    user = require_web_user(request, db, ("superadmin",))
    if isinstance(user, RedirectResponse):
        return user
    return redirect_to(
        "/admin",
        msg=msg or "La personnalisation se fait maintenant directement via le bouton flottant.",
    )


@router.post("/settings/interface", name="settings_interface_save")
async def settings_interface_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ("superadmin",))
    if isinstance(user, RedirectResponse):
        return user

    values = {
        key: str(form.get(f"ui_text_{key}", "")).strip()
        for key in AppSettingRepository.default_ui_texts()
    }
    settings_repo = AppSettingRepository(db)
    settings_repo.set_ui_texts(values, user)
    ProductLogger(db).log(user, "*", "ui_texts_updated", None, {"keys": len(values)})
    db.commit()
    return redirect_to("/admin", msg="Personnalisation mise a jour.")


@router.get("/settings/product-fields", name="settings_product_fields")
async def settings_product_fields(
    request: Request, msg: str = "", db: Session = Depends(get_db)
):
    user = require_web_user(request, db, ("superadmin",))
    if isinstance(user, RedirectResponse):
        return user
    return redirect_to(
        "/products/attributes",
        msg=msg or "La configuration des attributs de fiche se fait maintenant dans cet onglet.",
    )


@router.get("/settings/mirror-sync", name="settings_mirror_sync")
async def settings_mirror_sync(request: Request, msg: str = "", db: Session = Depends(get_db)):
    user = require_web_user(request, db, ("superadmin",))
    if isinstance(user, RedirectResponse):
        return user
    settings_repo = AppSettingRepository(db)
    sync_settings = settings_repo.mirror_sync_settings()
    public_sheet_settings = settings_repo.public_product_sheet_settings()
    service = MirrorSyncService(db, settings)
    selected_fields = service.clean_public_fields(public_sheet_settings.get("fields", []))
    selected_custom_ids = service.clean_custom_field_ids(public_sheet_settings.get("custom_field_ids", []))
    selected_bundle_fields = service.clean_public_bundle_fields(
        public_sheet_settings.get("bundle_fields", [])
    )
    public_sheet_settings["fields"] = selected_fields
    public_sheet_settings["custom_field_ids"] = selected_custom_ids
    public_sheet_settings["bundle_fields"] = selected_bundle_fields
    # v2.1.2 : la page Sync SQL est globale (pas de selecteur de famille). On resout
    # la famille par defaut pour l'apercu de la fiche publique. Sans ca, selected_family_id
    # n'etait pas defini -> NameError 500 sur GET /settings/mirror-sync (cf. journal des bugs).
    selected_family_id = resolve_rules_family_context(
        CategoryRepository(db), 0
    )["rules_selected_family_id"]
    return render(
        request,
        "settings/mirror_sync.html",
        {
            "title": "Sync SQL",
            "user": user,
            "role": user.role,
            "message": msg,
            "sync_settings": sync_settings,
            "public_fields": MirrorSyncService.PUBLIC_FIELDS,
            "public_bundle_fields": MirrorSyncService.PUBLIC_BUNDLE_FIELDS,
            "custom_fields": ProductFieldRepository(db).active_fields(),
            "public_sheet_settings": public_sheet_settings,
            "public_preview_rows": _public_sheet_preview_rows(db, selected_fields, selected_custom_ids, selected_family_id),
            # Aperçu du lien QR public : exemple de jeton opaque (LOT 4), le
            # numéro de série n'apparaît plus dans l'URL.
            "qr_preview_url": build_public_token_url(
                "Xk7Qm2Lp9Rt4",
                settings.base_url,
                settings_repo.qr_url_template(),
                mirror_base_url=settings_repo.public_base_url(settings.mirror_base_url),
            ),
            "qr_template": settings_repo.qr_url_template(),
            "mirror_configured": bool(settings.mirror_database_url),
            "mirror_target": {
                "host": settings.mirror_db_host,
                "port": settings.mirror_db_port,
                "name": settings.mirror_db_name,
                "user": settings.mirror_db_user,
                "is_external": settings.mirror_database_is_external,
                "public_base_url": settings_repo.public_base_url(settings.mirror_base_url),
            },
        },
    )


@router.post("/settings/mirror-sync", name="settings_mirror_sync_save")
async def settings_mirror_sync_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ("superadmin",))
    if isinstance(user, RedirectResponse):
        return user
    enabled = str(form.get("enabled", "")).strip() == "1"
    settings_repo = AppSettingRepository(db)
    service = MirrorSyncService(db, settings)
    selected_fields = service.clean_public_fields([str(value) for value in form.getlist("public_fields[]")])
    selected_custom_ids = service.clean_custom_field_ids([str(value) for value in form.getlist("public_custom_field_ids[]")])
    selected_bundle_fields = service.clean_public_bundle_fields(
        [str(value) for value in form.getlist("public_bundle_fields[]")]
    )
    bundle_show_order_number = str(form.get("bundle_show_order_number", "")).strip() == "1"
    datasets = ["public_product_sheet"]
    settings_repo.set_public_product_sheet_settings(
        selected_fields,
        selected_custom_ids,
        selected_bundle_fields,
        user,
        bundle_show_order_number=bundle_show_order_number,
    )
    settings_repo.set_mirror_sync_settings(enabled, datasets, user)
    message = "Configuration de synchronisation enregistree."
    if str(form.get("run_now", "")).strip() == "1":
        result = service.run(datasets)
        settings_repo.set_mirror_sync_result(
            str(result["status"]),
            str(result["message"]),
            result.get("counts") if isinstance(result.get("counts"), dict) else {},
            user,
        )
        message = str(result["message"])
    ProductLogger(db).log(
        user,
        "*",
        "mirror_sync_settings_updated",
        None,
        {
            "enabled": enabled,
            "datasets": datasets,
            "public_fields": selected_fields,
            "public_custom_field_ids": selected_custom_ids,
            "public_bundle_fields": selected_bundle_fields,
            "bundle_show_order_number": bundle_show_order_number,
        },
    )
    db.commit()
    return redirect_to("/settings/mirror-sync", msg=message)


@router.get("/settings/public-product-sheet", name="settings_public_product_sheet")
async def settings_public_product_sheet(
    request: Request,
    msg: str = "",
    product_family_id: int = 0,
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    categories_repo = CategoryRepository(db)
    rules_ctx = resolve_rules_family_context(categories_repo, product_family_id)
    selected_family_id = rules_ctx["rules_selected_family_id"]
    selected_family = rules_ctx["rules_selected_family"]
    families = rules_ctx["rules_families"]
    service = MirrorSyncService(db, settings)
    settings_repo = AppSettingRepository(db)
    public_sheet_settings = settings_repo.public_product_sheet_settings()
    selected_fields = service.clean_public_fields(public_sheet_settings.get("fields", []))
    selected_custom_ids = service.clean_custom_field_ids(public_sheet_settings.get("custom_field_ids", []))
    selected_bundle_fields = service.clean_public_bundle_fields(
        public_sheet_settings.get("bundle_fields", [])
    )
    public_sheet_settings["bundle_fields"] = selected_bundle_fields
    return render(
        request,
        "settings/public_product_sheet.html",
        {
            "title": "Personnalisation fiche produit public",
            "user": user,
            "role": user.role,
            "message": msg,
            **rules_ctx,
            "rules_active_tab": "public",
            "is_superadmin": user.role == "superadmin",
            "public_base_url_value": settings_repo.get(settings_repo.PUBLIC_BASE_URL, ""),
            "public_base_url_effective": settings_repo.public_base_url(settings.mirror_base_url),
            "public_base_url_env": settings.mirror_base_url or "",
            "families": families,
            "selected_family_id": selected_family_id,
            "selected_family": selected_family,
            "public_assets": PublicAssetManager(settings).statuses(selected_family_id),
            "public_preview_rows": _public_sheet_preview_rows(db, selected_fields, selected_custom_ids, selected_family_id),
            "mirror_configured": bool(settings.mirror_database_url),
            "mirror_target": {
                "host": settings.mirror_db_host,
                "port": settings.mirror_db_port,
                "name": settings.mirror_db_name,
                "user": settings.mirror_db_user,
                "public_base_url": settings_repo.public_base_url(settings.mirror_base_url),
            },
        },
    )


@router.post("/settings/public-base-url", name="settings_public_base_url_save")
async def settings_public_base_url_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ("superadmin",))
    if isinstance(user, RedirectResponse):
        return user
    settings_repo = AppSettingRepository(db)
    value = str(form.get("public_base_url", "")).strip()
    settings_repo.set_public_base_url(value, user)
    ProductLogger(db).log(user, "*", "public_base_url_updated", None, {"value": value})
    db.commit()
    fid = filter_int(form.get("product_family_id", 0))
    base_url_rp: dict = {"msg": "URL publique mise a jour. Les nouveaux QR codes l'utilisent."}
    if fid:
        base_url_rp["product_family_id"] = fid
    return redirect_to("/settings/public-product-sheet", **base_url_rp)


@router.post("/settings/public-product-sheet", name="settings_public_product_sheet_save")
async def settings_public_product_sheet_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    try:
        product_family_id = int(str(form.get("product_family_id", "0") or "0"))
    except ValueError:
        product_family_id = 0
    families = CategoryRepository(db).family_rows()
    family_ids = {int(family["id"]) for family in families}
    if product_family_id <= 0 or product_family_id not in family_ids:
        return redirect_to(
            "/settings/public-product-sheet",
            msg="Selectionne un Produit avant d'ajouter des elements publics.",
        )
    if not families:
        return redirect_to("/settings/public-product-sheet", msg="Aucun Produit configure.")
    asset_updates = {
        key: await _public_asset_update_from_form(form, key)
        for key in PublicAssetManager.PUBLIC_ASSETS
    }
    assets_ok, assets_message = PublicAssetManager(settings).save(asset_updates, product_family_id)
    if not assets_ok:
        return redirect_to(
            "/settings/public-product-sheet",
            msg=assets_message,
            product_family_id=product_family_id,
        )
    ProductLogger(db).log(
        user,
        "*",
        "public_product_sheet_assets_updated",
        None,
        {
            "product_family_id": product_family_id,
            "public_assets": [
                key
                for key, values in asset_updates.items()
                if values.get("enabled")
            ],
        },
    )
    db.commit()
    return redirect_to(
        "/settings/public-product-sheet",
        msg=assets_message,
        product_family_id=product_family_id,
    )


@router.get("/settings/quality-controls", name="settings_quality_controls")
async def settings_quality_controls(
    request: Request,
    msg: str = "",
    product_family_id: int | str = 0,
    category_id: int | str = 0,
    reference_id: int | str = 0,
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    categories_repo = CategoryRepository(db)
    categories = categories_repo.operator_categories()
    product_categories = categories_repo.category_payload()
    references_by_category = ReferenceRepository(db).by_category_map(include_inactive=False)
    rules_ctx = resolve_rules_family_context(categories_repo, product_family_id)
    fid = rules_ctx["rules_selected_family_id"]
    all_quality_targets = _quality_target_rows(categories_repo, references_by_category)
    # Filtrer sur la famille sélectionnée + ses sous-ensembles + références.
    quality_targets = [t for t in all_quality_targets if t["product_family_id"] == fid]
    rules_repo = QualityControlRuleRepository(db)
    if rules_repo.ensure_defaults_for_products(product_categories, user):
        db.commit()
    configured = rules_repo.all_configured_grouped()

    def _target_rules(target: dict[str, Any]) -> list[dict[str, Any]]:
        if target["scope"] == "product":
            return configured.get(target["target_name"], [])
        # Une référence démarre VIDE (pas de contrôles par défaut) : ses règles
        # s'ajoutent à celles du sous-ensemble au moment du contrôle.
        return rules_repo.active_for_target(
            target["target_name"],
            default_if_missing=(target["scope"] != "reference"),
        )

    rules_by_target = {target["target_name"]: _target_rules(target) for target in quality_targets}
    step_groups_by_target = {
        target["target_name"]: QualityControlRuleRepository.step_groups(
            rules_by_target.get(target["target_name"], [])
        )
        for target in quality_targets
    }
    # Cible affichée : « Produit complet » (famille), un sous-ensemble, ou une
    # référence (portée plus fine). Défaut = 1er sous-ensemble.
    try:
        selected_cat = int(str(category_id or 0))
    except ValueError:
        selected_cat = 0
    try:
        selected_ref = int(str(reference_id or 0))
    except ValueError:
        selected_ref = 0
    qc_family_target = next((t for t in quality_targets if t["scope"] == "product"), None)
    qc_subset_targets = [t for t in quality_targets if t["scope"] == "subset"]
    qc_reference_targets = [t for t in quality_targets if t["scope"] == "reference"]
    qc_selected = None
    if selected_ref:
        qc_selected = next(
            (t for t in qc_reference_targets if t["reference_id"] == selected_ref), None
        )
    if qc_selected is None and selected_cat:
        qc_selected = next(
            (t for t in qc_subset_targets if t["sous_ensemble_id"] == selected_cat), None
        )
    if qc_selected is None:
        qc_selected = qc_subset_targets[0] if qc_subset_targets else qc_family_target
    # Références proposées en chips = celles du sous-ensemble courant.
    active_subset_id = int(qc_selected["sous_ensemble_id"] or 0) if qc_selected else 0
    qc_active_references = [
        t for t in qc_reference_targets if t["sous_ensemble_id"] == active_subset_id
    ]
    return render(
        request,
        "settings/quality_controls.html",
        {
            "title": "Regles QC",
            "user": user,
            "role": user.role,
            **rules_ctx,
            "rules_active_tab": "quality",
            "categories": categories,
            "product_categories": product_categories,
            "product_category_tree": categories_repo.category_tree(),
            "quality_targets": quality_targets,
            "qc_family_target": qc_family_target,
            "qc_subset_targets": qc_subset_targets,
            "qc_active_references": qc_active_references,
            "qc_selected": qc_selected,
            "rules_by_product": rules_by_target,
            "step_groups_by_product": step_groups_by_target,
            "message": msg,
        },
    )


@router.post("/settings/quality-controls", name="settings_quality_controls_save")
async def settings_quality_controls_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    product_name = str(form.get("product_name", "")).strip()
    references_by_category = ReferenceRepository(db).by_category_map(include_inactive=False)
    valid_targets = {
        target["target_name"]
        for target in _quality_target_rows(CategoryRepository(db), references_by_category)
    }
    if (
        not product_name
        or product_name == UNASSIGNED_PRODUCT
        or is_missing_article_choice(product_name)
        or product_name not in valid_targets
    ):
        return redirect_to("/settings/quality-controls", msg="Produit, sous-ensemble ou référence invalide.")
    rules_repo = QualityControlRuleRepository(db)
    updated = 0
    for raw_id in form.getlist("rule_id[]"):
        try:
            rule_id = int(str(raw_id or "0"))
        except ValueError:
            rule_id = 0
        if not rule_id:
            continue
        label = str(form.get(f"rule_label_{rule_id}", "")).strip()
        try:
            sort_order = int(str(form.get(f"rule_order_{rule_id}", "0") or "0"))
        except ValueError:
            sort_order = 0
        try:
            step_order = int(str(form.get(f"rule_step_order_{rule_id}", "1") or "1"))
        except ValueError:
            step_order = 1
        step_name = str(form.get(f"rule_step_name_{rule_id}", "")).strip()
        is_blocking = str(form.get(f"rule_blocking_{rule_id}", "")).strip() == "1"
        help_text = str(form.get(f"rule_help_{rule_id}", "")).strip()
        if rules_repo.update_rule(
            rule_id, label, sort_order, step_order, step_name, is_blocking, help_text=help_text
        ):
            updated += 1

    # Nouveaux contrôles ajoutés dans des étapes existantes (un par étape, refonte
    # design : « + Ajouter un contrôle » dans chaque carte d'étape). Noms uniques
    # par étape (add_ctrl_*__<ordre_étape>) pour éviter toute collision de champ.
    seen_add: set[str] = set()
    for key in form.keys():
        if not key.startswith("add_ctrl_label__") or key in seen_add:
            continue
        seen_add.add(key)
        suffix = key[len("add_ctrl_label__"):]
        ctrl_label = str(form.get(key, "")).strip()
        if not ctrl_label:
            continue
        try:
            ctrl_step_order = int(suffix)
        except ValueError:
            ctrl_step_order = 1
        try:
            ctrl_order = int(str(form.get(f"add_ctrl_order__{suffix}", "0") or "0"))
        except ValueError:
            ctrl_order = 0
        ctrl_step_name = str(form.get(f"add_ctrl_stepname__{suffix}", "")).strip()
        ctrl_blocking = str(form.get(f"add_ctrl_blocking__{suffix}", "")).strip() == "1"
        if rules_repo.add_rule(
            product_name, ctrl_label, ctrl_order, user, ctrl_step_order, ctrl_step_name, ctrl_blocking
        ):
            updated += 1

    # Nouvelle étape QC (« + Ajouter une étape QC ») : crée son premier contrôle.
    new_step_label = str(form.get("add_step_label", "")).strip()
    if new_step_label:
        try:
            ns_order = int(str(form.get("add_step_order", "1") or "1"))
        except ValueError:
            ns_order = 1
        ns_name = str(form.get("add_step_name", "")).strip()
        ns_blocking = str(form.get("add_step_blocking", "")).strip() == "1"
        if rules_repo.add_rule(product_name, new_step_label, 1, user, ns_order, ns_name, ns_blocking):
            updated += 1

    ProductLogger(db).log(
        user,
        "*",
        "quality_rules_updated",
        None,
        {"product": product_name, "changed": updated, "new_rule": bool(new_step_label)},
    )
    db.commit()
    fid = filter_int(form.get("product_family_id", 0))
    cat = filter_int(form.get("category_id", 0))
    ref = filter_int(form.get("reference_id", 0))
    qc_rp: dict = {"msg": f"Regles QC mises a jour pour {product_name}."}
    if fid:
        qc_rp["product_family_id"] = fid
    if cat:
        qc_rp["category_id"] = cat
    if ref:
        qc_rp["reference_id"] = ref
    return redirect_to("/settings/quality-controls", **qc_rp)


@router.post("/settings/quality-controls/delete", name="settings_quality_controls_delete")
async def settings_quality_controls_delete(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    try:
        rule_id = int(str(form.get("rule_id", "0") or "0"))
    except ValueError:
        rule_id = 0
    deleted, label = QualityControlRuleRepository(db).delete_rule(rule_id)
    fid = filter_int(form.get("product_family_id", 0))
    cat = filter_int(form.get("category_id", 0))
    ref = filter_int(form.get("reference_id", 0))
    def _redir_qc(msg: str) -> RedirectResponse:
        p: dict = {"msg": msg}
        if fid:
            p["product_family_id"] = fid
        if cat:
            p["category_id"] = cat
        if ref:
            p["reference_id"] = ref
        return redirect_to("/settings/quality-controls", **p)
    if deleted:
        ProductLogger(db).log(user, "*", "quality_rule_deleted", {"label": label}, None)
        db.commit()
        return _redir_qc(f"Controle QC {label} supprime.")
    db.rollback()
    return _redir_qc("Controle QC introuvable.")


def _redir_qc_scope(form: Any, msg: str) -> RedirectResponse:
    params: dict = {"msg": msg}
    fid = filter_int(form.get("product_family_id", 0))
    cat = filter_int(form.get("category_id", 0))
    ref = filter_int(form.get("reference_id", 0))
    if fid:
        params["product_family_id"] = fid
    if cat:
        params["category_id"] = cat
    if ref:
        params["reference_id"] = ref
    return redirect_to("/settings/quality-controls", **params)


@router.post("/settings/quality-controls/procedure", name="settings_qc_procedure_upload")
async def settings_qc_procedure_upload(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    rule_id = filter_int(form.get("rule_id", 0))
    upload = form.get("procedure_pdf")
    if upload is None or not hasattr(upload, "read"):
        return _redir_qc_scope(form, "Aucun fichier PDF fourni.")
    content = await upload.read()
    ok, message = QualityControlRuleRepository(db).set_procedure_pdf(
        rule_id, getattr(upload, "filename", "procedure.pdf") or "procedure.pdf", content
    )
    if ok:
        ProductLogger(db).log(user, "*", "qc_procedure_pdf_set", None, {"rule_id": rule_id})
        db.commit()
    else:
        db.rollback()
    return _redir_qc_scope(form, message)


@router.post("/settings/quality-controls/procedure/delete", name="settings_qc_procedure_delete")
async def settings_qc_procedure_delete(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    rule_id = filter_int(form.get("rule_id", 0))
    if QualityControlRuleRepository(db).clear_procedure_pdf(rule_id):
        ProductLogger(db).log(user, "*", "qc_procedure_pdf_cleared", None, {"rule_id": rule_id})
        db.commit()
        return _redir_qc_scope(form, "Procédure PDF retirée.")
    db.rollback()
    return _redir_qc_scope(form, "Règle introuvable.")


@router.get("/quality-controls/{rule_id}/procedure.pdf", name="qc_procedure_pdf")
async def qc_procedure_pdf(rule_id: int, request: Request, db: Session = Depends(get_db)):
    # Accessible à tout utilisateur connecté (l'opérateur consulte la procédure
    # pendant le contrôle), pas seulement aux admins.
    user = require_web_user(request, db, ("superadmin", "admin", "operateur"))
    if isinstance(user, RedirectResponse):
        return user
    pdf = QualityControlRuleRepository(db).get_procedure_pdf(rule_id)
    if pdf is None:
        raise HTTPException(status_code=404, detail="Procédure introuvable.")
    return Response(
        content=pdf["content"],
        media_type=pdf["content_type"],
        headers={"Content-Disposition": f'inline; filename="{pdf["filename"]}"'},
    )


# --------------------------------------------------------------------------
# Distributeurs SAV (v2.60.0) : référentiel + correspondance client → distributeur
# --------------------------------------------------------------------------

_DISTRIB_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@router.get("/settings/distributeurs", name="settings_distributeurs")
async def settings_distributeurs(request: Request, msg: str = "", db: Session = Depends(get_db)):
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    repo = DistributeurRepository(db)
    distributeurs = repo.all()
    by_id = {d.id: d for d in distributeurs}
    mappings = [
        {"client": m.client, "distributeur": by_id.get(m.distributeur_id)}
        for m in repo.mappings()
    ]
    return render(
        request,
        "settings/distributeurs.html",
        {
            "title": "Distributeurs SAV",
            "user": user,
            "role": user.role,
            "message": msg,
            "distributeurs": distributeurs,
            "active_distributeurs": [d for d in distributeurs if d.actif],
            "mappings": mappings,
        },
    )


@router.post("/settings/distributeurs", name="settings_distributeurs_save")
async def settings_distributeurs_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    action = str(form.get("action", "create")).strip()
    repo = DistributeurRepository(db)

    if action == "delete":
        repo.delete(filter_int(form.get("distributeur_id", 0)))
        ProductLogger(db).log(user, "*", "distributeur_deleted", None, None)
        db.commit()
        return redirect_to("/settings/distributeurs", msg="Distributeur supprime.")

    nom = str(form.get("nom", "")).strip()
    email = str(form.get("email_sav", "")).strip()
    if not nom or not _DISTRIB_EMAIL_RE.fullmatch(email):
        return redirect_to("/settings/distributeurs", msg="Nom ou email SAV invalide.")
    data = {
        "nom": nom,
        "email_sav": email,
        "telephone": str(form.get("telephone", "")).strip(),
        "site_url": str(form.get("site_url", "")).strip(),
        "actif": str(form.get("actif", "")).strip() == "1",
    }
    if action == "update":
        repo.update(filter_int(form.get("distributeur_id", 0)), data)
        message = "Distributeur mis a jour."
    else:
        repo.create(data)
        message = "Distributeur ajoute."
    ProductLogger(db).log(user, "*", "distributeur_saved", None, {"nom": nom})
    db.commit()
    return redirect_to("/settings/distributeurs", msg=message)


@router.post("/settings/distributeurs/mapping", name="settings_distributeurs_mapping")
async def settings_distributeurs_mapping(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    repo = DistributeurRepository(db)
    client = str(form.get("client", "")).strip()
    if str(form.get("action", "set")).strip() == "remove":
        repo.remove_mapping(client)
        db.commit()
        return redirect_to("/settings/distributeurs", msg="Correspondance retiree.")

    distributeur_id = filter_int(form.get("distributeur_id", 0))
    if not client or not repo.get(distributeur_id):
        return redirect_to("/settings/distributeurs", msg="Client ou distributeur invalide.")
    repo.set_mapping(client, distributeur_id)
    ProductLogger(db).log(user, "*", "distributeur_mapping_set", None, {"client": client})
    db.commit()
    return redirect_to("/settings/distributeurs", msg="Correspondance enregistree.")
