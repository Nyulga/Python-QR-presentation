"""Autres documents PDF : fiche de fin de fabrication (A4 recapitulatif) et
etiquette(s) Avery J8165 (bundle logistique, colis de retour SAV).

La fiche de fin de fabrication est un recapitulatif **groupe par famille**
(dans l'esprit "une feuille par famille" du classeur Excel historique), avec le
nom du sous-ensemble par produit et des **colonnes dynamiques** pour les champs
"production" definis dans Personnalisation fiche interne. L'en-tete porte le
logo Innled de l'application (et non celui de l'Excel). Le QR du bundle reutilise
le rendu vectoriel central (``qr.draw_qr``).
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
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

# --- Fiche de fin de fabrication (document A4, groupe par famille) ---
_FINISH_SHEET_MARGIN = 15.0 * mm
_FINISH_SHEET_ROW_H = 6.4 * mm
# Largeur utile en mm (A4 = 210 mm, marges 15 mm de chaque cote).
_FINISH_USABLE_MM = 180.0
# Logo Innled deja utilise par les planches d'etiquettes (rendu coherent).
_FINISH_ASSET_DIR = Path(__file__).resolve().parent.parent.parent / "static" / "labels"


def _truncate_to_width(pdf: canvas.Canvas, text: str, font: str, size: float, max_w: float) -> str:
    text = str(text or "")
    if pdf.stringWidth(text, font, size) <= max_w:
        return text
    ellipsis = "…"
    while text and pdf.stringWidth(text + ellipsis, font, size) > max_w:
        text = text[:-1]
    return text + ellipsis


def _load_finish_logo() -> ImageReader | None:
    path = _FINISH_ASSET_DIR / "innled-logo.png"
    if not path.exists():
        return None
    try:
        return ImageReader(str(path))
    except Exception:  # pragma: no cover - logo absent/illisible : on s'en passe
        return None


def _finish_columns(fields: list[dict[str, Any]]) -> list[tuple[str, str, float, bool]]:
    """Colonnes du tableau : (cle, entete, largeur mm, gras).

    Colonnes fixes + une colonne par champ "production" (largeur repartie sur la
    place restante).
    """

    # Réf + Désignation = colonnes OBLIGATOIRES de la fiche (toujours présentes,
    # au même titre que le n° de série), pas un champ spécifique optionnel. (v2.49.0)
    base_before: list[tuple[str, str, float, bool]] = [
        ("index", "N", 8.0, False),
        ("serial", "Numero de serie", 30.0, True),
        ("sous_ensemble", "Sous-ensemble", 28.0, False),
        ("reference_code", "Reference", 20.0, True),
        ("reference_designation", "Designation", 34.0, False),
    ]
    base_after: list[tuple[str, str, float, bool]] = [
        ("date_fab", "Date fab.", 20.0, False),
        ("ordre_fabrication", "Ordre fab.", 24.0, False),
    ]
    columns = list(base_before)
    count = len(fields)
    if count:
        fixed = sum(col[2] for col in base_before + base_after)
        avail = max(18.0, _FINISH_USABLE_MM - fixed)
        per = max(16.0, min(40.0, avail / count))
        for field in fields:
            columns.append((f"v_{int(field['id'])}", str(field.get("label") or ""), per, False))
    columns.extend(base_after)
    return columns


def _finish_cell_value(key: str, row: dict[str, Any], row_no: int) -> str:
    if key == "index":
        return str(row_no)
    if key.startswith("v_"):
        return str((row.get("values") or {}).get(key[2:], "") or "")
    return str(row.get(key) or "")


def _render_grouped_document(
    *,
    rows: list[dict[str, Any]],
    columns: list[tuple[str, str, float, bool]],
    title: str,
    meta_lines: list[str],
    empty_message: str = "Aucun produit dans ce document.",
    group_label: str = "Famille",
) -> bytes:
    """Rendu A4 générique d'un tableau récapitulatif groupé par famille.

    Socle partagé par la fiche de fin de fabrication et le bon de livraison :
    en-tête + logo, méta-données, puis un tableau à colonnes dynamiques
    (``columns`` = ``(clé, entête, largeur mm, gras)``) groupé par
    ``product_family``. Les valeurs de cellule sont lues via ``_finish_cell_value``.
    """
    table_w_mm = sum(col[2] for col in columns)
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    page_w, page_h = A4
    logo = _load_finish_logo()
    left = _FINISH_SHEET_MARGIN
    bottom_limit = _FINISH_SHEET_MARGIN + 6 * mm

    def draw_page_header() -> float:
        top = page_h - _FINISH_SHEET_MARGIN
        if logo is not None:
            logo_w = 30 * mm
            logo_h = 12 * mm
            try:
                iw, ih = logo.getSize()
                if iw:
                    logo_h = logo_w * ih / iw
            except Exception:  # pragma: no cover
                pass
            pdf.drawImage(
                logo,
                page_w - _FINISH_SHEET_MARGIN - logo_w,
                top - logo_h,
                width=logo_w,
                height=logo_h,
                mask="auto",
                preserveAspectRatio=True,
            )
        pdf.setFillGray(0)
        pdf.setFont("Helvetica-Bold", 16)
        pdf.drawString(left, top - 6 * mm, title)
        y = top - 14 * mm
        pdf.setFont("Helvetica", 9)
        for line in meta_lines:
            pdf.drawString(left, y, line)
            y -= 5 * mm
        return y - 2 * mm

    def draw_table_header(y: float) -> float:
        pdf.setFont("Helvetica-Bold", 7.5)
        pdf.setFillGray(0.15)
        x = left
        for _key, header, width_mm, _bold in columns:
            pdf.drawString(
                x + 1.2 * mm, y,
                _truncate_to_width(pdf, header, "Helvetica-Bold", 7.5, (width_mm - 2) * mm),
            )
            x += width_mm * mm
        pdf.setFillGray(0)
        line_y = y - 2 * mm
        pdf.setLineWidth(0.6)
        pdf.line(left, line_y, left + table_w_mm * mm, line_y)
        return line_y - _FINISH_SHEET_ROW_H

    if not rows:
        y = draw_page_header()
        pdf.setFont("Helvetica", 10)
        pdf.drawString(left, y - 10 * mm, empty_message)
        pdf.showPage()
        pdf.save()
        return buffer.getvalue()

    # Regroupement par famille en preservant l'ordre d'apparition.
    groups: list[tuple[str, list[dict[str, Any]]]] = []
    index_of: dict[str, int] = {}
    for row in rows:
        family = str(row.get("product_family") or "").strip() or "Sans famille"
        if family not in index_of:
            index_of[family] = len(groups)
            groups.append((family, []))
        groups[index_of[family]][1].append(row)

    y = draw_page_header()
    row_no = 0
    for family, family_rows in groups:
        if y < bottom_limit + 16 * mm:
            pdf.showPage()
            y = draw_page_header()
        pdf.setFillGray(0)
        pdf.setFont("Helvetica-Bold", 10)
        pdf.drawString(left, y, f"{group_label} : {family}  ({len(family_rows)})")
        y -= 6 * mm
        y = draw_table_header(y)
        for row in family_rows:
            if y < bottom_limit:
                pdf.showPage()
                y = draw_page_header()
                pdf.setFont("Helvetica-Bold", 10)
                pdf.drawString(left, y, f"{group_label} : {family} (suite)")
                y -= 6 * mm
                y = draw_table_header(y)
            row_no += 1
            x = left
            for key, _header, width_mm, bold in columns:
                font = "Helvetica-Bold" if bold else "Helvetica"
                value = _finish_cell_value(key, row, row_no)
                pdf.setFont(font, 7.5)
                pdf.drawString(
                    x + 1.2 * mm, y,
                    _truncate_to_width(pdf, value, font, 7.5, (width_mm - 2) * mm),
                )
                x += width_mm * mm
            y -= _FINISH_SHEET_ROW_H
            pdf.setLineWidth(0.2)
            pdf.setStrokeGray(0.85)
            pdf.line(
                left, y + _FINISH_SHEET_ROW_H - 2 * mm,
                left + table_w_mm * mm, y + _FINISH_SHEET_ROW_H - 2 * mm,
            )
            pdf.setStrokeGray(0)
        y -= 3 * mm

    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def manufacturing_finish_sheet_pdf(
    rows: list[dict[str, Any]],
    *,
    fields: list[dict[str, Any]] | None = None,
    title: str = "Fiche de fin de fabrication",
    sheet_serial: str = "",
    ordre_fabrication: str = "",
    date_fab: str = "",
    generated_by: str = "",
    generated_at: str = "",
) -> bytes:
    """Document A4 recapitulant un lot de fin de fabrication, groupe par famille.

    ``rows`` : une entree par produit, ``{"serial", "product_family",
    "sous_ensemble", "date_fab", "ordre_fabrication", "values": {str(field_id):
    valeur}}``. ``fields`` : champs "production" (ordre des colonnes), chacun
    ``{"id", "label"}``.
    """
    fields = fields or []
    meta_lines: list[str] = []
    if sheet_serial:
        meta_lines.append(f"Fiche : {sheet_serial}")
    if ordre_fabrication:
        meta_lines.append(f"Ordre de fabrication : {ordre_fabrication}")
    if date_fab:
        meta_lines.append(f"Date de fabrication : {date_fab}")
    meta_lines.append(f"Produits traites : {len(rows)}")
    if generated_by or generated_at:
        suffix = " - ".join(part for part in (generated_by, generated_at) if part)
        meta_lines.append(f"Genere par : {suffix}")
    return _render_grouped_document(
        rows=rows,
        columns=_finish_columns(fields),
        title=title,
        meta_lines=meta_lines,
        empty_message="Aucun produit dans cette fiche.",
    )


def _delivery_columns(fields: list[dict[str, Any]]) -> list[tuple[str, str, float, bool]]:
    """Colonnes du bon de livraison : (cle, entete, largeur mm, gras).

    Comme la fiche de fin de fab, mais orientée expédition : on ajoute la colonne
    « Bundle » (le regroupement d'origine du produit, vide si expédié à l'unité) et
    on retire date/ordre de fabrication. Une colonne par champ « logistique ».
    """
    base_before: list[tuple[str, str, float, bool]] = [
        ("index", "N", 8.0, False),
        ("serial", "Numero de serie", 30.0, True),
        ("sous_ensemble", "Sous-ensemble", 26.0, False),
        ("reference_code", "Reference", 20.0, True),
        ("reference_designation", "Designation", 32.0, False),
        ("bundle_serial", "Bundle", 22.0, False),
    ]
    columns = list(base_before)
    count = len(fields)
    if count:
        fixed = sum(col[2] for col in base_before)
        avail = max(18.0, _FINISH_USABLE_MM - fixed)
        per = max(16.0, min(40.0, avail / count))
        for field in fields:
            columns.append((f"v_{int(field['id'])}", str(field.get("label") or ""), per, False))
    return columns


def delivery_note_pdf(
    rows: list[dict[str, Any]],
    *,
    fields: list[dict[str, Any]] | None = None,
    title: str = "Bon de livraison",
    note_serial: str = "",
    order_number: str = "",
    bundle_serials: list[str] | None = None,
    generated_by: str = "",
    generated_at: str = "",
) -> bytes:
    """Document A4 récapitulant une expédition (bon de livraison), groupé par famille.

    ``rows`` : une entrée par produit expédié, ``{"serial", "product_family",
    "sous_ensemble", "reference_code", "reference_designation", "bundle_serial",
    "values": {str(field_id): valeur}}``. ``fields`` : champs « logistique »
    (ordre des colonnes), chacun ``{"id", "label"}``.
    """
    fields = fields or []
    bundle_serials = bundle_serials or []
    meta_lines: list[str] = []
    if note_serial:
        meta_lines.append(f"Bon de livraison : {note_serial}")
    if order_number:
        meta_lines.append(f"Commande : {order_number}")
    meta_lines.append(f"Produits expedies : {len(rows)}")
    if bundle_serials:
        meta_lines.append(f"Bundles : {len(bundle_serials)} ({', '.join(bundle_serials)})")
    if generated_by or generated_at:
        suffix = " - ".join(part for part in (generated_by, generated_at) if part)
        meta_lines.append(f"Genere par : {suffix}")
    return _render_grouped_document(
        rows=rows,
        columns=_delivery_columns(fields),
        title=title,
        meta_lines=meta_lines,
        empty_message="Aucun produit dans ce bon de livraison.",
    )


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


# --- Etiquette de dossier SAV (colis de retour) -----------------------------
# Meme planche J8165 que le bundle, mise en page differente : le NUMERO RMA
# occupe une bande HAUTE pleine largeur (c'est ce qu'un humain lit sur le carton,
# et "RMA-AAAA-XXXXXX" ne tient pas dans la colonne etroite du gabarit bundle),
# le QR et les informations client/series se partagent la bande BASSE.
_RMA_LABEL_MARGIN = 6 * mm
_RMA_LABEL_QR_SIZE = 34 * mm
# Au-dela, les series ne sont plus listees : on affiche "+N" plutot que de
# deborder du gabarit (une etiquette qui deborde est une etiquette illisible).
# 5 series + la ligne "+N" tiennent au-dessus de la marge basse de 6 mm :
#   client 40,7 mm -> "Serie(s) :" 34,7 -> 5 lignes de 4,2 -> 13,7 -> "+N" 9,5.
_RMA_LABEL_MAX_SERIALS = 5


def rma_label_pdf(
    rma_number: str,
    client_name: str,
    serials: list[str] | None,
    qr_url: str,
    copies: int = 1,
) -> bytes:
    """Planche Avery J8165 : etiquette(s) de colis de retour SAV.

    Contenu : le numero ``RMA-AAAA-XXXXXX`` en evidence, le nom du client, les
    numeros de serie du dossier (tronques en "+N" au-dela de six) et le QR de
    ``qr_url``.

    ``qr_url`` doit etre l'URL PUBLIQUE A JETON du dossier (``.../r/{jeton}``).
    Elle ne contient JAMAIS de numero de serie : le QR encode le jeton opaque,
    jamais une donnee metier (acquis du LOT 4, anti-enumeration). L'appelant est
    responsable de la construire ; une URL vide leve ``ValueError`` plutot que de
    produire une etiquette au QR mort, qui serait collee sur un carton sans que
    personne ne s'en apercoive.
    """
    clean_url = str(qr_url or "").strip()
    if not clean_url:
        raise ValueError("rma_label_pdf : URL publique vide (QR mort interdit).")

    serials = [str(s) for s in (serials or []) if str(s or "").strip()]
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

        text_left = cell_left + _RMA_LABEL_MARGIN
        full_width = J8165_CELL_W - 2 * _RMA_LABEL_MARGIN

        # Bande HAUTE : nature du colis puis numero de dossier, pleine largeur.
        pdf.setFillGray(0)
        pdf.setFont("Helvetica", 10)
        pdf.drawString(text_left, cell_bottom + J8165_CELL_H - 9 * mm, "RETOUR SAV")
        pdf.setFont("Helvetica-Bold", 20)
        pdf.drawString(
            text_left,
            cell_bottom + J8165_CELL_H - 19 * mm,
            _truncate_to_width(pdf, rma_number, "Helvetica-Bold", 20, full_width),
        )

        # Bande BASSE, colonne gauche : le QR (jeton opaque).
        draw_qr(pdf, clean_url, text_left, cell_bottom + _RMA_LABEL_MARGIN, _RMA_LABEL_QR_SIZE)

        # Bande BASSE, colonne droite : client puis series.
        info_x = text_left + _RMA_LABEL_QR_SIZE + _RMA_LABEL_MARGIN
        info_width = cell_left + J8165_CELL_W - _RMA_LABEL_MARGIN - info_x
        line_y = cell_bottom + J8165_CELL_H - 27 * mm
        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawString(
            info_x, line_y, _truncate_to_width(pdf, client_name, "Helvetica-Bold", 11, info_width)
        )

        if serials:
            line_y -= 6 * mm
            pdf.setFont("Helvetica", 8)
            pdf.drawString(info_x, line_y, "Serie(s) :")
            shown = serials[:_RMA_LABEL_MAX_SERIALS]
            for serial in shown:
                line_y -= 4.2 * mm
                pdf.drawString(
                    info_x, line_y, _truncate_to_width(pdf, serial, "Helvetica", 8, info_width)
                )
            remaining = len(serials) - len(shown)
            if remaining > 0:
                line_y -= 4.2 * mm
                pdf.drawString(info_x, line_y, f"+{remaining}")

    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
