"""Façade de compatibilité — repositories du contrôle qualité.

Fichier conservé pour la **rétrocompatibilité d'import** : le code vit désormais
dans des modules dédiés (SKILL §14, découpage god file) —
- ``quality_controls.py`` : ``QualityControlRepository`` + sérialisation ;
- ``quality_rules.py`` : ``QualityControlRuleRepository`` (règles) ;
- ``quality_rule_scopes.py`` : mixin de résolution de portée.

Les symboles ci-dessous restent importables à ce chemin (``app.domain.repositories.quality``)
exactement comme avant.
"""

from __future__ import annotations

from app.domain.repositories.quality_controls import (
    QualityControlRepository,
    quality_control_dict,
    quality_history_dict,
)
from app.domain.repositories.quality_rules import QualityControlRuleRepository

__all__ = [
    "QualityControlRepository",
    "QualityControlRuleRepository",
    "quality_control_dict",
    "quality_history_dict",
]
