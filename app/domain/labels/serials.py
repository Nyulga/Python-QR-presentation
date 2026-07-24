"""Preparation des donnees d'etiquette a partir des numeros de serie.

Ce module n'invente PAS de numero : la generation des serials reste dans
``app.domain.services.SerialService`` / les repositories. Il se contente de
construire, a partir d'une liste de serials deja valides et d'une fonction de
construction d'URL injectee, les lignes pretes a imprimer.

Garantie centrale : le numero **affiche** et le numero **encode** dans le QR
proviennent du meme serial (une seule source), ils sont donc toujours
strictement identiques.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class LabelRow:
    """Une etiquette : meme serial pour le texte affiche et l'URL encodee.

    Le code de verification (ancien lot R2) a ete SUPPRIME (refonte v1.31.0) :
    l'etiquette ne porte plus que le numero de serie (ligne haute, gras) et le QR.
    """

    serial: str
    qr_url: str


def build_label_rows(
    serials: list[str],
    url_for_serial: Callable[[str], str],
) -> list[LabelRow]:
    """Construit les lignes d'etiquettes (texte == source de l'URL encodee)."""
    return [LabelRow(serial=str(serial or ""), qr_url=url_for_serial(str(serial or ""))) for serial in serials]
