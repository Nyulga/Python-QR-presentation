"""Rendu PDF des planches d'etiquettes serie Avery L6008.

Ce module orchestre uniquement le DESSIN : il assemble la geometrie
(``geometry``), le QR vectoriel (``qr``) et les polices (``fonts``). Il ne
genere pas de serial, n'ouvre pas de base, ne construit pas d'URL (injectee).

Le paquet ``labels`` reste PUR au sens des secrets : le ``pepper`` du code de
verification (lot R1) n'entre JAMAIS ici. Les codes sont derives par l'appelant
(``app.domain.services.public_code.derive_verification_code``) et arrivent en
DONNEES, via le callback ``code_for_serial``.
"""

from __future__ import annotations

import io
import math
from pathlib import Path
from typing import Callable

from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas

from app.domain.labels import geometry as g
from app.domain.labels.fonts import label_fonts
from app.domain.labels.qr import draw_qr
from app.domain.labels.serials import build_label_rows

_LABEL_ASSET_DIR = Path(__file__).resolve().parent.parent.parent / "static" / "labels"

# Pas de reduction de la police d'ajustement (cf. ``fit_font_size``).
# 0,05 pt et non 0,25 pt : aux tailles reellement atteintes sur cette etiquette
# (3-5 pt, MESUREES), un pas de 0,25 pt gaspille jusqu'a 7 % de la hauteur de
# texte disponible — or c'est exactement la zone ou la lisibilite se joue (le PO
# recette a l'oeil sur papier). Un pas de 0,05 pt colle a la taille optimale
# sans rien changer a l'invariant (on arrondit toujours VERS LE BAS).
FONT_FIT_STEP_PT: float = 0.05


def _load_label_asset(filename: str) -> ImageReader | None:
    path = _LABEL_ASSET_DIR / filename
    if not path.exists():
        return None
    return ImageReader(str(path))


def fit_font_size(
    text: str,
    font: str,
    max_width_pt: float,
    start_size_pt: float,
    step_pt: float = FONT_FIT_STEP_PT,
) -> float:
    """Plus grande taille <= ``start_size_pt`` dont le texte tient dans la largeur.

    Invariant du lot R2 : le texte ne franchit JAMAIS la marge de securite avant
    la boite QR (``max_width_pt``) et n'est JAMAIS tronque — c'est la POLICE qui
    se reduit. Il n'y a donc **pas de plancher dur** : une serie hors norme
    (parc deja imprime) s'imprime petite plutot que de mordre le QR ou d'etre
    coupee. Le plafond de generation (10 caracteres, cf.
    ``SerialService.MAX_SERIAL_LENGTH``) empeche tout NOUVEAU cas extreme.

    ``pdfmetrics.stringWidth`` est strictement lineaire en taille : la taille
    exacte de remplissage se calcule directement (``max_width / largeur a 1 pt``)
    puis s'arrondit VERS LE BAS au pas ``step_pt``. Aucune boucle, resultat
    deterministe et monotone (un texte plus long ne donne jamais une taille plus
    grande).
    """
    if not text:
        return start_size_pt
    unit_width = pdfmetrics.stringWidth(text, font, 1.0)
    if unit_width <= 0:  # texte sans glyphe mesurable : rien a reduire
        return start_size_pt
    if unit_width * start_size_pt <= max_width_pt:
        return start_size_pt
    exact = max_width_pt / unit_width  # taille qui remplit EXACTEMENT la largeur
    stepped = math.floor(exact / step_pt) * step_pt
    # ``stepped`` vaut 0 uniquement dans un cas pathologique (largeur nulle ou
    # texte absurdement long) : on rend alors la taille exacte, jamais 0, pour
    # que le texte reste dessine ET dans la marge.
    return stepped if stepped > 0 else max(exact, 0.0)


def _draw_l6008_label(
    pdf: canvas.Canvas,
    cell_left: float,
    cell_bottom: float,
    serial: str,
    qr_url: str,
    code_text: str,
    brand_text: str,
    assets: dict[str, ImageReader | None],
    fonts: tuple[str, str],
) -> None:
    """Dessine une etiquette L6008 fidele au gabarit inalterable.

    Deux lignes de texte variables (lot R2) : le numero de serie en GRAS sur la
    ligne haute, le code de verification sur la ligne basse. ``code_text`` vide
    (pepper non configure) => ligne basse simplement absente, jamais de code
    factice.
    """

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

    pdf.setFillGray(0)

    # Ligne HAUTE : numero de serie (gras), jamais tronque, police reduite si
    # necessaire pour ne pas franchir la marge de securite avant le QR.
    if serial:
        serial_cfg = layout["serial"]
        serial_size = fit_font_size(
            serial, bold, g.SERIAL_MAX_WIDTH_PT, serial_cfg["size"]
        )
        pdf.setFont(bold, serial_size)
        pdf.drawString(cell_left + serial_cfg["x"], cell_bottom + serial_cfg["baseline_y"], serial)

    # Ligne BASSE : code de verification public (6 signes = taille pleine).
    if code_text:
        code_cfg = layout["verification_code"]
        code_size = fit_font_size(
            code_text, regular, g.VERIFICATION_CODE_MAX_WIDTH_PT, code_cfg["size"]
        )
        pdf.setFont(regular, code_size)
        pdf.drawString(cell_left + code_cfg["x"], cell_bottom + code_cfg["baseline_y"], code_text)


def serial_labels_pdf(
    serials: list[str],
    url_for_serial: Callable[[str], str],
    code_for_serial: Callable[[str], str] | None = None,
    brand_text: str = "innled.fr",
) -> bytes:
    """Planche Avery L6008 fidele au gabarit inalterable.

    Elements fixes reproduits a l'identique : marquage CE, logo innled, symbole
    DEEE et "innled.fr" vertical. Varient : le QR vectoriel, le numero de serie
    (ligne haute, gras) et le code de verification (ligne basse). Le QR encode
    l'URL renvoyee par ``url_for_serial`` ; le serial affiche provient de la meme
    source.

    ``code_for_serial`` (lot R2) renvoie le code de verification a imprimer sous
    la serie. Absent, ou renvoyant une chaine vide (pepper non configure cote
    appelant) => etiquette SANS ligne de code, jamais de code factice. Le pepper
    lui-meme n'entre jamais dans ce paquet.
    """

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(g.PAGE_WIDTH_PT, g.PAGE_HEIGHT_PT))
    fonts = label_fonts()
    assets = {filename: _load_label_asset(filename) for filename, *_ in g.L6008_FIXED_ART}
    rows = build_label_rows(serials, url_for_serial, code_for_serial)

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
            row.code,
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
