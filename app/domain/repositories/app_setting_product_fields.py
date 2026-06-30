"""Configuration des champs produit : libelles, options et etapes des attributs systeme."""

from __future__ import annotations

import json
import re
from typing import Any


from app.domain.models import (
    User,
)


class ProductFieldConfigMixin:
    """Configuration des champs produit : libelles, options et etapes des attributs systeme."""

    PRODUCT_FIELD_LABELS = "product_field_labels"

    PRODUCT_SYSTEM_FIELD_OPTIONS = "product_system_field_options"

    PRODUCT_SYSTEM_FIELD_STAGES = "product_system_field_stages"

    SYSTEM_ATTRIBUTE_KEYS = ("emplacement", "client", "date_fab", "ordre_fabrication")

    DEFAULT_SYSTEM_FIELD_OPTIONS = {"emplacement": ["Stock", "Client"]}

    # Etape de saisie d'un champ fixe (ou il se remplit). "logistique" l'affiche
    # en menu deroulant + saisie libre sur la page Logistique.
    SYSTEM_FIELD_STAGES = ("general", "production", "logistique")

    DEFAULT_SYSTEM_FIELD_STAGES = {"client": "logistique"}

    DEFAULT_PRODUCT_FIELD_LABELS = {
        "serial": "Serial",
        "product_family": "Produit",
        "produit": "Sous-ensemble",
        "statut": "Statut",
        "emplacement": "Emplacement",
        "client": "Client",
        "date_fab": "Date de fabrication",
        "ordre_fabrication": "Ordre de fabrication",
        "updated_by": "Derniere modif par",
        "updated_at": "Derniere modif le",
        "action": "Action",
    }

    MAX_LABEL_LENGTH = 60

    MAX_SYSTEM_OPTIONS = 80

    MAX_SYSTEM_OPTION_LENGTH = 80

    def product_field_labels(self) -> dict[str, str]:
        raw = self.get(self.PRODUCT_FIELD_LABELS, "")
        labels = dict(self.DEFAULT_PRODUCT_FIELD_LABELS)
        if raw:
            try:
                stored = json.loads(raw)
            except json.JSONDecodeError:
                stored = {}
            if isinstance(stored, dict):
                for key in labels:
                    value = str(stored.get(key, "")).strip()
                    if value:
                        labels[key] = value[: self.MAX_LABEL_LENGTH]
        return labels

    def product_system_field_options(self) -> dict[str, list[str]]:
        raw = self.get(self.PRODUCT_SYSTEM_FIELD_OPTIONS, "")
        parsed: Any = {}
        if raw:
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = {}
        options: dict[str, list[str]] = {}
        for key in self.SYSTEM_ATTRIBUTE_KEYS:
            default = self.DEFAULT_SYSTEM_FIELD_OPTIONS.get(key, [])
            raw_values = parsed.get(key, default) if isinstance(parsed, dict) else default
            options[key] = self._clean_option_values(raw_values)
        return options

    def set_product_system_field_options(self, options: dict[str, Any], user: User) -> None:
        clean = {
            key: self._clean_option_values(options.get(key, []))
            for key in self.SYSTEM_ATTRIBUTE_KEYS
        }
        self.set(self.PRODUCT_SYSTEM_FIELD_OPTIONS, json.dumps(clean, ensure_ascii=False), user)

    def product_system_field_stages(self) -> dict[str, str]:
        """Etape de saisie ("general"/"production"/"logistique") de chaque champ fixe."""
        raw = self.get(self.PRODUCT_SYSTEM_FIELD_STAGES, "")
        parsed: Any = {}
        if raw:
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = {}
        stages: dict[str, str] = {}
        for key in self.SYSTEM_ATTRIBUTE_KEYS:
            default = self.DEFAULT_SYSTEM_FIELD_STAGES.get(key, "general")
            value = parsed.get(key, default) if isinstance(parsed, dict) else default
            stages[key] = value if value in self.SYSTEM_FIELD_STAGES else default
        return stages

    def set_product_system_field_stages(self, stages: dict[str, Any], user: User) -> None:
        clean: dict[str, str] = {}
        for key in self.SYSTEM_ATTRIBUTE_KEYS:
            default = self.DEFAULT_SYSTEM_FIELD_STAGES.get(key, "general")
            value = str(stages.get(key, default)).strip()
            clean[key] = value if value in self.SYSTEM_FIELD_STAGES else default
        self.set(self.PRODUCT_SYSTEM_FIELD_STAGES, json.dumps(clean, ensure_ascii=False), user)

    def set_product_field_labels(self, labels: dict[str, str], user: User) -> None:
        clean: dict[str, str] = {}
        for key, default in self.DEFAULT_PRODUCT_FIELD_LABELS.items():
            value = str(labels.get(key, "")).strip()
            clean[key] = (value or default)[: self.MAX_LABEL_LENGTH]
        self.set(self.PRODUCT_FIELD_LABELS, json.dumps(clean, ensure_ascii=False), user)

    def _clean_option_values(self, raw_values: Any) -> list[str]:
        if isinstance(raw_values, str):
            chunks = re.split(r"[\n,;]+", raw_values)
        elif isinstance(raw_values, list):
            chunks = raw_values
        else:
            chunks = []
        values: list[str] = []
        seen: set[str] = set()
        for raw_value in chunks:
            value = str(raw_value or "").strip()[: self.MAX_SYSTEM_OPTION_LENGTH]
            key = value.casefold()
            if value and key not in seen:
                values.append(value)
                seen.add(key)
            if len(values) >= self.MAX_SYSTEM_OPTIONS:
                break
        return values
