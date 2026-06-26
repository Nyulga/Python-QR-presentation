"""Rendu PDF des planches d'etiquettes serie Avery L6008.

Ce module orchestre uniquement le DESSIN : il assemble la geometrie
(``geometry``), le QR vectoriel (``qr``) et les polices (``fonts``). Il ne
genere pas de serial, n'ouvre pas de base, ne construit pas d'URL (injectee).
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Callable

from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.domain.labels import geometry as g
from app.domain.labels.fonts import label_fonts
from app.domain.labels.qr import draw_qr
from app.domain.labels.serials import build_label_rows

_LABEL_ASSET_DIR = Path(__file__).resolve().parent.parent.parent / "static" / "labels"

# Repli si le numero de serie ne tient pas : on ne descend jamais sous cette
# taille de police, on tronque plutot que de chevaucher un autre element.
_PRODUCT_NAME_MIN_SIZE = 4.5
_REGISTERED_TRADEMARK = "®"  # (R)


def _load_label_asset(filename: str) -> ImageReader | None:
    path = _LABEL_ASSET_DIR / filename
    if not path.exists():
        return None
    return ImageReader(str(path))


def _with_trademark(name: str) -> str:
    """Ajoute le symbole (R), comme sur le gabarit, de facon idempotente."""
    base = str(name or "").strip()
    if not base or _REGISTERED_TRADEMARK in base:
        return base
    return f"{base}{_REGISTERED_TRADEMARK}"


def _fit_product_name(
    pdf: canvas.Canvas, text: str, font: str, max_width: float, start_size: float
) -> tuple[str, float]:
    """Ajuste le nom produit sur UNE ligne sans jamais mordre sur le QR.

    On reduit legerement la police (jusqu'a ``_PRODUCT_NAME_MIN_SIZE``) ; si le
    texte deborde toujours, on tronque avec une ellipse (contrainte dure : pas
    de chevauchement, pas de texte coupe par le QR).
    """
    if not text:
        return "", start_size
    size = start_size
    while size > _PRODUCT_NAME_MIN_SIZE and pdf.stringWidth(text, font, size) > max_width:
        size -= 0.1
    if pdf.stringWidth(text, font, size) <= max_width:
        return text, size
    ellipsis = "…"
    trimmed = text
    while trimmed and pdf.stringWidth(trimmed + ellipsis, font, size) > max_width:
        trimmed = trimmed[:-1]
    return (trimmed + ellipsis if trimmed else ""), size


def _draw_l6008_label(
    pdf: canvas.Canvas,
    cell_left: float,
    cell_bottom: float,
    serial: str,
    qr_url: str,
    product_text: str,
    brand_text: str,
    assets: dict[str, ImageReader | None],
    fonts: tuple[str, str],
) -> None:
    """Dessine une etiquette L6008 fidele au gabarit inalterable."""

    regular, bold = fonts
    layout = g.LABEL_LAYOUT
    # Recentrage horizontal global du contenu dans l'etiquette (cf. geometry).
    cell_left = cell_left + g.L6008_CONTENT_X_SHIFT_PT

    # Pictogrammes fixes (logo innled, CE, DEEE) : boites mesurees sur le gabarit,
    # en points depuis le coin bas-gauche de la cellule, remplies a l'identique.
    for filename, x_pt, y_pt, width_pt, height_pt in g.L6008_FIXED_ART:
        art = assets.get(filename)
        if art is None:
            continue
        pdf.drawImage(
            art,
            cell_left + x_pt,
            cell_bottom + y_pt,
            width=width_pt,
            height=height_pt,
            mask="auto",
            preserveAspectRatio=False,
        )

    # "innled.fr" vertical sur le bord gauche (rotation 90 deg).
    if brand_text:
        vert = layout["vertical_url"]
        pdf.saveState()
        pdf.setFillGray(0)
        pdf.setFont(regular, vert["size"])
        pdf.translate(cell_left + vert["x"], cell_bottom + vert["y"])
        pdf.rotate(90)
        pdf.drawString(vert["td_x"], vert["td_y"], brand_text)
        pdf.restoreState()

    # Fond blanc explicite derriere le QR (cadre du gabarit, transparent a
    # l'impression la ou il deborde) puis QR vectoriel agrandi.
    box = layout["qr_outer_box"]
    qr_x = cell_left + box["x"]
    qr_y = cell_bottom + box["y"]
    pdf.saveState()
    pdf.setFillGray(1)
    pdf.rect(qr_x, qr_y, box["size"], box["size"], stroke=0, fill=1)
    pdf.restoreState()
    draw_qr(pdf, qr_url, qr_x, qr_y, box["size"])

    # Nom produit (variable) : ajuste sur une ligne.
    pdf.setFillGray(0)
    if product_text:
        name_cfg = layout["product_name"]
        fitted, fitted_size = _fit_product_name(
            pdf, product_text, regular, g.PRODUCT_NAME_MAX_WIDTH_PT, name_cfg["size"]
        )
        if fitted:
            pdf.setFont(regular, fitted_size)
            pdf.drawString(cell_left + name_cfg["x"], cell_bottom + name_cfg["baseline_y"], fitted)

    # Numero de serie (variable, gras).
    serial_cfg = layout["serial"]
    pdf.setFont(bold, serial_cfg["size"])
    pdf.drawString(cell_left + serial_cfg["x"], cell_bottom + serial_cfg["baseline_y"], serial)


def serial_labels_pdf(
    serials: list[str],
    product_name: str,
    url_for_serial: Callable[[str], str],
    brand_text: str = "innled.fr",
) -> bytes:
    """Planche Avery L6008 fidele au gabarit inalterable.

    Elements fixes reproduits a l'identique : marquage CE, logo innled, symbole
    DEEE et "innled.fr" vertical. Seuls le QR vectoriel, le numero de serie et le
    nom produit (champ ``product_name``) varient. Le QR encode l'URL renvoyee par
    ``url_for_serial`` ; le serial affiche provient de la meme source.
    """

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(g.PAGE_WIDTH_PT, g.PAGE_HEIGHT_PT))
    fonts = label_fonts()
    assets = {filename: _load_label_asset(filename) for filename, *_ in g.L6008_FIXED_ART}
    product_text = _with_trademark(product_name)
    rows = build_label_rows(serials, url_for_serial)

    for index, row in enumerate(rows):
        if index and g.slot_for_index(index) == 0:
            pdf.showPage()
        col, grid_row = g.col_row_for_slot(g.slot_for_index(index))
        cell_left, cell_bottom = g.cell_origin_pt(col, grid_row, g.PAGE_HEIGHT_PT)
        # Correction de calage imprimante : remonter toute l'etiquette de 1,6 mm
        # vers le haut et vers la gauche (cf. geometry.L6008_PRINT_OFFSET_*).
        cell_left -= g.L6008_PRINT_OFFSET_X_PT
        cell_bottom += g.L6008_PRINT_OFFSET_Y_PT
        _draw_l6008_label(
            pdf,
            cell_left,
            cell_bottom,
            row.serial,
            row.qr_url,
            product_text,
            brand_text,
            assets,
            fonts,
        )

    if not rows:
        pdf.setFont(fonts[0], 10)
        pdf.drawString(20 * g.MM, g.PAGE_HEIGHT_PT - 20 * g.MM, "Aucun numero de serie.")
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
