"""Routes HTML : parametres (interface, mirror sync, fiche publique, QC)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse, Response

from app.application.logistique.champs_logistique import logistique_displayed_custom_fields
from app.application.settings import (
    definir_procedure_pdf,
    enregistrer_assets_fiche_publique,
    enregistrer_client,
    enregistrer_identite_plaque,
    enregistrer_message_accueil,
    enregistrer_regles_qc,
    enregistrer_sync_miroir,
    enregistrer_textes_interface,
    enregistrer_url_publique,
    supprimer_procedure_pdf,
    supprimer_regle_qc,
)
from app.core.auth import user_has_permission
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    verify_csrf,
)
from app.core.templating import render
from app.domain.constants import (
    UNASSIGNED_PRODUCT,
    is_missing_article_choice,
)
from app.domain.repositories import (
    AppSettingRepository,
    CategoryRepository,
    ClientRepository,
    NameplateRepository,
    ProductFieldRepository,
    QualityControlRuleRepository,
    ReferenceRepository,
)
from app.domain.repositories.nameplate import PRODUCT_FIELD_LABELS
from app.domain.mirror_sync import MirrorSyncService
from app.domain.public_assets import PublicAssetManager
from app.domain.services import build_public_token_url

from app.web.routes.access_control import require_web_user
from app.web.routes.public_sheet_preview import _public_sheet_preview_rows
from app.web.routes.routing import filter_int, is_live_fragment, redirect_to
from app.web.routes.rules_context import resolve_rules_family_context

router = APIRouter()
settings = get_settings()

async def _public_asset_update_from_form(form: Any, key: str) -> dict[str, Any]:
    upload = form.get(f"asset_{key}_file")
    file_payload = None
    if upload is not None and getattr(upload, "filename", ""):
        # Durcissement C2 : lecture bornée EN AMONT (max+1 du type d'asset) ;
        # ``_validate_file`` rejette proprement au-delà de la borne (et vérifie les
        # magic bytes). Le type ``sav_contact`` n'a pas de fichier (max_bytes 0).
        max_bytes = int(PublicAssetManager.PUBLIC_ASSETS[key]["max_bytes"])
        content = await upload.read(max_bytes + 1)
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
    user = require_web_user(request, db, permission="reglages.modifier")
    if isinstance(user, RedirectResponse):
        return user

    enregistrer_message_accueil(db, form, user)
    return redirect_to("/admin", msg="Message d'accueil mis a jour.")


@router.get("/settings/interface", name="settings_interface")
async def settings_interface(request: Request, msg: str = "", db: Session = Depends(get_db)):
    user = require_web_user(request, db, permission="reglages.systeme")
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
    user = require_web_user(request, db, permission="reglages.systeme")
    if isinstance(user, RedirectResponse):
        return user

    enregistrer_textes_interface(db, form, user)
    return redirect_to("/admin", msg="Personnalisation mise a jour.")


@router.get("/settings/product-fields", name="settings_product_fields")
async def settings_product_fields(
    request: Request, msg: str = "", db: Session = Depends(get_db)
):
    user = require_web_user(request, db, permission="reglages.systeme")
    if isinstance(user, RedirectResponse):
        return user
    return redirect_to(
        "/products/attributes",
        msg=msg or "La configuration des attributs de fiche se fait maintenant dans cet onglet.",
    )


@router.get("/settings/mirror-sync", name="settings_mirror_sync")
async def settings_mirror_sync(request: Request, msg: str = "", db: Session = Depends(get_db)):
    user = require_web_user(request, db, permission="reglages.systeme")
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
    selected_delivery_note_fields = service.clean_public_delivery_note_fields(
        public_sheet_settings.get("delivery_note_fields", [])
    )
    public_sheet_settings["fields"] = selected_fields
    public_sheet_settings["custom_field_ids"] = selected_custom_ids
    public_sheet_settings["bundle_fields"] = selected_bundle_fields
    public_sheet_settings["delivery_note_fields"] = selected_delivery_note_fields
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
            "public_delivery_note_fields": MirrorSyncService.PUBLIC_DELIVERY_NOTE_FIELDS,
            # Consultation client SAV (lot S5) : la liste blanche EN DUR est la
            # SEULE source des cases affichées — un champ absent du code ne peut
            # donc pas être coché, même par une écriture directe en base.
            "rma_public_fields": AppSettingRepository.RMA_PUBLIC_FIELDS,
            "rma_public_structure_fields": AppSettingRepository.RMA_PUBLIC_STRUCTURE_FIELDS,
            # R-2 (lot G) : valeur EFFECTIVE de la surface publique ``/sav``
            # (base si elle a été enregistrée une fois, sinon environnement). La
            # case doit refléter ce qui s'applique VRAIMENT, sinon enregistrer la
            # page refermerait la surface par surprise.
            "public_sav_enabled": settings_repo.public_sav_enabled(
                settings.public_sav_enabled
            ),
            "public_sav_enabled_env": settings.public_sav_enabled,
            "custom_fields": ProductFieldRepository(db).active_fields(),
            # Colonnes logistiques dynamiques cochables pour les BL (Lot 3) :
            # exactement les champs qui figurent dans le snapshot d'un bon
            # (champs « logistique » affichés — mêmes que ceux capturés à
            # l'expédition), pour que l'offre de cases colle aux données réelles.
            "delivery_note_custom_fields": logistique_displayed_custom_fields(db),
            "public_sheet_settings": public_sheet_settings,
            "public_preview_rows": _public_sheet_preview_rows(
                db, selected_fields, selected_custom_ids, selected_family_id,
                publish_reference=public_sheet_settings["publish_reference"],
                publish_sav_contact=public_sheet_settings["publish_sav_contact"],
            ),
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
    user = require_web_user(request, db, permission="reglages.systeme")
    if isinstance(user, RedirectResponse):
        return user
    message = enregistrer_sync_miroir(db, form, user)
    return redirect_to("/settings/mirror-sync", msg=message)


@router.get("/settings/public-product-sheet", name="settings_public_product_sheet")
async def settings_public_product_sheet(
    request: Request,
    msg: str = "",
    product_family_id: int = 0,
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, permission="reglages.modifier")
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
    # Mission Sync SQL gouvernance publication : la note « champs autorisés »
    # (près de la plaque) doit refléter la MÊME liste blanche que le chemin
    # miroir (serial forcé, champs inconnus retirés) — pas le JSON brut.
    public_sheet_settings["fields"] = selected_fields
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
            # Mission fiche-plaque unique (D3) : la case « affichage obligatoire »
            # n'est rendue/modifiable que pour un habilité ``reglages.systeme``
            # (admin/super-admin ; superadmin l'a par code). L'opérateur en est exclu.
            "nameplate_can_mandatory": user_has_permission(request, db, user, "reglages.systeme"),
            "public_base_url_value": settings_repo.get(settings_repo.PUBLIC_BASE_URL, ""),
            "public_base_url_effective": settings_repo.public_base_url(settings.mirror_base_url),
            "public_base_url_env": settings.mirror_base_url or "",
            "families": families,
            "selected_family_id": selected_family_id,
            "selected_family": selected_family,
            "public_assets": PublicAssetManager(settings).statuses(selected_family_id),
            "public_preview_rows": _public_sheet_preview_rows(
                db, selected_fields, selected_custom_ids, selected_family_id,
                publish_reference=public_sheet_settings["publish_reference"],
                publish_sav_contact=public_sheet_settings["publish_sav_contact"],
            ),
            # Mission Sync SQL gouvernance publication : note « champs
            # actuellement autorisés » près de l'éditeur de plaque.
            "public_sheet_settings": public_sheet_settings,
            "nameplate_template": NameplateRepository(db).template(),
            "nameplate_field_options": PRODUCT_FIELD_LABELS,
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
    user = require_web_user(request, db, permission="reglages.systeme")
    if isinstance(user, RedirectResponse):
        return user
    enregistrer_url_publique(db, form, user)
    fid = filter_int(form.get("product_family_id", 0))
    base_url_rp: dict = {"msg": "URL publique mise a jour. Les nouveaux QR codes l'utilisent."}
    if fid:
        base_url_rp["product_family_id"] = fid
    return redirect_to("/settings/public-product-sheet", **base_url_rp)


@router.post("/settings/nameplate-identity", name="settings_nameplate_identity_save")
async def settings_nameplate_identity_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="reglages.modifier")
    if isinstance(user, RedirectResponse):
        return user
    # D3 : seul un habilité ``reglages.systeme`` peut toucher aux obligations.
    can_edit_mandatory = user_has_permission(request, db, user, "reglages.systeme")
    enregistrer_identite_plaque(db, form, user, can_edit_mandatory=can_edit_mandatory)
    fid = filter_int(form.get("product_family_id", 0))
    rp: dict = {"msg": "Identité fabricant (plaque signalétique) mise à jour."}
    if fid:
        rp["product_family_id"] = fid
    return redirect_to("/settings/public-product-sheet", **rp)


@router.post("/settings/public-product-sheet", name="settings_public_product_sheet_save")
async def settings_public_product_sheet_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="reglages.modifier")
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
    _ok, assets_message = enregistrer_assets_fiche_publique(db, user, product_family_id, asset_updates)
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
    user = require_web_user(request, db, permission="qc.administrer")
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
    # v2.64.0 : plus de recréation automatique des contrôles par défaut — un
    # sous-ensemble peut rester VIDE (= aucun QC requis, le produit passe QC OK).
    configured = rules_repo.all_configured_grouped()

    def _target_rules(target: dict[str, Any]) -> list[dict[str, Any]]:
        if target["scope"] == "product":
            return configured.get(target["target_name"], [])
        # Une référence démarre VIDE (pas de contrôles par défaut) : ses règles
        # s'ajoutent à celles du sous-ensemble au moment du contrôle.
        # v2.64.0 : aucun contrôle « par défaut » injecté — un sous-ensemble (comme
        # une référence) sans règle reste VIDE (= aucun QC requis, le produit passe).
        return rules_repo.active_for_target(target["target_name"], default_if_missing=False)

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
    user = require_web_user(request, db, permission="qc.administrer")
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
    enregistrer_regles_qc(db, form, user, product_name)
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
    user = require_web_user(request, db, permission="qc.administrer")
    if isinstance(user, RedirectResponse):
        return user
    deleted, label = supprimer_regle_qc(db, form, user)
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
        return _redir_qc(f"Controle QC {label} supprime.")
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
    user = require_web_user(request, db, permission="qc.administrer")
    if isinstance(user, RedirectResponse):
        return user
    rule_id = filter_int(form.get("rule_id", 0))
    upload = form.get("procedure_pdf")
    if upload is None or not hasattr(upload, "read"):
        return _redir_qc_scope(form, "Aucun fichier PDF fourni.")
    # Durcissement C2 : lecture bornée EN AMONT (max+1) ; ``set_procedure_pdf``
    # rejette proprement au-delà de MAX_PROCEDURE_PDF_BYTES (et vérifie %PDF-).
    content = await upload.read(QualityControlRuleRepository.MAX_PROCEDURE_PDF_BYTES + 1)
    _ok, message = definir_procedure_pdf(
        db, user, rule_id, getattr(upload, "filename", "procedure.pdf") or "procedure.pdf", content
    )
    return _redir_qc_scope(form, message)


@router.post("/settings/quality-controls/procedure/delete", name="settings_qc_procedure_delete")
async def settings_qc_procedure_delete(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="qc.administrer")
    if isinstance(user, RedirectResponse):
        return user
    rule_id = filter_int(form.get("rule_id", 0))
    if supprimer_procedure_pdf(db, user, rule_id):
        return _redir_qc_scope(form, "Procédure PDF retirée.")
    return _redir_qc_scope(form, "Règle introuvable.")


@router.get("/quality-controls/{rule_id}/procedure.pdf", name="qc_procedure_pdf")
async def qc_procedure_pdf(rule_id: int, request: Request, db: Session = Depends(get_db)):
    # Accessible à tout utilisateur connecté (l'opérateur consulte la procédure
    # pendant le contrôle), pas seulement aux admins.
    user = require_web_user(request, db, permission="qc.effectuer")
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
# Fiche Client (v2.63.0) : registre des clients (nom, adresse, contact SAV).
# Chaque client porte son email SAV ; le champ « client » des produits pointe ici.
# La validation + les mutations vivent dans app/application/settings/clients.py.
# --------------------------------------------------------------------------


def _clients_context(db: Session, user: Any, message: str = "") -> dict[str, Any]:
    clients = ClientRepository(db).all()
    return {
        "title": "Fiche Client",
        "user": user,
        "role": user.role,
        "message": message,
        "clients": clients,
    }


def _clients_response(request: Request, db: Session, user: Any, message: str):
    """Fragment « sans refresh » si demandé (live-forms.js), sinon redirection."""
    if is_live_fragment(request):
        return render(
            request, "settings/_clients_body.html", _clients_context(db, user, message)
        )
    return redirect_to("/settings/clients", msg=message)


@router.get("/settings/clients", name="settings_clients")
async def settings_clients(request: Request, msg: str = "", db: Session = Depends(get_db)):
    user = require_web_user(request, db, permission="reglages.modifier")
    if isinstance(user, RedirectResponse):
        return user
    return render(request, "settings/clients.html", _clients_context(db, user, msg))


@router.post("/settings/clients", name="settings_clients_save")
async def settings_clients_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="reglages.modifier")
    if isinstance(user, RedirectResponse):
        return user

    message = enregistrer_client(db, user, form)
    return _clients_response(request, db, user, message)
