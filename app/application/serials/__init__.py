"""Cas d'usage NUMÉROS DE SÉRIE (génération, traçage des exports).

Chaque cas d'usage porte sa transaction (SKILL §10/§15) ; la route ``serial.py``
ne fait que présentation (parsing, construction des lignes affichées/exportées,
messages, rendu du fichier). Vague 2 (hors campagne).

Couche architecturale : application.
"""

from app.application.serials.exports import (
    tracer_export_etiquettes_serials,
    tracer_export_serials,
)
from app.application.serials.generation import generer_numeros_serie

__all__ = [
    "generer_numeros_serie",
    "tracer_export_etiquettes_serials",
    "tracer_export_serials",
]
