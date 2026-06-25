"""Generation du QR code vectoriel dans une boite fixe.

Responsabilites (et rien d'autre) :
- construire un QR **vectoriel** (jamais bitmap, jamais redimensionne apres coup) ;
- niveau de correction M, zone de silence >= 4 modules ;
- l'ajuster dans une boite de taille fixe (cote du gabarit) ;
- valider que la taille d'un module reste lisible a l'impression, sinon lever
  une erreur de developpement explicite (URL trop longue pour ce gabarit).
"""

from __future__ import annotations

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.pdfgen import canvas

from app.domain.labels.geometry import QR_MIN_MODULE_PT, QR_QUIET_MODULES


class LabelDataError(ValueError):
    """Donnee d'etiquette incompatible avec le gabarit (ex. URL trop longue)."""


def _module_count(data: str, border: int) -> int:
    """Nombre total de modules (donnees + zone de silence) du QR pour ``data``.

    Utilise la librairie ``qrcode`` (deja dependance du projet) pour determiner
    la version retenue au niveau M, coherente avec le rendu reportlab (meme
    niveau, meme bordure).
    """
    import qrcode

    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=border)
    qr.add_data(data or "")
    qr.make(fit=True)
    return qr.modules_count + 2 * qr.border


def module_size_pt(data: str, box_size_pt: float, border: int = QR_QUIET_MODULES) -> float:
    """Taille (en points) d'un module une fois le QR ajuste dans ``box_size_pt``."""
    total = _module_count(data, border) or 1
    return box_size_pt / total


def validate_module_size(
    data: str, box_size_pt: float, border: int = QR_QUIET_MODULES
) -> float:
    """Verifie la lisibilite et renvoie la taille de module. Leve sinon.

    Plutot que generer silencieusement une etiquette peu fiable, on signale que
    l'URL est trop longue pour ce gabarit : la bonne reponse est une route
    publique plus courte (pas de raccourcisseur externe).
    """
    size = module_size_pt(data, box_size_pt, border)
    if size < QR_MIN_MODULE_PT:
        raise LabelDataError(
            "QR trop dense pour ce gabarit : module "
            f"{size / (72.0 / 25.4):.3f} mm < minimum {QR_MIN_MODULE_PT / (72.0 / 25.4):.3f} mm. "
            "L'URL encodee est trop longue ; utiliser une route publique plus courte."
        )
    return size


def draw_qr(
    pdf: canvas.Canvas,
    data: str,
    x: float,
    y: float,
    size: float,
    *,
    border: int = QR_QUIET_MODULES,
    validate: bool = True,
) -> None:
    """Dessine un QR vectoriel de cote ``size`` au coin bas-gauche (``x``, ``y``).

    ``border`` est la zone de silence en modules (>= 4 par defaut). Quand
    ``validate`` est vrai, la taille de module est verifiee (cf.
    :func:`validate_module_size`).
    """
    if validate:
        validate_module_size(data, size, border)

    widget = QrCodeWidget(data or "", barLevel="M", barBorder=border)
    bounds = widget.getBounds()
    width = (bounds[2] - bounds[0]) or 1
    height = (bounds[3] - bounds[1]) or 1
    # Mise a l'echelle proportionnelle, modules carres, aucun etirement.
    drawing = Drawing(size, size, transform=[size / width, 0, 0, size / height, 0, 0])
    drawing.add(widget)
    renderPDF.draw(drawing, pdf, x, y)
