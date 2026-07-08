"""Cas d'usage des RÉGLAGES (interface, fiche publique/miroir, règles QC, distributeurs).

Chaque cas d'usage porte sa transaction (SKILL §10/§15) ; les routes
``app/web/routes/settings.py`` ne font que présentation (parsing, lecture des
fichiers uploadés, validation → redirect, message). Vague 2 (hors campagne) :
réutilise le pattern ``app/application/`` posé par la mission M2.

Couche architecturale : application.
"""

from app.application.settings.distributeurs import (
    definir_correspondance_distributeur,
    enregistrer_distributeur,
)
from app.application.settings.fiche_publique import (
    enregistrer_assets_fiche_publique,
    enregistrer_sync_miroir,
    enregistrer_url_publique,
)
from app.application.settings.interface import (
    enregistrer_message_accueil,
    enregistrer_textes_interface,
)
from app.application.settings.regles_qc import (
    definir_procedure_pdf,
    enregistrer_regles_qc,
    garantir_regles_qc_par_defaut,
    supprimer_procedure_pdf,
    supprimer_regle_qc,
)

__all__ = [
    "definir_correspondance_distributeur",
    "definir_procedure_pdf",
    "enregistrer_assets_fiche_publique",
    "enregistrer_distributeur",
    "enregistrer_message_accueil",
    "enregistrer_regles_qc",
    "enregistrer_sync_miroir",
    "enregistrer_textes_interface",
    "enregistrer_url_publique",
    "garantir_regles_qc_par_defaut",
    "supprimer_procedure_pdf",
    "supprimer_regle_qc",
]
