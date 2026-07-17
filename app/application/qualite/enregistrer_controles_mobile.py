"""Cas d'usage MOBILE : enregistrement d'un lot de contrôles qualité (API).

Couche : application. Module métier : contrôle qualité (canal API mobile).
Équivalent mobile de ``enregistrer_controles_qualite`` : reçoit une liste d'``items``
JSON (au lieu d'un formulaire), gère les contrôles « legacy » à 3 colonnes quand
aucun ``checks`` détaillé n'est fourni, et TRACE la réécriture d'un contrôle déjà
validé (``controle_qualite_reecriture``, v2.30.0). Extrait de la route
``POST /api/mobile/quality/save`` — contrat APK figé (SKILL §10/§15).

Effets de bord : écritures BD (affectation, contrôles QC, statuts, alertes,
journaux) + ``commit``. Succès partiel : les produits en erreur sont ignorés.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.application.catalogue import _selected_category
from app.core.security import normalize_serial
from app.domain.constants import (
    FINISHED_MANUFACTURING_STATUS,
    MANUFACTURING_SHEET_STATUS,
    MISSING_ARTICLE_CHOICE,
    NON_CONFORMING_STATUS,
    QUALITY_IN_PROGRESS_STATUS,
    QUALITY_KO,
    QUALITY_OK,
    QUALITY_PENDING,
    UNASSIGNED_PRODUCT,
    is_missing_article_choice,
)
from app.domain.models import User
from app.domain.quality_details import (
    legacy_quality_columns,
    quality_overwrite_reason,
    quality_value,
)
from app.domain.repositories import (
    CategoryRepository,
    ProductAlertRepository,
    ProductLogger,
    ProductRepository,
    QualityControlRepository,
    QualityControlRuleRepository,
    RoleRepository,
    product_dict,
)
from app.domain.services.permission_resolver import PermissionResolver


@dataclass
class ResultatControlesQualiteMobile:
    """Résultat d'un lot de contrôles qualité mobile (mêmes champs que le web)."""

    saved: int = 0
    alerted: int = 0
    errors: list[str] = field(default_factory=list)
    attention_serials: list[str] = field(default_factory=list)


def _quality_details_from_item(
    item: dict[str, Any],
    rules: list[dict[str, Any]],
    step_order: int = 1,
) -> list[dict[str, Any]]:
    """Construit les détails de contrôle envoyés par le mobile (``item["checks"]``)."""
    raw_checks = item.get("checks")
    submitted: dict[str, str] = {}
    if isinstance(raw_checks, list):
        for check in raw_checks:
            if not isinstance(check, dict):
                continue
            key = str(check.get("rule_id") or check.get("label") or "").strip()
            if key:
                submitted[key] = quality_value(check.get("value"))
    elif isinstance(raw_checks, dict):
        submitted = {str(key): quality_value(value) for key, value in raw_checks.items()}

    details: list[dict[str, Any]] = []
    for index, rule in enumerate(rules):
        rule_id = str(rule.get("id") or "")
        label = str(rule.get("label") or "")
        fallback_key = f"default_{index}"
        value = (
            submitted.get(rule_id)
            or submitted.get(label)
            or submitted.get(fallback_key)
            or QUALITY_PENDING
        )
        rule_step_order = QualityControlRuleRepository._step_order(rule.get("step_order") or step_order)
        details.append(
            {
                "rule_id": rule_id,
                "label": label,
                "step_order": rule_step_order,
                "step_name": QualityControlRuleRepository._step_name(rule.get("step_name"), rule_step_order),
                "is_blocking": bool(rule.get("is_blocking", True)),
                "value": quality_value(value),
            }
        )
    return details


def enregistrer_controles_qualite_mobile(
    db: Session, user: User, items: list
) -> ResultatControlesQualiteMobile:
    """Enregistre les contrôles qualité du lot mobile, puis commit (succès partiel).

    Préconditions : ``items`` est une liste (vérifié par la route) ; CSRF/permissions
    en amont. Porte le ``commit`` unique final (SKILL §10).
    """
    products = ProductRepository(db)
    quality_controls = QualityControlRepository(db)
    quality_rules = QualityControlRuleRepository(db)
    logger = ProductLogger(db)
    result = ResultatControlesQualiteMobile()

    # RBAC (Lot R2) : seul un rôle détenant ``produits.modifier`` peut renommer un
    # produit à la volée (champ ``produit_new``) ; sinon la valeur est ignorée. On
    # résout la permission UNE fois pour tout le lot (les 3 rôles système gardent le
    # comportement d'avant : admin/superadmin oui, opérateur non).
    can_rename_product = PermissionResolver(
        RoleRepository(db).permission_map()
    ).has(user.role, "produits.modifier")

    for item in items:
        if not isinstance(item, dict):
            continue
        serial = normalize_serial(item.get("serial", ""))
        if not serial:
            continue
        product = products.find_active_by_serial(serial)
        if not product:
            result.errors.append(f"{serial} : produit actif introuvable.")
            result.attention_serials.append(serial)
            continue
        product_select = str(
            item.get("sous_ensemble_id")
            or item.get("product_category_id")
            or item.get("category_id")
            or item.get("produit")
            or item.get("product")
            or ""
        ).strip()
        product_new = str(item.get("produit_new") or "").strip()
        product_name, product_category_id = _selected_category(
            CategoryRepository(db),
            product_select,
            product_new if can_rename_product else "",
        )
        if is_missing_article_choice(product_name):
            ProductAlertRepository(db).create_missing_article(
                serial,
                user,
                MISSING_ARTICLE_CHOICE,
                str(item.get("commentaire") or ""),
            )
            logger.log(
                user,
                serial,
                "missing_article_alert",
                product_dict(product),
                {"requested": MISSING_ARTICLE_CHOICE},
            )
            result.alerted += 1
            continue
        if product_name and product_name != UNASSIGNED_PRODUCT and product_name != product.produit:
            old_product_snapshot = product_dict(product)
            assignment_action = "assigned" if product.produit == UNASSIGNED_PRODUCT else "updated"
            products.assign_category(serial, product_name, user, product_category_id)
            quality_controls.reset_for_serial(serial, user)
            db.flush()
            db.expire_all()
            logger.log(
                user,
                serial,
                assignment_action,
                old_product_snapshot,
                products.find_active_by_serial(serial),
            )
            product = products.find_active_by_serial(serial)
        if not product or product.produit == UNASSIGNED_PRODUCT:
            result.errors.append(f"{serial} : choisis le sous-ensemble avant d'enregistrer le controle.")
            result.attention_serials.append(serial)
            continue

        # RÉFÉRENCE incluse (recette prod BUG-7) : sans elle, les règles scopées
        # référence sont ignorées au save → « aucun contrôle = OK » et un « Non
        # conforme » bloquant passerait quand même. Parité avec l'affichage/le web.
        rules = quality_rules.active_for_product_ids(
            product.sous_ensemble_id,
            product.product_family_id,
            product.produit,
            reference_id=product.reference_id,
        )
        old = quality_controls.find_by_serial(serial)
        # v2.30.0 : réécriture d'un contrôle déjà validé → on ne bloque pas mais on
        # trace l'événement. Calcul AVANT toute mutation.
        overwrite_reason = quality_overwrite_reason(product.statut, old, product.emplacement)
        old_plan = QualityControlRuleRepository.quality_plan(rules, old)
        step_order = QualityControlRuleRepository._step_order(
            item.get("quality_step") or item.get("step_order") or old_plan["current_step"]
        )
        current_rules = [
            rule
            for rule in rules
            if QualityControlRuleRepository._step_order(rule.get("step_order")) == step_order
        ]
        details = _quality_details_from_item(item, current_rules, step_order)
        if not item.get("checks"):
            details = [
                {"rule_id": "", "label": "Controle visuel", "step_order": step_order, "step_name": f"Etape {step_order}", "is_blocking": True, "value": quality_value(item.get("controle_visuel"))},
                {"rule_id": "", "label": "Controle fonctionnel", "step_order": step_order, "step_name": f"Etape {step_order}", "is_blocking": True, "value": quality_value(item.get("controle_fonctionnel"))},
                {"rule_id": "", "label": "Controle etiquette", "step_order": step_order, "step_name": f"Etape {step_order}", "is_blocking": True, "value": quality_value(item.get("controle_etiquette"))},
            ]
        merged_details = QualityControlRuleRepository.merge_step_details(
            old.get("checks") if old else [],
            details,
            step_order,
        )
        next_plan = QualityControlRuleRepository.quality_plan(rules, {"checks": merged_details})
        resultat = QualityControlRuleRepository.result_from_plan(next_plan)
        controle_visuel, controle_fonctionnel, controle_etiquette = legacy_quality_columns(merged_details)

        quality_controls.upsert(
            {
                "serial": serial,
                "resultat": resultat,
                "controle_visuel": controle_visuel,
                "controle_fonctionnel": controle_fonctionnel,
                "controle_etiquette": controle_etiquette,
                "checks": merged_details,
                "current_step": next_plan["current_step"] or 1,
                "total_steps": next_plan["total_steps"],
                "completed_steps": next_plan["completed_steps"],
                "commentaire": str(item.get("commentaire") or ""),
                "updated_by": user.username,
            }
        )
        db.flush()
        new = quality_controls.find_by_serial(serial)
        logger.log(user, serial, "controle_qualite", old, new)
        if overwrite_reason:
            # Trace dédiée : réécriture d'un contrôle/produit déjà renseigné.
            logger.log(user, serial, "controle_qualite_reecriture", old, new)
        result.saved += 1
        if resultat == QUALITY_KO:
            old_product_snapshot = product_dict(products.find_active_by_serial(serial))
            products.update_status(serial, NON_CONFORMING_STATUS, user)
            db.flush()
            logger.log(
                user,
                serial,
                "status_changed",
                old_product_snapshot,
                products.find_active_by_serial(serial),
            )
            result.attention_serials.append(serial)
        elif resultat == QUALITY_OK:
            old_product_snapshot = product_dict(products.find_active_by_serial(serial))
            current_product = products.find_active_by_serial(serial)
            current_status = current_product.statut if current_product else ""
            if current_status not in {FINISHED_MANUFACTURING_STATUS, MANUFACTURING_SHEET_STATUS}:
                products.update_status(serial, MANUFACTURING_SHEET_STATUS, user)
                db.flush()
                logger.log(
                    user,
                    serial,
                    "status_changed",
                    old_product_snapshot,
                    products.find_active_by_serial(serial),
                )
        elif resultat != QUALITY_OK:
            old_product_snapshot = product_dict(products.find_active_by_serial(serial))
            next_step = next_plan.get("current_step") or 1
            products.update_status(serial, f"{QUALITY_IN_PROGRESS_STATUS} etape {next_step}", user)
            db.flush()
            logger.log(
                user,
                serial,
                "status_changed",
                old_product_snapshot,
                products.find_active_by_serial(serial),
            )
            result.attention_serials.append(serial)

    db.commit()
    return result
