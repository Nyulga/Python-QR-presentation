"""Cas d'usage NUMÉROS DE SÉRIE (génération, administration, traçage des exports).

Chaque cas d'usage porte sa transaction (SKILL §10/§15) ; les routes web
(``app/web/routes/serial.py``) et mobile (``app/api/routes/serial.py``) ne font
que présentation (parsing, construction des lignes affichées/exportées, messages,
rendu du fichier).

Couche architecturale : application.
"""

from app.application.serials.administration import executer_action_serials_mobile
from app.application.serials.exports import (
    tracer_export_etiquettes_serials,
    tracer_export_serials,
)
from app.application.serials.generation import (
    generer_numeros_serie,
    generer_numeros_serie_mobile,
)

__all__ = [
    "executer_action_serials_mobile",
    "generer_numeros_serie",
    "generer_numeros_serie_mobile",
    "tracer_export_etiquettes_serials",
    "tracer_export_serials",
]
