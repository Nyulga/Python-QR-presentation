"""Cas d'usage JOURNAUX d'erreurs (résolution / purge du journal de bugs).

Chaque cas d'usage porte sa transaction (SKILL §10/§15) ; la route ``logs.py``
ne fait que présentation. Vague 2 (hors campagne).
"""

from app.application.journaux.bugs import purger_bugs, resoudre_bug

__all__ = ["purger_bugs", "resoudre_bug"]
