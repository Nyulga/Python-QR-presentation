"""Repositories du controle qualite."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import and_, case, delete, func, or_, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.orm import Session

from app.domain.repositories.category import CategoryRepository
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

    DEFAULT_STEP_NAME = "Etape 1"
    DEFAULT_RULES = (
        "Controle visuel",
        "Controle fonctionnel",
        "Controle etiquette",
    )
    MAX_LABEL_LENGTH = 120
    MAX_STEP_NAME_LENGTH = 120
    PRODUCT_SCOPE_PREFIX = "__product__:"
    FAMILY_SCOPE_PREFIX = "family:"
    SUBSET_SCOPE_PREFIX = "subset:"

    def __init__(self, db: Session) -> None:
        self.db = db

    @staticmethod
    def _step_order(value: object) -> int:
        try:
            return max(1, min(int(str(value or "1").strip()), 20))
        except ValueError:
            return 1

    @classmethod
    def _step_name(cls, value: object, step_order: int = 1) -> str:
        clean = str(value or "").strip()[: cls.MAX_STEP_NAME_LENGTH]
        return clean or f"Etape {step_order}"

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

    @staticmethod
    def default_rules(product_name: str = "", *, sous_ensemble_id: int | None = None, product_family_id: int | None = None) -> list[dict[str, Any]]:
        return [
            {
                "id": None,
                "product_name": product_name,
                "product_family_id": product_family_id,
                "sous_ensemble_id": sous_ensemble_id,
                "target_key": QualityControlRuleRepository.subset_target_key(sous_ensemble_id)
                or QualityControlRuleRepository.family_target_key(product_family_id)
                or product_name,
                "label": label,
                "step_order": 1,
                "step_name": QualityControlRuleRepository.DEFAULT_STEP_NAME,
                "is_blocking": True,
                "sort_order": index,
                "is_default": True,
            }
            for index, label in enumerate(QualityControlRuleRepository.DEFAULT_RULES, start=1)
        ]

    @staticmethod
    def _rule_dict(rule: QualityControlRule) -> dict[str, Any]:
        target_key = (
            QualityControlRuleRepository.subset_target_key(rule.sous_ensemble_id)
            or QualityControlRuleRepository.family_target_key(rule.product_family_id)
            or rule.product_name
        )
        return {
            "id": rule.id,
            "product_name": rule.product_name,
            "product_family_id": rule.product_family_id,
            "sous_ensemble_id": rule.sous_ensemble_id,
            "target_key": target_key,
            "label": rule.label,
            "step_order": rule.step_order,
            "step_name": rule.step_name,
            "is_blocking": bool(rule.is_blocking),
            "sort_order": rule.sort_order,
            "is_default": False,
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
        legacy_name = str(descriptor.get("product_name") or "")
        if sous_ensemble_id:
            return or_(
                QualityControlRule.sous_ensemble_id == int(sous_ensemble_id),
                QualityControlRule.product_name == legacy_name,
            )
        if product_family_id:
            return or_(
                and_(
                    QualityControlRule.product_family_id == int(product_family_id),
                    QualityControlRule.sous_ensemble_id.is_(None),
                ),
                QualityControlRule.product_name == legacy_name,
            )
        return QualityControlRule.product_name == legacy_name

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
    ) -> list[dict[str, Any]]:
        family_rules: list[dict[str, Any]] = []
        if product_family_id:
            family_rules = self.active_for_target(
                self.family_target_key(product_family_id),
                default_if_missing=False,
            )
        subset_rules = self.active_for_target(
            self.subset_target_key(sous_ensemble_id) or product_name,
            default_if_missing=True,
        )
        return family_rules + subset_rules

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
        subset_rules = self.active_for_target(clean_product, default_if_missing=True)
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
    ) -> bool:
        rule = self.db.get(QualityControlRule, int(rule_id))
        clean_label = str(label or "").strip()[: self.MAX_LABEL_LENGTH]
        if rule is None or not clean_label:
            return False
        clean_step_order = self._step_order(step_order)
        clean_step_name = self._step_name(step_name, clean_step_order)
        if rule.sous_ensemble_id:
            target_filter = QualityControlRule.sous_ensemble_id == rule.sous_ensemble_id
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
        rule.updated_at = utc_now()
        return True

    @classmethod
    def step_groups(cls, rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
        grouped: dict[int, dict[str, Any]] = {}
        for rule in rules:
            step_order = cls._step_order(rule.get("step_order"))
            step_name = cls._step_name(rule.get("step_name"), step_order)
            grouped.setdefault(
                step_order,
                {"step_order": step_order, "step_name": step_name, "rules": []},
            )
            grouped[step_order]["step_name"] = step_name
            grouped[step_order]["rules"].append(rule)
        return [
            grouped[key]
            for key in sorted(grouped)
            if grouped[key]["rules"]
        ]

    @classmethod
    def quality_plan(
        cls,
        rules: list[dict[str, Any]],
        quality: dict[str, Any] | None,
    ) -> dict[str, Any]:
        groups = cls.step_groups(rules)
        if not groups:
            return {
                "steps": [],
                "total_steps": 0,
                "completed_steps": 0,
                "current_step": 0,
                "current_step_name": "",
                "current_rules": [],
                "all_ok": False,
                "has_failed": False,
            }
        checks = quality.get("checks", []) if quality else []
        if not isinstance(checks, list):
            checks = []
        result_by_step: dict[int, list[dict[str, Any]]] = {}
        for group in groups:
            step_order = int(group["step_order"])
            result_by_step[step_order] = []
            for rule in group["rules"]:
                rule_id = str(rule.get("id") or "")
                label = str(rule.get("label") or "")
                value = QUALITY_PENDING
                for detail in checks:
                    if not isinstance(detail, dict):
                        continue
                    detail_step = cls._step_order(detail.get("step_order") or step_order)
                    if detail_step != step_order:
                        continue
                    if (
                        (rule_id and str(detail.get("rule_id") or "") == rule_id)
                        or str(detail.get("label") or "") == label
                    ):
                        value = str(detail.get("value") or QUALITY_PENDING)
                        break
                result_by_step[step_order].append(
                    {
                        "value": value,
                        "is_blocking": bool(rule.get("is_blocking", True)),
                    }
                )

        completed = 0
        has_failed = False
        current_group = groups[0] if groups else {"step_order": 1, "step_name": cls.DEFAULT_STEP_NAME, "rules": []}
        for group in groups:
            results = result_by_step.get(int(group["step_order"]), [])
            values = [str(result.get("value") or QUALITY_PENDING) for result in results]
            blocking_values = [
                str(result.get("value") or QUALITY_PENDING)
                for result in results
                if result.get("is_blocking", True)
            ]
            if blocking_values and QUALITY_KO in blocking_values:
                has_failed = True
                current_group = group
                break
            if values and QUALITY_PENDING not in values and QUALITY_KO not in blocking_values:
                completed += 1
                continue
            current_group = group
            break
        else:
            if groups:
                current_group = groups[-1]

        all_ok = bool(groups) and completed == len(groups) and not has_failed
        return {
            "steps": groups,
            "total_steps": len(groups) or 1,
            "completed_steps": completed,
            "current_step": int(current_group.get("step_order") or 1),
            "current_step_name": str(current_group.get("step_name") or cls.DEFAULT_STEP_NAME),
            "current_rules": list(current_group.get("rules") or []),
            "all_ok": all_ok,
            "has_failed": has_failed,
        }

    @classmethod
    def merge_step_details(
        cls,
        existing_checks: list[dict[str, Any]] | None,
        submitted_checks: list[dict[str, Any]],
        step_order: int,
    ) -> list[dict[str, Any]]:
        clean_step_order = cls._step_order(step_order)
        merged = [
            detail
            for detail in (existing_checks or [])
            if isinstance(detail, dict)
            and cls._step_order(detail.get("step_order")) != clean_step_order
        ]
        merged.extend(submitted_checks)
        return merged

    @classmethod
    def result_from_plan(cls, plan: dict[str, Any]) -> str:
        if plan.get("has_failed"):
            return QUALITY_KO
        if plan.get("all_ok"):
            return QUALITY_OK
        return QUALITY_PENDING

    def product_ready_for_stock(
        self,
        product_name: str,
        quality: dict[str, Any] | None,
        product_family: str = "",
    ) -> bool:
        """Retourne True uniquement quand toutes les etapes QC du produit sont terminees et OK."""

        clean_product = str(product_name or "").strip()
        if (
            not clean_product
            or clean_product == UNASSIGNED_PRODUCT
            or is_missing_article_choice(clean_product)
        ):
            return False
        rules = self.active_for_product(clean_product, product_family)
        if not rules:
            return False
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
            return False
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
