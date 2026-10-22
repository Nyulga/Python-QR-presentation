"""Cas d'usage des RÉGLAGES (interface, fiche publique/miroir, règles QC, distributeurs).

Chaque cas d'usage porte sa transaction (SKILL §10/§15) ; les routes
``app/web/routes/settings.py`` ne font que présentation (parsing, lecture des
fichiers uploadés, validation → redirect, message). Vague 2 (hors campagne) :
réutilise le pattern ``app/application/`` posé par la mission M2.

Couche architecturale : application.
"""

from app.application.settings.clients import enregistrer_client
from app.application.settings.fiche_publique import (
    enregistrer_assets_fiche_publique,
    enregistrer_identite_plaque,
    enregistrer_specs_plaque_commerciale,
    enregistrer_url_publique,
)
from app.application.settings.reglages_logistique import enregistrer_reglages_logistique
from app.application.settings.reglages_sav import enregistrer_reglages_sav
from app.application.settings.sync_miroir import enregistrer_sync_miroir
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
    "definir_procedure_pdf",
    "enregistrer_assets_fiche_publique",
    "enregistrer_client",
    "enregistrer_identite_plaque",
    "enregistrer_message_accueil",
    "enregistrer_regles_qc",
    "enregistrer_reglages_logistique",
    "enregistrer_reglages_sav",
    "enregistrer_specs_plaque_commerciale",
    "enregistrer_sync_miroir",
    "enregistrer_textes_interface",
    "enregistrer_url_publique",
    "garantir_regles_qc_par_defaut",
    "supprimer_procedure_pdf",
    "supprimer_regle_qc",
]
