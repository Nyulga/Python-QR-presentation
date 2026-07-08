"""Repositories du controle qualite."""

from __future__ import annotations

import json
import re
from typing import Any

from sqlalchemy import and_, case, delete, func, or_, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.orm import Session

from app.domain.repositories.category import CategoryRepository
from app.domain import quality_plan as _qp
from app.domain.constants import (
    QUALITY_KO,
    QUALITY_OK,
    QUALITY_PENDING,
    QUALITY_RESULT_LABELS,
    UNASSIGNED_PRODUCT,
    is_missing_article_choice,
)
from app.domain.models import (
    Category,
    Product,
    ProductFamily,
    QualityControl,
    QualityControlHistory,
    QualityControlRule,
    Reference,
    User,
    utc_now,
)

def quality_control_dict(quality: QualityControl | None) -> dict[str, Any] | None:
    if quality is None:
        return None
    details: list[dict[str, Any]] = []
    if quality.details_json:
        try:
            parsed = json.loads(quality.details_json)
        except json.JSONDecodeError:
            parsed = []
        if isinstance(parsed, list):
            details = [item for item in parsed if isinstance(item, dict)]
    return {
        "id": quality.id,
        "serial": quality.serial,
        "resultat": quality.resultat,
        "controle_visuel": quality.controle_visuel,
        "controle_fonctionnel": quality.controle_fonctionnel,
        "controle_etiquette": quality.controle_etiquette,
        "checks": details,
        "current_step": quality.current_step,
        "total_steps": quality.total_steps,
        "completed_steps": quality.completed_steps,
        "commentaire": quality.commentaire,
        "updated_by": quality.updated_by,
        "created_at": quality.created_at,
        "updated_at": quality.updated_at,
    }


def quality_history_dict(row: QualityControlHistory) -> dict[str, Any]:
    """Instantané d'historique QC pour l'affichage (A27)."""
    details: list[dict[str, Any]] = []
    if row.details_json:
        try:
            parsed = json.loads(row.details_json)
        except json.JSONDecodeError:
            parsed = []
        if isinstance(parsed, list):
            details = [item for item in parsed if isinstance(item, dict)]
    return {
        "id": row.id,
        "serial": row.serial,
        "event": row.event,
        "resultat": row.resultat,
        "resultat_label": QUALITY_RESULT_LABELS.get(row.resultat, row.resultat),
        "controle_visuel": row.controle_visuel,
        "controle_fonctionnel": row.controle_fonctionnel,
        "controle_etiquette": row.controle_etiquette,
        "checks": details,
        "current_step": row.current_step,
        "total_steps": row.total_steps,
        "completed_steps": row.completed_steps,
        "commentaire": row.commentaire,
        "updated_by": row.updated_by,
        "recorded_at": row.recorded_at,
    }


class QualityControlRuleRepository:
    """Regles QC configurables pour un Produit complet ou un sous-ensemble."""

    DEFAULT_STEP_NAME = _qp.DEFAULT_STEP_NAME
    DEFAULT_RULES = (
        "Controle visuel",
        "Controle fonctionnel",
        "Controle etiquette",
    )
    MAX_LABEL_LENGTH = 120
    MAX_STEP_NAME_LENGTH = _qp.MAX_STEP_NAME_LENGTH
    PRODUCT_SCOPE_PREFIX = "__product__:"
    FAMILY_SCOPE_PREFIX = "family:"
    SUBSET_SCOPE_PREFIX = "subset:"
    REFERENCE_SCOPE_PREFIX = "reference:"

    def __init__(self, db: Session) -> None:
        self.db = db

    @staticmethod
    def _step_order(value: object) -> int:
        return _qp.step_order(value)

    @classmethod
    def _step_name(cls, value: object, step_order: int = 1) -> str:
        return _qp.step_name(value, step_order)

    @classmethod
    def product_target_key(cls, product_family: str) -> str:
        clean_family = str(product_family or "").strip()[:120]
        return f"{cls.PRODUCT_SCOPE_PREFIX}{clean_family}" if clean_family else ""

    @classmethod
    def family_target_key(cls, family_id: int | None) -> str:
        clean_id = int(family_id or 0)
        return f"{cls.FAMILY_SCOPE_PREFIX}{clean_id}" if clean_id else ""

    @classmethod
    def subset_target_key(cls, category_id: int | None) -> str:
        clean_id = int(category_id or 0)
        return f"{cls.SUBSET_SCOPE_PREFIX}{clean_id}" if clean_id else ""

    @classmethod
    def reference_target_key(cls, reference_id: int | None) -> str:
        clean_id = int(reference_id or 0)
        return f"{cls.REFERENCE_SCOPE_PREFIX}{clean_id}" if clean_id else ""

    @staticmethod
    def default_rules(product_name: str = "", *, sous_ensemble_id: int | None = None, product_family_id: int | None = None) -> list[dict[str, Any]]:
        return [
            {
                "id": None,
                "product_name": product_name,
                "product_family_id": product_family_id,
                "sous_ensemble_id": sous_ensemble_id,
                "reference_id": None,
                "target_key": QualityControlRuleRepository.subset_target_key(sous_ensemble_id)
                or QualityControlRuleRepository.family_target_key(product_family_id)
                or product_name,
                "label": label,
                "step_order": 1,
                "step_name": QualityControlRuleRepository.DEFAULT_STEP_NAME,
                "is_blocking": True,
                "sort_order": index,
                "is_default": True,
                "help_text": "",
                "has_procedure_pdf": False,
                "procedure_pdf_filename": "",
            }
            for index, label in enumerate(QualityControlRuleRepository.DEFAULT_RULES, start=1)
        ]

    @staticmethod
    def _rule_dict(rule: QualityControlRule) -> dict[str, Any]:
        target_key = (
            QualityControlRuleRepository.reference_target_key(rule.reference_id)
            or QualityControlRuleRepository.subset_target_key(rule.sous_ensemble_id)
            or QualityControlRuleRepository.family_target_key(rule.product_family_id)
            or rule.product_name
        )
        return {
            "id": rule.id,
            "product_name": rule.product_name,
            "product_family_id": rule.product_family_id,
            "sous_ensemble_id": rule.sous_ensemble_id,
            "reference_id": rule.reference_id,
            "target_key": target_key,
            "label": rule.label,
            "step_order": rule.step_order,
            "step_name": rule.step_name,
            "is_blocking": bool(rule.is_blocking),
            "sort_order": rule.sort_order,
            "is_default": False,
            "help_text": rule.help_text or "",
            # Indicateur « a un PDF » basé sur le nom de fichier : évite de charger
            # le BLOB (procedure_pdf) à chaque listing.
            "has_procedure_pdf": bool(rule.procedure_pdf_filename),
            "procedure_pdf_filename": rule.procedure_pdf_filename or "",
            "created_at": rule.created_at,
            "updated_at": rule.updated_at,
        }

    def _target_descriptor(self, target_name: str) -> dict[str, Any] | None:
        clean_target = str(target_name or "").strip()
        if not clean_target:
            return None

        if clean_target.startswith(self.FAMILY_SCOPE_PREFIX):
            try:
                family_id = int(clean_target.removeprefix(self.FAMILY_SCOPE_PREFIX))
            except ValueError:
                return None
            family = self.db.get(ProductFamily, family_id)
            if family is None:
                return None
            legacy_name = self.product_target_key(family.name)
            return {
                "scope": "product",
                "target_key": self.family_target_key(family.id),
                "product_name": legacy_name,
                "product_family_id": int(family.id),
                "sous_ensemble_id": None,
                "display_name": family.name,
            }

        if clean_target.startswith(self.REFERENCE_SCOPE_PREFIX):
            try:
                reference_id = int(clean_target.removeprefix(self.REFERENCE_SCOPE_PREFIX))
            except ValueError:
                return None
            reference = self.db.get(Reference, reference_id)
            if reference is None:
                return None
            category = self.db.get(Category, reference.sous_ensemble_id)
            return {
                "scope": "reference",
                "target_key": self.reference_target_key(reference.id),
                "product_name": category.nom if category else "",
                "product_family_id": reference.family_id,
                "sous_ensemble_id": reference.sous_ensemble_id,
                "reference_id": int(reference.id),
                "display_name": reference.code,
            }

        if clean_target.startswith(self.SUBSET_SCOPE_PREFIX):
            try:
                category_id = int(clean_target.removeprefix(self.SUBSET_SCOPE_PREFIX))
            except ValueError:
                return None
            category = self.db.get(Category, category_id)
            if category is None:
                return None
            return {
                "scope": "subset",
                "target_key": self.subset_target_key(category.id),
                "product_name": category.nom,
                "product_family_id": category.family_id,
                "sous_ensemble_id": int(category.id),
                "display_name": category.nom,
            }

        if clean_target.startswith(self.PRODUCT_SCOPE_PREFIX):
            family_name = clean_target.removeprefix(self.PRODUCT_SCOPE_PREFIX)
            family = self.db.scalar(
                select(ProductFamily).where(ProductFamily.name == family_name).limit(1)
            )
            return {
                "scope": "product",
                "target_key": self.family_target_key(family.id) if family else clean_target,
                "product_name": clean_target,
                "product_family_id": int(family.id) if family else None,
                "sous_ensemble_id": None,
                "display_name": family_name,
            }

        category = self.db.scalar(select(Category).where(Category.nom == clean_target).limit(1))
        return {
            "scope": "subset",
            "target_key": self.subset_target_key(category.id) if category else clean_target,
            "product_name": clean_target,
            "product_family_id": category.family_id if category else None,
            "sous_ensemble_id": int(category.id) if category else None,
            "display_name": clean_target,
        }

    def _target_filter(self, descriptor: dict[str, Any]) -> Any:
        product_family_id = descriptor.get("product_family_id")
        sous_ensemble_id = descriptor.get("sous_ensemble_id")
        reference_id = descriptor.get("reference_id")
        legacy_name = str(descriptor.get("product_name") or "")
        if reference_id:
            return QualityControlRule.reference_id == int(reference_id)
        # Les niveaux famille / sous-ensemble / produit NE capturent JAMAIS une
        # règle scopée référence : celle-ci porte le sous_ensemble_id ET le
        # product_name du parent (donc le fallback legacy product_name la
        # rattraperait). On impose reference_id IS NULL à tous ces niveaux.
        no_reference = QualityControlRule.reference_id.is_(None)
        if sous_ensemble_id:
            return and_(
                no_reference,
                or_(
                    QualityControlRule.sous_ensemble_id == int(sous_ensemble_id),
                    QualityControlRule.product_name == legacy_name,
                ),
            )
        if product_family_id:
            return and_(
                no_reference,
                or_(
                    and_(
                        QualityControlRule.product_family_id == int(product_family_id),
                        QualityControlRule.sous_ensemble_id.is_(None),
                    ),
                    QualityControlRule.product_name == legacy_name,
                ),
            )
        return and_(no_reference, QualityControlRule.product_name == legacy_name)

    def _rule_target_key(self, rule: QualityControlRule) -> str:
        return (
            self.subset_target_key(rule.sous_ensemble_id)
            or self.family_target_key(rule.product_family_id)
            or rule.product_name
        )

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


class QualityControlRepository:
    """Controle qualite associe a chaque numero de serie."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def find_by_serial(self, serial: str) -> dict[str, Any] | None:
        row = self.db.scalar(
            select(QualityControl).where(QualityControl.serial == serial).limit(1)
        )
        return quality_control_dict(row)

    def find_by_serials(self, serials: list[str]) -> dict[str, dict[str, Any]]:
        if not serials:
            return {}
        rows = self.db.scalars(
            select(QualityControl).where(QualityControl.serial.in_(serials))
        ).all()
        return {row.serial: quality_control_dict(row) or {} for row in rows}

    def stats(self) -> dict[str, int]:
        base_product = (
            Product.deleted_at.is_(None)
            & (Product.produit != UNASSIGNED_PRODUCT)
            & Product.produit.notlike("Article non cr%")
        )
        row = self.db.execute(
            select(
                func.coalesce(
                    func.sum(case((base_product & (QualityControl.resultat == QUALITY_OK), 1), else_=0)),
                    0,
                ).label("ok"),
                func.coalesce(
                    func.sum(case((base_product & (QualityControl.resultat == QUALITY_KO), 1), else_=0)),
                    0,
                ).label("ko"),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                base_product
                                & (
                                    QualityControl.id.is_(None)
                                    | (QualityControl.resultat != QUALITY_OK)
                                ),
                                1,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ).label("a_traiter"),
            )
            .select_from(Product)
            .outerjoin(QualityControl, Product.serial == QualityControl.serial)
        ).one()
        return {
            "ok": int(row.ok or 0),
            "ko": int(row.ko or 0),
            "a_traiter": int(row.a_traiter or 0),
        }

    def upsert(self, data: dict[str, Any]) -> None:
        details = data.get("checks")
        details_json = json.dumps(details, ensure_ascii=False) if isinstance(details, list) else None
        stmt = mysql_insert(QualityControl).values(
            serial=data["serial"],
            resultat=data["resultat"],
            controle_visuel=data["controle_visuel"],
            controle_fonctionnel=data["controle_fonctionnel"],
            controle_etiquette=data["controle_etiquette"],
            details_json=details_json,
            current_step=int(data.get("current_step") or 1),
            total_steps=int(data.get("total_steps") or 1),
            completed_steps=int(data.get("completed_steps") or 0),
            commentaire=data.get("commentaire") or None,
            updated_by=data.get("updated_by"),
            created_at=func.now(),
            updated_at=func.now(),
        )
        stmt = stmt.on_duplicate_key_update(
            resultat=stmt.inserted.resultat,
            controle_visuel=stmt.inserted.controle_visuel,
            controle_fonctionnel=stmt.inserted.controle_fonctionnel,
            controle_etiquette=stmt.inserted.controle_etiquette,
            details_json=stmt.inserted.details_json,
            current_step=stmt.inserted.current_step,
            total_steps=stmt.inserted.total_steps,
            completed_steps=stmt.inserted.completed_steps,
            commentaire=stmt.inserted.commentaire,
            updated_by=stmt.inserted.updated_by,
            updated_at=func.now(),
        )
        self.db.execute(stmt)
        # A27 : trace l'enregistrement dans l'historique (append-only).
        self._record_history(
            serial=data["serial"],
            event="saved",
            resultat=data["resultat"],
            controle_visuel=data["controle_visuel"],
            controle_fonctionnel=data["controle_fonctionnel"],
            controle_etiquette=data["controle_etiquette"],
            details_json=details_json,
            current_step=int(data.get("current_step") or 1),
            total_steps=int(data.get("total_steps") or 1),
            completed_steps=int(data.get("completed_steps") or 0),
            commentaire=data.get("commentaire") or None,
            updated_by=data.get("updated_by"),
        )

    def _record_history(
        self,
        *,
        serial: str,
        event: str,
        resultat: str,
        controle_visuel: str,
        controle_fonctionnel: str,
        controle_etiquette: str,
        details_json: str | None,
        current_step: int,
        total_steps: int,
        completed_steps: int,
        commentaire: str | None,
        updated_by: str | None,
    ) -> None:
        """A27 : ajoute un instantané QC dans controles_qualite_historique.

        Append-only (INSERT simple) : conserve chaque contrôle successif que la
        table ``controles_qualite`` (1 ligne par serial) écraserait sinon.
        """
        self.db.add(
            QualityControlHistory(
                serial=serial,
                event=event,
                resultat=resultat,
                controle_visuel=controle_visuel,
                controle_fonctionnel=controle_fonctionnel,
                controle_etiquette=controle_etiquette,
                details_json=details_json,
                current_step=int(current_step or 1),
                total_steps=int(total_steps or 1),
                completed_steps=int(completed_steps or 0),
                commentaire=commentaire or None,
                updated_by=updated_by,
                recorded_at=utc_now(),
            )
        )

    def history_for_serial(self, serial: str, limit: int = 100) -> list[dict[str, Any]]:
        """Historique QC d'un numéro de série, du plus récent au plus ancien (A27)."""
        rows = self.db.scalars(
            select(QualityControlHistory)
            .where(QualityControlHistory.serial == serial)
            .order_by(
                QualityControlHistory.recorded_at.desc(),
                QualityControlHistory.id.desc(),
            )
            .limit(max(1, int(limit or 100)))
        ).all()
        return [quality_history_dict(row) for row in rows]

    def reset_for_serial(self, serial: str, user: User | None = None) -> None:
        # A27 : avant d'écraser, fige l'état courant (le contrôle qu'on réinitialise).
        existing = self.db.scalar(
            select(QualityControl).where(QualityControl.serial == serial).limit(1)
        )
        if existing is not None:
            self._record_history(
                serial=serial,
                event="reset",
                resultat=existing.resultat,
                controle_visuel=existing.controle_visuel,
                controle_fonctionnel=existing.controle_fonctionnel,
                controle_etiquette=existing.controle_etiquette,
                details_json=existing.details_json,
                current_step=existing.current_step,
                total_steps=existing.total_steps,
                completed_steps=existing.completed_steps,
                commentaire=existing.commentaire,
                updated_by=user.username if user else existing.updated_by,
            )
        self.db.execute(
            mysql_insert(QualityControl).values(
                serial=serial,
                resultat=QUALITY_PENDING,
                controle_visuel=QUALITY_PENDING,
                controle_fonctionnel=QUALITY_PENDING,
                controle_etiquette=QUALITY_PENDING,
                details_json=None,
                current_step=1,
                total_steps=1,
                completed_steps=0,
                updated_by=user.username if user else None,
                created_at=func.now(),
                updated_at=func.now(),
            ).on_duplicate_key_update(
                resultat=QUALITY_PENDING,
                controle_visuel=QUALITY_PENDING,
                controle_fonctionnel=QUALITY_PENDING,
                controle_etiquette=QUALITY_PENDING,
                details_json=None,
                current_step=1,
                total_steps=1,
                completed_steps=0,
                updated_by=user.username if user else None,
                updated_at=func.now(),
            )
        )

    def delete_history(self, serials: list[str]) -> int:
        clean_serials = sorted({str(serial or "").strip() for serial in serials if str(serial or "").strip()})
        if not clean_serials:
            return 0
        # A27 : le nettoyage "reset test" efface aussi l'historique de ces numéros.
        self.db.execute(
            delete(QualityControlHistory).where(QualityControlHistory.serial.in_(clean_serials))
        )
        result = self.db.execute(
            delete(QualityControl).where(QualityControl.serial.in_(clean_serials))
        )
        return int(result.rowcount or 0)

    def delete_all_history(self) -> int:
        self.db.execute(delete(QualityControlHistory))
        result = self.db.execute(delete(QualityControl))
        return int(result.rowcount or 0)
