"""Generation de documents PDF : planches d'etiquettes Avery (QR) et fiche de
fin de fabrication.

Le contenu est decoupe par responsabilite :
- ``geometry``   : constantes et calculs de coordonnees (sans reportlab) ;
- ``qr``         : QR vectoriel + garde-fou de lisibilite ;
- ``fonts``      : enregistrement des polices (Liberation Sans / repli Helvetica) ;
- ``serials``    : preparation des donnees d'etiquette (affiche == encode) ;
- ``renderer``   : rendu de la planche serie L6008 ;
- ``documents``  : fiche de fin de fabrication + etiquettes J8165 (bundle
                   logistique, colis de retour SAV) ;
- ``validation`` : controles de non-regression (sans reportlab).

Les fonctions publiques historiques restent importables a l'identique
(``from app.domain.labels import serial_labels_pdf``). Elles sont chargees
paresseusement pour que ``geometry``/``validation`` restent importables meme
sans reportlab installe (tests de geometrie purs).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

__all__ = [
    "serial_labels_pdf",
    "manufacturing_finish_sheet_pdf",
    "delivery_note_pdf",
    "bundle_label_pdf",
    "rma_label_pdf",
]

if TYPE_CHECKING:  # pragma: no cover - aides au typage uniquement
    from app.domain.labels.documents import (
        bundle_label_pdf,
        delivery_note_pdf,
        manufacturing_finish_sheet_pdf,
        rma_label_pdf,
    )
    from app.domain.labels.renderer import serial_labels_pdf


def __getattr__(name: str) -> Any:
    """Import paresseux des fonctions de rendu (qui dependent de reportlab)."""
    if name == "serial_labels_pdf":
        from app.domain.labels.renderer import serial_labels_pdf

        return serial_labels_pdf
    if name in (
        "manufacturing_finish_sheet_pdf",
        "delivery_note_pdf",
        "bundle_label_pdf",
        "rma_label_pdf",
    ):
        from app.domain.labels import documents

        return getattr(documents, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
