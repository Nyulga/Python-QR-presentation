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

    ``code`` = code de verification public imprime sous la serie (lot R2). Il est
    fourni en DONNEE par l'appelant (qui seul detient le ``pepper``) ; vide =
    fonctionnalite non configuree => ligne de code absente de l'etiquette.
    """

    serial: str
    qr_url: str
    code: str = ""


def build_label_rows(
    serials: list[str],
    url_for_serial: Callable[[str], str],
    code_for_serial: Callable[[str], str] | None = None,
) -> list[LabelRow]:
    """Construit les lignes d'etiquettes (texte == source de l'URL encodee)."""
    rows: list[LabelRow] = []
    for serial in serials:
        clean = str(serial or "")
        code = str(code_for_serial(clean) or "") if code_for_serial else ""
        rows.append(LabelRow(serial=clean, qr_url=url_for_serial(clean), code=code))
    return rows
