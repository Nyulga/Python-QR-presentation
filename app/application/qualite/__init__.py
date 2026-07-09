"""Cas d'usage du CONTRÔLE QUALITÉ (enregistrement des contrôles, historique).

Chaque cas d'usage porte sa transaction (SKILL §10/§15) ; la route
``app/web/routes/quality.py`` ne fait que présentation (parsing du formulaire,
messages de session, redirection).

Couche architecturale : application.
"""

from app.application.qualite.enregistrer_controles import (
    ResultatControlesQualite,
    enregistrer_controles_qualite,
)
from app.application.qualite.enregistrer_controles_mobile import (
    ResultatControlesQualiteMobile,
    enregistrer_controles_qualite_mobile,
)
from app.application.qualite.historique import (
    supprimer_historique_qualite_serials,
    supprimer_tout_historique_qualite,
)

__all__ = [
    "ResultatControlesQualite",
    "ResultatControlesQualiteMobile",
    "enregistrer_controles_qualite",
    "enregistrer_controles_qualite_mobile",
    "supprimer_historique_qualite_serials",
    "supprimer_tout_historique_qualite",
]
