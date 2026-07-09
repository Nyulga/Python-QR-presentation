"""Cas d'usage JOURNAUX d'erreurs (résolution / purge du journal de bugs).

Chaque cas d'usage porte sa transaction (SKILL §10/§15) ; la route ``logs.py``
ne fait que présentation. Vague 2 (hors campagne).
"""

from app.application.journaux.bugs import (
    DuplicateTargetError,
    generer_rapport_developpeur,
    ignorer_bug,
    marquer_doublon,
    marquer_en_cours,
    mettre_a_jour_liens,
    purger_bugs,
    purger_ignores,
    purger_occurrences,
    purger_resolus_anciens,
    resoudre_bug,
)
from app.application.journaux.security_events import (
    purger_evenements_securite,
    resoudre_evenement_securite,
)

__all__ = [
    "DuplicateTargetError",
    "generer_rapport_developpeur",
    "ignorer_bug",
    "marquer_doublon",
    "marquer_en_cours",
    "mettre_a_jour_liens",
    "purger_bugs",
    "purger_evenements_securite",
    "purger_ignores",
    "purger_occurrences",
    "purger_resolus_anciens",
    "resoudre_bug",
    "resoudre_evenement_securite",
]
