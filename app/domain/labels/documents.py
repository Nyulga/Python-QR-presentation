"""Autres documents PDF : fiche de fin de fabrication (A4 recapitulatif) et
etiquette(s) de bundle Avery J8165.

Comportement inchange par rapport a l'ancien module ``labels.py`` ; seule
l'etiquette serie L6008 a ete recalibree (cf. ``renderer.py``). Le QR du bundle
reutilise desormais le rendu vectoriel central (``qr.draw_qr``).
"""

from __future__ import annotations

import io
from typing import Any

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from app.domain.labels.qr import draw_qr

# --- Grille Avery J8165 (etiquettes bundle/colis) : 2 colonnes x 4 lignes ---
J8165_COLS = 2
J8165_ROWS = 4
J8165_COL0 = 4.65 * mm
J8165_ROW0_TOP = 13.0 * mm
J8165_COL_PITCH = 101.6 * mm
J8165_ROW_PITCH = 67.7 * mm
J8165_CELL_W = 99.1 * mm
J8165_CELL_H = 67.7 * mm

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
        draw_qr(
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
