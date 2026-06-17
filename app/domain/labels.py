"""Generation de documents PDF : planches d'etiquettes Avery (QR) et fiche de
fin de fabrication recapitulative.

Grilles mesurees sur les gabarits Avery fournis :
- L6008 (etiquettes serie) : 7 colonnes x 27 lignes, pas 28 x 10 mm.
- J8165 (etiquettes bundle/colis) : 2 colonnes x 4 lignes, 99,1 x 67,7 mm.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any, Callable

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

# --- Grille Avery L6008 (etiquettes serie) ---
L6008_COLS = 7
L6008_ROWS = 27
L6008_COL0 = 11.5 * mm
L6008_ROW0_TOP = 12.0 * mm
L6008_COL_PITCH = 28.0 * mm
L6008_ROW_PITCH = 10.0 * mm
L6008_CELL_W = 25.4 * mm
L6008_CELL_H = 10.0 * mm

# --- Mise en page d'une etiquette L6008 (gabarit "inaltérable" Avery) ---
# Toutes les positions sont mesurees sur le gabarit fourni. ``top`` = distance
# en mm depuis le bord HAUT de la cellule ; ``x`` = decalage depuis le bord
# GAUCHE de la cellule. Seuls le QR, le numero de serie et le champ texte libre
# varient ; le reste (CE, logo innled, symbole DEEE, "innled.fr" vertical) est
# fixe et reproduit a l'identique.
_LABEL_ASSET_DIR = Path(__file__).resolve().parent.parent / "static" / "labels"

# Pictogrammes fixes : (fichier, x_off mm, top mm, largeur mm, hauteur mm)
_L6008_FIXED_ART: tuple[tuple[str, float, float, float, float], ...] = (
    ("innled-logo.png", 5.13, 2.28, 7.88, 2.23),
    ("ce.png", 0.2, 2.7, 3.8, 2.7),
    ("weee.png", 0.7, 6.8, 3.4, 3.6),
)

# Champ texte libre (emplacement du "MUZA®" sur le gabarit)
_L6008_TEXT_X = 5.45
_L6008_TEXT_BASELINE_TOP = 7.55
_L6008_TEXT_SIZE = 6.0

# Numero de serie (variable)
_L6008_SERIAL_X = 4.83
_L6008_SERIAL_BASELINE_TOP = 9.95
_L6008_SERIAL_SIZE = 6.0

# QR code (variable)
_L6008_QR_X = 14.35
_L6008_QR_TOP = 3.02
_L6008_QR_SIZE = 6.77

# "innled.fr" vertical sur le bord gauche de chaque etiquette
_L6008_VERT_X = -1.4
_L6008_VERT_BOTTOM = 0.45
_L6008_VERT_SIZE = 6.0

# --- Grille Avery J8165 (etiquettes bundle) ---
J8165_COLS = 2
J8165_ROWS = 4
J8165_COL0 = 4.65 * mm
J8165_ROW0_TOP = 13.0 * mm
J8165_COL_PITCH = 101.6 * mm
J8165_ROW_PITCH = 67.7 * mm
J8165_CELL_W = 99.1 * mm
J8165_CELL_H = 67.7 * mm


def _draw_qr(
    c: canvas.Canvas, data: str, x: float, y: float, size: float, border: int = 4
) -> None:
    qr = QrCodeWidget(data or "", barLevel="M", barBorder=border)
    bounds = qr.getBounds()
    width = (bounds[2] - bounds[0]) or 1
    height = (bounds[3] - bounds[1]) or 1
    drawing = Drawing(size, size, transform=[size / width, 0, 0, size / height, 0, 0])
    drawing.add(qr)
    renderPDF.draw(drawing, c, x, y)


def _load_label_asset(filename: str) -> ImageReader | None:
    path = _LABEL_ASSET_DIR / filename
    if not path.exists():
        return None
    return ImageReader(str(path))


def _draw_l6008_label(
    pdf: canvas.Canvas,
    cell_left: float,
    cell_bottom: float,
    serial: str,
    qr_url: str,
    free_text: str,
    brand_text: str,
    assets: dict[str, ImageReader | None],
) -> None:
    """Dessine une etiquette L6008 fidele au gabarit inaltérable."""

    cell_top = cell_bottom + L6008_CELL_H

    # Pictogrammes fixes (logo innled, CE, DEEE).
    for filename, x_off, top, width_mm, height_mm in _L6008_FIXED_ART:
        art = assets.get(filename)
        if art is None:
            continue
        pdf.drawImage(
            art,
            cell_left + x_off * mm,
            cell_top - (top + height_mm) * mm,
            width=width_mm * mm,
            height=height_mm * mm,
            mask="auto",
            preserveAspectRatio=True,
        )

    # "innled.fr" vertical sur le bord gauche.
    if brand_text:
        pdf.saveState()
        pdf.setFillGray(0)
        pdf.setFont("Helvetica", _L6008_VERT_SIZE)
        pdf.translate(cell_left + _L6008_VERT_X * mm, cell_bottom + _L6008_VERT_BOTTOM * mm)
        pdf.rotate(90)
        pdf.drawString(0, 0, brand_text)
        pdf.restoreState()

    # QR code (variable). Zone de silence reduite (1 module) : l'etiquette
    # offre deja une marge blanche autour, et cela rapproche le rendu du gabarit.
    _draw_qr(
        pdf,
        qr_url,
        cell_left + _L6008_QR_X * mm,
        cell_top - (_L6008_QR_TOP + _L6008_QR_SIZE) * mm,
        _L6008_QR_SIZE * mm,
        border=1,
    )

    # Champ texte libre (emplacement du "MUZA®").
    pdf.setFillGray(0)
    if free_text:
        pdf.setFont("Helvetica", _L6008_TEXT_SIZE)
        pdf.drawString(
            cell_left + _L6008_TEXT_X * mm,
            cell_top - _L6008_TEXT_BASELINE_TOP * mm,
            free_text,
        )

    # Numero de serie (variable).
    pdf.setFont("Helvetica-Bold", _L6008_SERIAL_SIZE)
    pdf.drawString(
        cell_left + _L6008_SERIAL_X * mm,
        cell_top - _L6008_SERIAL_BASELINE_TOP * mm,
        serial,
    )


def serial_labels_pdf(
    serials: list[str],
    product_name: str,
    url_for_serial: Callable[[str], str],
    brand_text: str = "innled.fr",
) -> bytes:
    """Planche Avery L6008 fidele au gabarit inaltérable.

    Elements fixes reproduits a l'identique : marquage CE, logo innled, symbole
    DEEE (poubelle barree) et "innled.fr" vertical. Seuls le QR code, le numero
    de serie et le champ texte libre (``product_name``, a l'emplacement du
    "MUZA®" du gabarit) varient d'une etiquette a l'autre.
    """

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    page_height = A4[1]
    per_page = L6008_COLS * L6008_ROWS
    # Champ texte libre : le symbole (R) est ajoute automatiquement, comme sur
    # le gabarit ("MUZA(R)").
    base_text = str(product_name or "").strip()[:14]
    free_text = f"{base_text}®" if base_text else ""
    assets = {filename: _load_label_asset(filename) for filename, *_ in _L6008_FIXED_ART}

    for index, serial in enumerate(serials):
        slot = index % per_page
        if index and slot == 0:
            pdf.showPage()
        col = slot % L6008_COLS
        row = slot // L6008_COLS
        cell_left = L6008_COL0 + col * L6008_COL_PITCH
        cell_bottom = page_height - (L6008_ROW0_TOP + row * L6008_ROW_PITCH) - L6008_CELL_H

        _draw_l6008_label(
            pdf,
            cell_left,
            cell_bottom,
            serial,
            url_for_serial(serial),
            free_text,
            brand_text,
            assets,
        )

    if not serials:
        pdf.setFont("Helvetica", 10)
        pdf.drawString(20 * mm, page_height - 20 * mm, "Aucun numero de serie.")
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


# --- Fiche de fin de fabrication (document A4 recapitulatif) ---
# Colonnes du tableau : (cle de ligne, libelle entete, largeur mm, gras).
_FINISH_SHEET_COLUMNS: tuple[tuple[str, str, float, bool], ...] = (
    ("index", "N", 10.0, False),
    ("serial", "Numero de serie", 38.0, True),
    ("product_family", "Produit", 34.0, False),
    ("produit", "Sous-ensemble", 40.0, False),
    ("date_fab", "Date fab.", 26.0, False),
    ("ordre_fabrication", "Ordre fab.", 32.0, False),
)
_FINISH_SHEET_MARGIN = 15.0 * mm
_FINISH_SHEET_ROW_H = 7.0 * mm
_FINISH_SHEET_ROWS_PER_PAGE = 30


def _truncate_to_width(pdf: canvas.Canvas, text: str, font: str, size: float, max_w: float) -> str:
    text = str(text or "")
    if pdf.stringWidth(text, font, size) <= max_w:
        return text
    ellipsis = "…"
    while text and pdf.stringWidth(text + ellipsis, font, size) > max_w:
        text = text[:-1]
    return text + ellipsis


def _draw_finish_sheet_header(
    pdf: canvas.Canvas,
    page_height: float,
    *,
    title: str,
    meta_lines: list[str],
    page_no: int,
    total_pages: int,
) -> float:
    """Dessine le bandeau de page et retourne l'ordonnee (y) de depart du tableau."""

    left = _FINISH_SHEET_MARGIN
    top = page_height - _FINISH_SHEET_MARGIN
    pdf.setFillGray(0)
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(left, top - 6 * mm, title)
    pdf.setFont("Helvetica", 9)
    pdf.drawRightString(
        A4[0] - _FINISH_SHEET_MARGIN, top - 6 * mm, f"Page {page_no}/{total_pages}"
    )
    y = top - 12 * mm
    pdf.setFont("Helvetica", 9)
    for line in meta_lines:
        pdf.drawString(left, y, line)
        y -= 5 * mm
    y -= 2 * mm
    # Entete du tableau
    pdf.setFont("Helvetica-Bold", 8)
    pdf.setFillGray(0.15)
    x = left
    for _key, header, width_mm, _bold in _FINISH_SHEET_COLUMNS:
        pdf.drawString(x + 1.5 * mm, y, header)
        x += width_mm * mm
    pdf.setFillGray(0)
    line_y = y - 2 * mm
    pdf.setLineWidth(0.6)
    pdf.line(left, line_y, left + sum(c[2] for c in _FINISH_SHEET_COLUMNS) * mm, line_y)
    return line_y - _FINISH_SHEET_ROW_H


def manufacturing_finish_sheet_pdf(
    rows: list[dict[str, Any]],
    *,
    title: str = "Fiche de fin de fabrication",
    ordre_fabrication: str = "",
    date_fab: str = "",
    generated_by: str = "",
    generated_at: str = "",
) -> bytes:
    """Document A4 recapitulant les produits traites dans un lot de fin de fabrication.

    Chaque ``row`` peut contenir : ``serial``, ``product_family``, ``produit``,
    ``date_fab``, ``ordre_fabrication``. Les colonnes manquantes sont laissees vides.
    """

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    page_height = A4[1]

    meta_lines: list[str] = []
    if ordre_fabrication:
        meta_lines.append(f"Ordre de fabrication : {ordre_fabrication}")
    if date_fab:
        meta_lines.append(f"Date de fabrication : {date_fab}")
    meta_lines.append(f"Produits traites : {len(rows)}")
    if generated_by or generated_at:
        suffix = " - ".join(part for part in (generated_by, generated_at) if part)
        meta_lines.append(f"Genere par : {suffix}")

    total_pages = max(1, (len(rows) + _FINISH_SHEET_ROWS_PER_PAGE - 1) // _FINISH_SHEET_ROWS_PER_PAGE)

    if not rows:
        _draw_finish_sheet_header(
            pdf, page_height, title=title, meta_lines=meta_lines, page_no=1, total_pages=1
        )
        pdf.setFont("Helvetica", 10)
        pdf.drawString(_FINISH_SHEET_MARGIN, page_height / 2, "Aucun produit dans ce lot.")
        pdf.showPage()
        pdf.save()
        return buffer.getvalue()

    for page_index in range(total_pages):
        page_no = page_index + 1
        y = _draw_finish_sheet_header(
            pdf, page_height, title=title, meta_lines=meta_lines,
            page_no=page_no, total_pages=total_pages,
        )
        page_rows = rows[
            page_index * _FINISH_SHEET_ROWS_PER_PAGE : (page_index + 1) * _FINISH_SHEET_ROWS_PER_PAGE
        ]
        for offset, row in enumerate(page_rows):
            absolute_index = page_index * _FINISH_SHEET_ROWS_PER_PAGE + offset + 1
            x = _FINISH_SHEET_MARGIN
            for key, _header, width_mm, bold in _FINISH_SHEET_COLUMNS:
                value = str(absolute_index) if key == "index" else str(row.get(key) or "")
                pdf.setFont("Helvetica-Bold" if bold else "Helvetica", 8)
                cell = _truncate_to_width(
                    pdf, value, "Helvetica-Bold" if bold else "Helvetica", 8, (width_mm - 3) * mm
                )
                pdf.drawString(x + 1.5 * mm, y, cell)
                x += width_mm * mm
            y -= _FINISH_SHEET_ROW_H
            pdf.setLineWidth(0.2)
            pdf.setStrokeGray(0.85)
            pdf.line(
                _FINISH_SHEET_MARGIN, y + _FINISH_SHEET_ROW_H - 2 * mm,
                _FINISH_SHEET_MARGIN + sum(c[2] for c in _FINISH_SHEET_COLUMNS) * mm,
                y + _FINISH_SHEET_ROW_H - 2 * mm,
            )
            pdf.setStrokeGray(0)
        pdf.showPage()

    pdf.save()
    return buffer.getvalue()


def bundle_label_pdf(
    bundle_serial: str,
    label: str,
    item_count: int,
    qr_url: str,
    copies: int = 1,
) -> bytes:
    """Planche Avery J8165 : etiquette(s) de bundle (QR + numero bundle + commande)."""

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    page_height = A4[1]
    per_page = J8165_COLS * J8165_ROWS
    total = max(1, min(int(copies or 1), per_page))

    for slot in range(total):
        col = slot % J8165_COLS
        row = slot // J8165_COLS
        cell_left = J8165_COL0 + col * J8165_COL_PITCH
        cell_bottom = page_height - (J8165_ROW0_TOP + row * J8165_ROW_PITCH) - J8165_CELL_H

        qr_size = 42 * mm
        _draw_qr(
            pdf,
            qr_url,
            cell_left + 6 * mm,
            cell_bottom + (J8165_CELL_H - qr_size) / 2,
            qr_size,
        )
        text_x = cell_left + qr_size + 12 * mm
        pdf.setFillGray(0)
        pdf.setFont("Helvetica", 11)
        pdf.drawString(text_x, cell_bottom + J8165_CELL_H - 16 * mm, "BUNDLE")
        pdf.setFont("Helvetica-Bold", 20)
        pdf.drawString(text_x, cell_bottom + J8165_CELL_H - 26 * mm, bundle_serial)
        pdf.setFont("Helvetica", 11)
        if label:
            pdf.drawString(text_x, cell_bottom + J8165_CELL_H - 34 * mm, f"Cmd: {str(label)[:23]}")
        pdf.drawString(text_x, cell_bottom + 14 * mm, f"{item_count} produit(s)")

    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
