"""Cas d'usage RACCOURCIS utilisateur (enregistrement / réinitialisation).

Chaque cas d'usage porte sa transaction (SKILL §10/§15) ; la route ``shortcuts.py``
ne fait que présentation. Vague 2 (hors campagne).
"""

from app.application.raccourcis.preferences import (
    enregistrer_raccourcis,
    reinitialiser_raccourcis,
)

__all__ = ["enregistrer_raccourcis", "reinitialiser_raccourcis"]
