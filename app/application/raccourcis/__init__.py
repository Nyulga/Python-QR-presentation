"""Cas d'usage de PERSONNALISATION utilisateur (raccourcis + vue rapide).

Chaque cas d'usage porte sa transaction (SKILL §10/§15) ; les routes
``shortcuts.py`` et ``admin.py`` ne font que présentation.
"""

from app.application.raccourcis.preferences import (
    enregistrer_raccourcis,
    enregistrer_vue_rapide,
    reinitialiser_raccourcis,
)

__all__ = [
    "enregistrer_raccourcis",
    "enregistrer_vue_rapide",
    "reinitialiser_raccourcis",
]
