"""Cas d'usage : enregistrement d'un lot de contrôles qualité (fin de fab web).

Couche : application. Module métier : contrôle qualité.
Porte la transaction de l'action « Enregistrer les contrôles » : pour chaque
produit sélectionné, (ré)affecte éventuellement le sous-ensemble, calcule le plan
QC de l'étape courante, enregistre le contrôle, met à jour le statut produit
(OK → fiche de fin de fab ; KO → non conforme ; étape suivante sinon) et
journalise — le tout dans une transaction unique (succès partiel : les produits en
erreur sont ignorés avec un message). Extrait de la route ``POST /quality/save``
(SKILL §10/§15).

Comme les autres cas d'usage web, reçoit le ``form`` soumis (mapping lecture seule) :
compromis pragmatique assumé pour ne pas pré-extraire les dizaines de clés
dynamiques ``quality_check_<serial>_<rule>``. Aucune écriture HTTP ici (la route
pose les messages de session et redirige).

Effets de bord : écritures BD (affectation, contrôles QC, statuts, alertes
« article manquant », journaux) + ``commit``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.application.catalogue import _selected_category
from app.core.security import normalize_serial
from app.domain.constants import (
    ADMIN_ROLES,
    FINISHED_MANUFACTURING_STATUS,
    MANUFACTURING_SHEET_STATUS,
    MISSING_ARTICLE_CHOICE,
    NON_CONFORMING_STATUS,
    QUALITY_IN_PROGRESS_STATUS,
    QUALITY_KO,
    QUALITY_OK,
    UNASSIGNED_PRODUCT,
    is_missing_article_choice,
)
from app.domain.models import User
from app.domain.quality_details import legacy_quality_columns, quality_value
from app.domain.repositories import (
    CategoryRepository,
    ProductAlertRepository,
    ProductLogger,
    ProductRepository,
    QualityControlRepository,
    QualityControlRuleRepository,
    product_dict,
)


@dataclass
class ResultatControlesQualite:
    """Résultat d'un lot de contrôles qualité.

    ``saved`` : contrôles enregistrés ; ``alerted`` : alertes « sous-ensemble à
    créer » émises ; ``errors`` : messages par produit ; ``attention_serials`` :
    numéros à re-signaler à l'écran (erreurs, KO ou étape suivante).
    """

    saved: int = 0
    alerted: int = 0
    errors: list[str] = field(default_factory=list)
    attention_serials: list[str] = field(default_factory=list)


def _quality_details_from_form(
    form: Any,
    serial: str,
    rules: list[dict[str, Any]],
    step_order: int,
) -> list[dict[str, Any]]:
    """Construit les détails de contrôle saisis pour un produit et une étape."""
    details: list[dict[str, Any]] = []
    for index, rule in enumerate(rules):
        rule_key = str(rule.get("id") or f"default_{index}")
        value = quality_value(form.get(f"quality_check_{serial}_{rule_key}", ""))
        details.append(
            {
                "rule_id": str(rule.get("id") or ""),
                "label": str(rule.get("label") or ""),
                "step_order": QualityControlRuleRepository._step_order(rule.get("step_order") or step_order),
                "step_name": QualityControlRuleRepository._step_name(
                    rule.get("step_name"),
                    QualityControlRuleRepository._step_order(rule.get("step_order") or step_order),
                ),
                "is_blocking": bool(rule.get("is_blocking", True)),
                "value": value,
            }
        )
    return details


def enregistrer_controles_qualite(db: Session, user: User, form) -> ResultatControlesQualite:  # type: ignore[no-untyped-def]
    """Enregistre les contrôles qualité du lot soumis, puis commit.

    Préconditions : CSRF/permissions vérifiés par la route. Porte le ``commit``
    unique final (SKILL §10). Retour : compteurs + erreurs pour les messages de la
    route.
    """
    serials = [normalize_serial(value) for value in form.getlist("serial[]")]
    commentaires = list(form.getlist("commentaire_qualite[]"))
    product_names = list(form.getlist("produit[]"))
    product_news = list(form.getlist("produit_new[]"))
    quality_steps = list(form.getlist("quality_step[]"))
    products = ProductRepository(db)
    categories_repo = CategoryRepository(db)
    quality_controls = QualityControlRepository(db)
    quality_rules = QualityControlRuleRepository(db)
    logger = ProductLogger(db)
    result = ResultatControlesQualite()

    for index, serial in enumerate(serials):
        if not serial:
            continue
        product = products.find_active_by_serial(serial)
        if not product:
            result.errors.append(f"{serial} : produit actif introuvable.")
            result.attention_serials.append(serial)
            continue
        product_select = str(product_names[index] if index < len(product_names) else "").strip()
        product_new = str(product_news[index] if index < len(product_news) else "").strip()
        product_name, product_category_id = _selected_category(
            categories_repo,
            product_select,
            product_new if user.role in ADMIN_ROLES else "",
        )
        if is_missing_article_choice(product_name):
            ProductAlertRepository(db).create_missing_article(
                serial,
                user,
                MISSING_ARTICLE_CHOICE,
                commentaires[index] if index < len(commentaires) else "",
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

        old = quality_controls.find_by_serial(serial)
        rules = quality_rules.active_for_product_ids(
            product.sous_ensemble_id,
            product.product_family_id,
            product.produit,
        )
        old_plan = QualityControlRuleRepository.quality_plan(rules, old)
        try:
            step_order = int(str(quality_steps[index] if index < len(quality_steps) else old_plan["current_step"]))
        except ValueError:
            step_order = int(old_plan["current_step"] or 1)
        current_rules = [
            rule
            for rule in rules
            if QualityControlRuleRepository._step_order(rule.get("step_order")) == step_order
        ]
        details = _quality_details_from_form(form, serial, current_rules, step_order)
        merged_details = QualityControlRuleRepository.merge_step_details(
            old.get("checks") if old else [],
            details,
            step_order,
        )
        next_plan = QualityControlRuleRepository.quality_plan(
            rules,
            {"checks": merged_details},
        )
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
                "commentaire": commentaires[index] if index < len(commentaires) else "",
                "updated_by": user.username,
            }
        )
        db.flush()
        new = quality_controls.find_by_serial(serial)
        logger.log(user, serial, "controle_qualite", old, new)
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
