"""Règles de contrôle qualité configurables (accès MySQL).

Couche : domaine (accès données). Module métier : contrôle qualité — règles.
``QualityControlRuleRepository`` gère les règles/points de contrôle QC : lecture
des règles actives d'une portée (produit complet / famille / sous-ensemble /
référence), CRUD, procédure PDF attachée, et délégations au moteur de plan
(``app.domain.quality_plan``). La logique de PORTÉE (clés, descripteurs, filtres)
vit dans ``quality_rule_scopes.py`` (mixin composé ci-dessous), de sorte que les
classmethods restent accessibles à l'IDENTIQUE via cette classe.

Extrait de l'ancien ``quality.py`` (955 L) — déplacement pur, comportement inchangé.
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.domain import quality_plan as _qp
from app.domain.constants import (
    UNASSIGNED_PRODUCT,
    is_missing_article_choice,
)
from app.domain.models import (
    ProductFamily,
    QualityControlRule,
    User,
    utc_now,
)
from app.domain.repositories.category import CategoryRepository
from app.domain.repositories.quality_rule_scopes import QualityRuleScopeMixin


class QualityControlRuleRepository(QualityRuleScopeMixin):
    """Regles QC configurables pour un Produit complet ou un sous-ensemble."""

    MAX_LABEL_LENGTH = 120
    MAX_STEP_NAME_LENGTH = _qp.MAX_STEP_NAME_LENGTH

    def __init__(self, db: Session) -> None:
        self.db = db

    @staticmethod
    def _step_order(value: object) -> int:
        return _qp.step_order(value)

    @classmethod
    def _step_name(cls, value: object, step_order: int = 1) -> str:
        return _qp.step_name(value, step_order)

    def active_for_target(self, target_name: str, default_if_missing: bool = True) -> list[dict[str, Any]]:
        descriptor = self._target_descriptor(target_name)
        if descriptor is None:
            return []
        rows = self.db.scalars(
            select(QualityControlRule)
            .where(
                self._target_filter(descriptor),
                QualityControlRule.is_active.is_(True),
            )
            .order_by(
                QualityControlRule.step_order.asc(),
                QualityControlRule.sort_order.asc(),
                QualityControlRule.id.asc(),
            )
        ).all()
        if not rows and default_if_missing:
            return self.default_rules(
                str(descriptor.get("product_name") or ""),
                sous_ensemble_id=descriptor.get("sous_ensemble_id"),
                product_family_id=descriptor.get("product_family_id"),
            )
        return [self._rule_dict(row) for row in rows]

    def active_for_product_ids(
        self,
        sous_ensemble_id: int | None,
        product_family_id: int | None = None,
        product_name: str = "",
        reference_id: int | None = None,
    ) -> list[dict[str, Any]]:
        family_rules: list[dict[str, Any]] = []
        if product_family_id:
            family_rules = self.active_for_target(
                self.family_target_key(product_family_id),
                default_if_missing=False,
            )
        # v2.64.0 : plus de contrôles « par défaut » — un sous-ensemble sans règle
        # reste vide (= aucun QC requis, le produit passe QC OK).
        subset_rules = self.active_for_target(
            self.subset_target_key(sous_ensemble_id) or product_name,
            default_if_missing=False,
        )
        # v2.31.0 : contrôles spécifiques à la référence, EN PLUS de ceux du
        # sous-ensemble. Pas de défaut : une référence sans règle propre hérite
        # simplement des contrôles de son sous-ensemble.
        reference_rules: list[dict[str, Any]] = []
        if reference_id:
            reference_rules = self.active_for_target(
                self.reference_target_key(reference_id),
                default_if_missing=False,
            )
        return family_rules + subset_rules + reference_rules

    def active_for_product(self, product_name: str, product_family: str = "") -> list[dict[str, Any]]:
        """Combine les controles du Produit complet et ceux du sous-ensemble.

        Les controles du Produit complet sont optionnels. Les controles du sous-ensemble
        gardent le comportement historique avec controles par defaut si rien n'est configure.
        """

        clean_product = str(product_name or "").strip()
        clean_family = str(product_family or "").strip()
        category = CategoryRepository(self.db).category_by_name(clean_product)
        family_id = int(category["family_id"] or 0) if category else 0
        if not family_id and clean_family:
            family = self.db.scalar(
                select(ProductFamily).where(ProductFamily.name == clean_family).limit(1)
            )
            family_id = int(family.id) if family else 0
        if category:
            return self.active_for_product_ids(
                int(category["id"]),
                family_id,
                clean_product,
            )
        family_rules: list[dict[str, Any]] = []
        if clean_family:
            family_rules = self.active_for_target(
                self.product_target_key(clean_family),
                default_if_missing=False,
            )
            if not family_rules and clean_family != clean_product:
                family_rules = self.active_for_target(clean_family, default_if_missing=False)
        subset_rules = self.active_for_target(clean_product, default_if_missing=False)
        return family_rules + subset_rules

    def active_by_product_ids(self, products: list[dict[str, Any]]) -> dict[Any, list[dict[str, Any]]]:
        rules_by_product: dict[Any, list[dict[str, Any]]] = {}
        for product in products:
            sous_ensemble_id = product.get("sous_ensemble_id")
            product_family_id = product.get("product_family_id")
            product_name = str(product.get("produit") or "").strip()
            if not product_name or product_name == UNASSIGNED_PRODUCT:
                continue
            rules = self.active_for_product_ids(
                int(sous_ensemble_id or 0) or None,
                int(product_family_id or 0) or None,
                product_name,
                # v2.40.0 : applique aussi les règles QC PROPRES à la référence du
                # produit (le résolveur les ajoute à celles du sous-ensemble). Sans
                # reference_id, comportement historique (règles réf. exclues).
                reference_id=int(product.get("reference_id") or 0) or None,
            )
            if sous_ensemble_id:
                rules_by_product[int(sous_ensemble_id)] = rules
            rules_by_product[product_name] = rules
        return rules_by_product

    def active_by_products(
        self,
        product_names: list[str],
        family_names_by_product: dict[str, str] | None = None,
    ) -> dict[str, list[dict[str, Any]]]:
        clean_names = sorted({str(name or "").strip() for name in product_names if str(name or "").strip()})
        if not clean_names:
            return {}
        family_map = family_names_by_product or {}
        return {
            name: self.active_for_product(name, family_map.get(name, ""))
            for name in clean_names
        }

    def all_configured_grouped(self) -> dict[str, list[dict[str, Any]]]:
        rows = self.db.scalars(
            select(QualityControlRule).order_by(
                QualityControlRule.product_family_id.asc(),
                QualityControlRule.sous_ensemble_id.asc(),
                QualityControlRule.product_name.asc(),
                QualityControlRule.step_order.asc(),
                QualityControlRule.sort_order.asc(),
                QualityControlRule.id.asc(),
            )
        ).all()
        grouped: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            if row.is_active:
                grouped.setdefault(self._rule_target_key(row), []).append(self._rule_dict(row))
        return grouped

    def ensure_defaults_for_products(self, product_names: list[Any], user: User) -> int:
        created = 0
        seen: set[str] = set()
        for item in product_names:
            if isinstance(item, dict):
                target = self.subset_target_key(item.get("id"))
                product_name = str(item.get("nom") or "").strip()
            else:
                product_name = str(item or "").strip()
                category = CategoryRepository(self.db).category_by_name(product_name)
                target = self.subset_target_key(category["id"]) if category else product_name
            if (
                not product_name
                or product_name == UNASSIGNED_PRODUCT
                or is_missing_article_choice(product_name)
                or target in seen
            ):
                continue
            seen.add(target)
            descriptor = self._target_descriptor(target)
            if descriptor is None:
                continue
            exists = self.db.scalar(
                select(QualityControlRule.id)
                .where(self._target_filter(descriptor), QualityControlRule.is_active.is_(True))
                .limit(1)
            )
            if exists:
                continue
            for index, label in enumerate(self.DEFAULT_RULES, start=1):
                self.db.add(
                    QualityControlRule(
                        product_name=product_name,
                        product_family_id=descriptor.get("product_family_id"),
                        sous_ensemble_id=descriptor.get("sous_ensemble_id"),
                        label=label,
                        step_order=1,
                        step_name=self.DEFAULT_STEP_NAME,
                        is_blocking=True,
                        sort_order=index,
                        is_active=True,
                        created_by_user_id=user.id,
                        created_at=utc_now(),
                    )
                )
                created += 1
        return created

    def add_rule(
        self,
        product_name: str,
        label: str,
        sort_order: int,
        user: User,
        step_order: int = 1,
        step_name: str = "",
        is_blocking: bool = True,
    ) -> QualityControlRule | None:
        descriptor = self._target_descriptor(product_name)
        clean_label = str(label or "").strip()[: self.MAX_LABEL_LENGTH]
        clean_step_order = self._step_order(step_order)
        clean_step_name = self._step_name(step_name, clean_step_order)
        if descriptor is None or not clean_label:
            return None
        clean_product = str(descriptor.get("product_name") or "").strip()
        if not clean_product or clean_product == UNASSIGNED_PRODUCT:
            return None
        existing = self.db.scalar(
            select(QualityControlRule.id)
            .where(
                self._target_filter(descriptor),
                QualityControlRule.label == clean_label,
                QualityControlRule.is_active.is_(True),
                QualityControlRule.step_order == clean_step_order,
            )
            .limit(1)
        )
        if existing:
            return None
        rule = QualityControlRule(
            product_name=clean_product,
            product_family_id=descriptor.get("product_family_id"),
            sous_ensemble_id=descriptor.get("sous_ensemble_id"),
            reference_id=descriptor.get("reference_id"),
            label=clean_label,
            step_order=clean_step_order,
            step_name=clean_step_name,
            is_blocking=bool(is_blocking),
            sort_order=max(0, int(sort_order or 0)),
            is_active=True,
            created_by_user_id=user.id,
            created_at=utc_now(),
        )
        self.db.add(rule)
        return rule

    def update_rule(
        self,
        rule_id: int,
        label: str,
        sort_order: int,
        step_order: int = 1,
        step_name: str = "",
        is_blocking: bool = True,
        help_text: str | None = None,
    ) -> bool:
        rule = self.db.get(QualityControlRule, int(rule_id))
        clean_label = str(label or "").strip()[: self.MAX_LABEL_LENGTH]
        if rule is None or not clean_label:
            return False
        clean_step_order = self._step_order(step_order)
        clean_step_name = self._step_name(step_name, clean_step_order)
        if rule.reference_id:
            target_filter = QualityControlRule.reference_id == rule.reference_id
        elif rule.sous_ensemble_id:
            target_filter = and_(
                QualityControlRule.sous_ensemble_id == rule.sous_ensemble_id,
                QualityControlRule.reference_id.is_(None),
            )
        elif rule.product_family_id:
            target_filter = and_(
                QualityControlRule.product_family_id == rule.product_family_id,
                QualityControlRule.sous_ensemble_id.is_(None),
            )
        else:
            target_filter = QualityControlRule.product_name == rule.product_name
        duplicate = self.db.scalar(
            select(QualityControlRule.id)
            .where(
                target_filter,
                QualityControlRule.label == clean_label,
                QualityControlRule.is_active.is_(True),
                QualityControlRule.step_order == clean_step_order,
                QualityControlRule.id != rule.id,
            )
            .limit(1)
        )
        if duplicate:
            return False
        rule.label = clean_label
        rule.step_order = clean_step_order
        rule.step_name = clean_step_name
        rule.is_blocking = bool(is_blocking)
        rule.sort_order = max(0, int(sort_order or 0))
        rule.is_active = True
        if help_text is not None:
            clean_help = str(help_text).strip()
            rule.help_text = clean_help or None
        rule.updated_at = utc_now()
        return True

    @classmethod
    def step_groups(cls, rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return _qp.step_groups(rules)

    @classmethod
    def quality_plan(
        cls,
        rules: list[dict[str, Any]],
        quality: dict[str, Any] | None,
    ) -> dict[str, Any]:
        return _qp.build_plan(rules, quality)

    @classmethod
    def merge_step_details(
        cls,
        existing_checks: list[dict[str, Any]] | None,
        submitted_checks: list[dict[str, Any]],
        step_order: int,
    ) -> list[dict[str, Any]]:
        return _qp.merge_step_details(existing_checks, submitted_checks, step_order)

    @classmethod
    def result_from_plan(cls, plan: dict[str, Any]) -> str:
        return _qp.result_from_plan(plan)

    def product_ready_for_stock(
        self,
        product_name: str,
        quality: dict[str, Any] | None,
        product_family: str = "",
    ) -> bool:
        """Produit prêt pour le stock quand toutes ses étapes QC sont OK.

        v2.64.0 : un produit SANS aucun contrôle QC configuré est considéré prêt
        (aucun QC requis → il passe « QC OK » directement)."""

        clean_product = str(product_name or "").strip()
        if (
            not clean_product
            or clean_product == UNASSIGNED_PRODUCT
            or is_missing_article_choice(clean_product)
        ):
            return False
        rules = self.active_for_product(clean_product, product_family)
        if not rules:
            return True
        plan = self.quality_plan(rules, quality)
        return bool(plan.get("all_ok"))

    def product_ready_for_stock_ids(
        self,
        sous_ensemble_id: int | None,
        product_family_id: int | None,
        quality: dict[str, Any] | None,
        product_name: str = "",
    ) -> bool:
        clean_product = str(product_name or "").strip()
        if (
            not clean_product
            or clean_product == UNASSIGNED_PRODUCT
            or is_missing_article_choice(clean_product)
        ):
            return False
        rules = self.active_for_product_ids(sous_ensemble_id, product_family_id, clean_product)
        if not rules:
            return True  # aucun QC configuré = QC OK, le produit passe (v2.64.0)
        plan = self.quality_plan(rules, quality)
        return bool(plan.get("all_ok"))

    def delete_rule(self, rule_id: int) -> tuple[bool, str]:
        rule = self.db.get(QualityControlRule, int(rule_id))
        if rule is None:
            return False, ""
        label = rule.label
        rule.is_active = False
        rule.updated_at = utc_now()
        return True, label

    # ---- Procédure PDF attachée au point de contrôle (v2.61.0) --------------

    MAX_PROCEDURE_PDF_BYTES = 20 * 1024 * 1024

    def set_procedure_pdf(
        self, rule_id: int, filename: str, content: bytes
    ) -> tuple[bool, str]:
        """Attache un PDF de procédure à une règle (validé par magic bytes)."""
        rule = self.db.get(QualityControlRule, int(rule_id))
        if rule is None:
            return False, "Règle introuvable."
        if not content or not bytes(content[:5]).startswith(b"%PDF-"):
            return False, "Le fichier doit être un PDF valide."
        if len(content) > self.MAX_PROCEDURE_PDF_BYTES:
            return False, "PDF trop volumineux (20 Mo max)."
        clean_name = str(filename or "").split("/")[-1].split("\\")[-1].strip()
        clean_name = re.sub(r"[^A-Za-z0-9._-]+", "-", clean_name) or "procedure.pdf"
        if not clean_name.lower().endswith(".pdf"):
            clean_name = f"{clean_name}.pdf"
        rule.procedure_pdf = content
        rule.procedure_pdf_filename = clean_name[:200]
        rule.procedure_pdf_content_type = "application/pdf"
        rule.updated_at = utc_now()
        return True, "Procédure PDF enregistrée."

    def clear_procedure_pdf(self, rule_id: int) -> bool:
        rule = self.db.get(QualityControlRule, int(rule_id))
        if rule is None:
            return False
        rule.procedure_pdf = None
        rule.procedure_pdf_filename = None
        rule.procedure_pdf_content_type = None
        rule.updated_at = utc_now()
        return True

    def get_procedure_pdf(self, rule_id: int) -> dict[str, Any] | None:
        """Contenu du PDF de procédure pour le service HTTP, ou None."""
        rule = self.db.get(QualityControlRule, int(rule_id))
        if rule is None or not rule.procedure_pdf or not rule.is_active:
            return None
        return {
            "filename": rule.procedure_pdf_filename or "procedure.pdf",
            "content_type": rule.procedure_pdf_content_type or "application/pdf",
            "content": rule.procedure_pdf,
        }
