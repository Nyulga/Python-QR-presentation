"""Payloads et controles partages du contrat mobile.

Couche presentation API mobile. Le module construit les payloads session,
base et fiche produit consommes par l'APK, et centralise les petits gardes de
role/categorie reutilises par les routes mobiles.
"""

from __future__ import annotations

from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.auth import get_permission_resolver
from app.core.security import csrf_token, normalize_serial
from app.domain.constants import (
    FINISHED_MANUFACTURING_STATUS,
    MANUFACTURING_SHEET_STATUS,
    QUALITY_OK,
    QUALITY_RESULT_LABELS,
    STOCK_LOCATION,
    UNASSIGNED_PRODUCT,
)
from app.domain.models import User
from app.domain.repositories import (
    AppSettingRepository,
    CategoryRepository,
    ProductFieldRepository,
    ProductLogger,
    ProductRepository,
    QualityControlRepository,
    QualityControlRuleRepository,
    ReferenceRepository,
)
from app.domain.services import RolePolicy
from app.domain.services.permission_resolver import SUPERADMIN_ROLE

# RBAC (Lot R4) puis contrat mobile 1.2 (Lot C4) : capacités annoncées dans le
# payload de session (login ET /me) — décisions figées avec Codex
# (MISSION_PARTAGEE_MOBILE_1_2_CLAUDE_CODEX.md, §5). Liste stable de noms,
# INDÉPENDANTE des permissions RBAC (« fonction techniquement disponible côté
# serveur » vs « utilisateur autorisé »). Champ ADDITIF : un APK 1.1.2 l'ignore
# (jamais lu). Absent = non supporté (règle de fallback côté APK). Le C4 ajoute :
#   - products.cursor_pagination : /api/mobile/products accepte ?cursor=…&limit=…
#     et renvoie {products, next_cursor, has_more} (réponse legacy par défaut) ;
#   - batch.scan_check           : POST /api/mobile/batch/scan/check (partiel) ;
#   - batch.status_transition    : POST /api/mobile/batch/status (tout-ou-rien) ;
#   - idempotency.v1             : en-tête Idempotency-Key sur les batchs mutants ;
#   - scan.return_sav            : retour SAV au scan d'un produit expédié
#                                  (addendum C4, décision PO 2026-07-18) ;
#   - scan.ship                  : expédition proposée au scan d'un produit EN
#                                  STOCK (C4bis, décision PO 2026-07-23) —
#                                  parallèle strict de return_sav (cf. §9).
# Contrat complet : docs/api/MOBILE_API_1_2.md.
MOBILE_API_CAPABILITIES: tuple[str, ...] = (
    "rbac.permissions",
    "products.cursor_pagination",
    "batch.scan_check",
    "batch.status_transition",
    "idempotency.v1",
    "scan.return_sav",
    "scan.ship",
    "rma.mobile",
    "rma.attach_photo",
)


def mobile_session_payload(request: Request, user: User, categories: CategoryRepository) -> dict[str, Any]:
    policy = RolePolicy(user.role)
    settings_repo = AppSettingRepository(categories.db)
    # Cascade Références (contrat mobile C15) exposée dès la session (login/me) :
    # `reference_tree` = map sous_ensemble_id -> [références actives] pour le menu
    # déroulant après le choix du sous-ensemble ; `references` = même liste à plat.
    # Objet réf. = { id, sous_ensemble_id, family_id, code, designation, is_active }.
    reference_tree = ReferenceRepository(categories.db).by_category_map(include_inactive=False)
    references_flat = [ref for refs in reference_tree.values() for ref in refs]
    # RBAC (Lot R4) : champs ADDITIFS pour le futur APK 1.2 — décisions figées avec
    # Codex. `is_superadmin` reste tel quel (compat 1.1.2, MainActivity.kt compare
    # encore les chaînes de rôle) ; `permissions` = permissions RÉELLES du rôle
    # (résolveur mis en cache par requête, superadmin = tout par code) ;
    # `api_capabilities` annonce que le serveur sait exposer `permissions`.
    resolver = get_permission_resolver(request, categories.db)
    return {
        "user": {"username": user.username, "role": user.role},
        "is_superadmin": user.role == SUPERADMIN_ROLE,
        "permissions": sorted(resolver.permissions_for(user.role)),
        "api_capabilities": list(MOBILE_API_CAPABILITIES),
        "csrf_token": csrf_token(request),
        "categories": policy.categories(categories),
        "product_families": categories.family_rows(),
        "product_categories": categories.category_payload(),
        "category_tree": categories.category_tree(),
        "references": references_flat,
        "reference_tree": reference_tree,
        "statuses": policy.statuses(),
        "system_field_options": settings_repo.product_system_field_options(),
        "site_url": str(request.base_url),
    }


def mobile_base_payload(request: Request, user: User, categories: CategoryRepository) -> dict[str, Any]:
    policy = RolePolicy(user.role)
    settings_repo = AppSettingRepository(categories.db)
    # Cascade Références (contrat mobile C15) : arbre sous_ensemble_id -> [références
    # actives] pour alimenter le menu déroulant après le choix du sous-ensemble, +
    # liste à plat pour un accès direct. Archivées exclues (l'opérateur ne les choisit
    # pas). Objet réf. = { id, sous_ensemble_id, family_id, code, designation, is_active }.
    reference_tree = ReferenceRepository(categories.db).by_category_map(include_inactive=False)
    references_flat = [ref for refs in reference_tree.values() for ref in refs]
    return {
        "user": {"username": user.username, "role": user.role},
        "csrf_token": csrf_token(request),
        "is_admin": policy.is_admin,
        "is_superadmin": user.role == "superadmin",
        "categories": policy.categories(categories),
        "product_families": categories.family_rows(),
        "product_categories": categories.category_payload(),
        "category_tree": categories.category_tree(),
        "all_categories": categories.selectable_categories(),
        "operator_categories": categories.selectable_categories(),
        "references": references_flat,
        "reference_tree": reference_tree,
        "statuses": policy.statuses(),
        "unassigned_product": UNASSIGNED_PRODUCT,
        "system_field_options": settings_repo.product_system_field_options(),
        "ui_texts": settings_repo.ui_texts(),
    }


def mobile_product_payload(
    request: Request,
    user: User,
    db: Session,
    serial: str = "",
    message: str = "",
) -> dict[str, Any]:
    products = ProductRepository(db)
    categories = CategoryRepository(db)
    field_repo = ProductFieldRepository(db)
    app_settings = AppSettingRepository(db)
    product_labels = app_settings.product_field_labels()
    system_options = app_settings.product_system_field_options()
    quality_controls = QualityControlRepository(db)
    quality_rules = QualityControlRuleRepository(db)
    serial = normalize_serial(serial)
    product = products.find_active_by_serial(serial) if serial else None
    product_detail = products.detail_by_serial(serial) if product else None
    quality = quality_controls.find_by_serial(serial) if product else None
    quality_alerts = products.quality_candidates(10)
    rule_rows = list(quality_alerts)
    if product_detail and product and product.produit != UNASSIGNED_PRODUCT:
        rule_rows.append(product_detail)
    rules_by_product = quality_rules.active_by_product_ids(rule_rows)
    payload = mobile_base_payload(request, user, categories)
    payload.update(
        {
            "message": message,
            "stats": products.stats(),
            "quality_stats": quality_controls.stats(),
            "quality_alerts": quality_alerts,
            "quality_by_serial": quality_controls.find_by_serials(
                [row["serial"] for row in quality_alerts]
            ),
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
            "custom_fields": field_repo.active_fields(
                "general",
                product.sous_ensemble_id if product else None,
                product.reference_id if product else None,
            ),
            "custom_values": field_repo.values_for_product(product.id if product else None),
            "system_field_options": system_options,
            "quality_control": quality,
            "product_logs": ProductLogger(db).recent_for_serial(serial, 10) if product else [],
            "quality_labels": QUALITY_RESULT_LABELS,
            "quality_ok": QUALITY_OK,
            "stock_status": STOCK_LOCATION,
            "finished_manufacturing_status": FINISHED_MANUFACTURING_STATUS,
            "manufacturing_sheet_status": MANUFACTURING_SHEET_STATUS,
            "quality_rules_by_product": rules_by_product,
            # Plan lu par la clé SÉRIE (exacte par produit : les clés
            # sous-ensemble/nom sont partagées et mélangent les références).
            "quality_plan": QualityControlRuleRepository.quality_plan(
                rules_by_product.get(
                    product.serial,
                    rules_by_product.get(
                        product.sous_ensemble_id or product.produit,
                        [],
                    ),
                ) if product else [],
                quality,
            ) if product and product.produit != UNASSIGNED_PRODUCT else None,
        }
    )
    return payload


def _selected_category(
    categories_repo: CategoryRepository,
    raw_value: object,
    new_value: str = "",
    family_id: int | None = None,
) -> tuple[str, int | None]:
    clean_value = str(raw_value or "").strip()
    clean_new = str(new_value or "").strip()
    if clean_value == "Creer un nouvel article" and not clean_new:
        return "", None
    if clean_value == "Creer un nouvel article" and clean_new:
        categories_repo.add(clean_new, family_id)
        category = categories_repo.category_by_name(clean_new)
        return clean_new, int(category["id"]) if category else None
    try:
        category_id = int(clean_value or "0")
    except ValueError:
        category_id = 0
    category = categories_repo.resolve_category(category_id, clean_value)
    if category:
        return str(category["nom"]), int(category["id"])
    return clean_value, None
