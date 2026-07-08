"""Résolution de portée des règles QC (mixin).

Couche : domaine (accès données). Module métier : contrôle qualité — règles.
Concentre la logique de « portée » d'une règle QC : construction des clés de
portée (produit complet / famille / sous-ensemble / référence), résolution d'un
libellé de portée en descripteur, et filtre SQL correspondant. Ce mixin est
composé par ``QualityControlRuleRepository`` (``quality_rules.py``) : par
héritage, ses classmethods restent accessibles à l'IDENTIQUE
(``QualityControlRuleRepository.subset_target_key(...)`` etc.), ce dont dépendent
plusieurs routes (settings, quality).

Extrait de l'ancien ``quality.py`` — déplacement pur, comportement inchangé.
Note : ``default_rules`` et ``_rule_dict``, jadis ``@staticmethod``, deviennent
``@classmethod`` pour référencer les clés de portée via ``cls`` (sémantique et
sites d'appel — ``self.default_rules`` / ``cls.default_rules`` — inchangés).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import and_, or_, select

from app.domain import quality_plan as _qp
from app.domain.models import (
    Category,
    ProductFamily,
    QualityControlRule,
    Reference,
)


class QualityRuleScopeMixin:
    """Portée des règles QC : clés, descripteurs et filtres SQL.

    Requiert un attribut ``self.db`` (Session), fourni par la classe hôte.
    """

    DEFAULT_STEP_NAME = _qp.DEFAULT_STEP_NAME
    DEFAULT_RULES = (
        "Controle visuel",
        "Controle fonctionnel",
        "Controle etiquette",
    )
    PRODUCT_SCOPE_PREFIX = "__product__:"
    FAMILY_SCOPE_PREFIX = "family:"
    SUBSET_SCOPE_PREFIX = "subset:"
    REFERENCE_SCOPE_PREFIX = "reference:"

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

    @classmethod
    def default_rules(cls, product_name: str = "", *, sous_ensemble_id: int | None = None, product_family_id: int | None = None) -> list[dict[str, Any]]:
        return [
            {
                "id": None,
                "product_name": product_name,
                "product_family_id": product_family_id,
                "sous_ensemble_id": sous_ensemble_id,
                "reference_id": None,
                "target_key": cls.subset_target_key(sous_ensemble_id)
                or cls.family_target_key(product_family_id)
                or product_name,
                "label": label,
                "step_order": 1,
                "step_name": cls.DEFAULT_STEP_NAME,
                "is_blocking": True,
                "sort_order": index,
                "is_default": True,
                "help_text": "",
                "has_procedure_pdf": False,
                "procedure_pdf_filename": "",
            }
            for index, label in enumerate(cls.DEFAULT_RULES, start=1)
        ]

    @classmethod
    def _rule_dict(cls, rule: QualityControlRule) -> dict[str, Any]:
        target_key = (
            cls.reference_target_key(rule.reference_id)
            or cls.subset_target_key(rule.sous_ensemble_id)
            or cls.family_target_key(rule.product_family_id)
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
