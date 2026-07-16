"""Primitives d'export XLS (table HTML lisible par Excel), en flux.

Couche : présentation. Regroupe le rendu générique d'un document XLS — échappement
de cellule, enveloppe HTML, génération **en flux** ligne par ligne — pour être
partagé sans duplication entre l'export des numéros de série (``serial.py``) et
l'export filtré de la page Produits (``product.py``, Lot 3).

Le format « table HTML » est celui déjà utilisé par l'app : un ``.xls`` qu'Excel /
LibreOffice ouvrent directement, sans dépendance binaire. La génération en flux
(couplée à un itérateur de lignes paresseux) évite de matérialiser tout le
document en mémoire (audit A02).
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from html import escape

from starlette.responses import StreamingResponse

from app.core.security import safe_csv_cell

_XLS_OPEN = (
    "﻿"
    '<html><head><meta charset="utf-8">'
    "<style>table{border-collapse:collapse}td,th{border:1px solid #999;padding:4px}</style>"
    "</head><body><table>"
)
_XLS_CLOSE = "</tbody></table></body></html>"


def xls_cell(value: object) -> str:
    """Échappe une valeur de cellule (neutralise les formules CSV puis HTML)."""
    return escape(safe_csv_cell(value), quote=True)


def iter_xls_document(
    headers: list[str],
    rows_cells: Iterable[Iterable[object]],
) -> Iterator[str]:
    """Génère le document XLS **en flux** : enveloppe, entêtes puis lignes.

    ``rows_cells`` est un itérable de lignes, chaque ligne étant un itérable de
    valeurs de cellule déjà mises en forme (texte). Peut être un itérateur
    paresseux : chaque ligne est rendue puis cédée immédiatement au client.
    """
    yield (
        _XLS_OPEN
        + "<thead><tr>"
        + "".join(f"<th>{xls_cell(header)}</th>" for header in headers)
        + "</tr></thead><tbody>"
    )
    for cells in rows_cells:
        yield "<tr>" + "".join(f"<td>{xls_cell(value)}</td>" for value in cells) + "</tr>"
    yield _XLS_CLOSE


def xls_streaming_response(
    filename: str,
    headers: list[str],
    rows_cells: Iterable[Iterable[object]],
) -> StreamingResponse:
    """Réponse d'export XLS en **streaming** (cf. ``iter_xls_document``)."""
    return StreamingResponse(
        iter_xls_document(headers, rows_cells),
        media_type="application/vnd.ms-excel; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
