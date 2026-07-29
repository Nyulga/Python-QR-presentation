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
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from reportlab.graphics.barcode.code128 import Code128
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.domain.constants import (
    PACKING_LIST_CODE_128,
    PACKING_LIST_CODE_DEFAULT,
    PACKING_LIST_CODE_NONE,
    normalize_packing_list_code_format,
)
from app.domain.labels.qr import LabelDataError, draw_qr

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
    group_key: str = "product_family",
    group_fallback: str = "Sans famille",
    row_code: _RowCode | None = None,
) -> bytes:
    """Rendu A4 générique d'un tableau récapitulatif groupé par famille.

    Socle partagé par la fiche de fin de fabrication et la packing list :
    en-tête + logo, méta-données, puis un tableau à colonnes dynamiques
    (``columns`` = ``(clé, entête, largeur mm, gras)``) groupé par ``group_key``.
    Les valeurs de cellule sont lues via ``_finish_cell_value``.

    ``group_key`` porte le champ de regroupement : ``product_family`` pour la
    fiche de fin de fabrication, ``sous_ensemble`` pour la packing list (chaque
    sous-ensemble y forme un bloc titré, précédé d'un filet).

    ``row_code`` (packing list uniquement) ajoute sous chaque ligne produit un
    code lisible par machine portant son numéro de série. À ``None`` — le cas de
    la fiche de fin de fabrication et du réglage « none » — le rendu est celui
    d'avant l'ajout, à l'octet près : la hauteur ajoutée vaut zéro et aucun appel
    de dessin supplémentaire n'est émis.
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

    # Regroupement en preservant l'ordre d'apparition.
    groups: list[tuple[str, list[dict[str, Any]]]] = []
    index_of: dict[str, int] = {}
    for row in rows:
        family = str(row.get(group_key) or "").strip() or group_fallback
        if family not in index_of:
            index_of[family] = len(groups)
            groups.append((family, []))
        groups[index_of[family]][1].append(row)

    # Hauteur ajoutee par le bloc code, et boite horizontale qui lui est
    # allouee : de la colonne du numero de serie jusqu'a la marge droite.
    code_extra = (row_code.extra_height_mm * mm) if row_code else 0.0
    code_x = left + (row_code.indent_mm * mm if row_code else 0.0)
    code_max_w = page_w - _FINISH_SHEET_MARGIN - code_x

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
            # Le bloc code descend sous la ligne de base : on exige sa hauteur en
            # plus avant d'engager la ligne, sinon il franchirait la marge basse.
            if y - code_extra < bottom_limit:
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
            y -= _FINISH_SHEET_ROW_H + code_extra
            # Filet de separation : toujours 2 mm sous le BAS de la ligne (le
            # decalage de ``y`` porte deja la hauteur du bloc code, donc
            # l'expression est inchangee quand il n'y en a pas).
            separator_y = y + _FINISH_SHEET_ROW_H - 2 * mm
            if row_code is not None:
                # Le code occupe la bande comprise entre le filet (+ respiration)
                # et la ligne de base du texte (- respiration) : aucun
                # chevauchement avec le texte ni avec la ligne suivante.
                row_code.draw(
                    pdf,
                    code_x,
                    separator_y + _PACKING_LIST_CODE_PAD_MM * mm,
                    str(row.get("serial") or ""),
                    code_max_w,
                )
            pdf.setLineWidth(0.2)
            pdf.setStrokeGray(0.85)
            pdf.line(left, separator_y, left + table_w_mm * mm, separator_y)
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


# --- Code lisible par machine de la packing list ----------------------------
# Le code ne contient QUE le numero de serie, tel qu'il est stocke : pas d'URL,
# pas de prefixe, pas de separateur. Des qu'on y met deux champs il faut une
# convention que l'ERP du client sait lire (GS1 ou separateur documente) : c'est
# une negociation commerciale, pas un choix technique. Le reste des informations
# reste imprime en texte dans les colonnes existantes.
#
# PLACEMENT : SOUS la ligne produit, PAS dans une colonne. Le calcul qui a
# tranche, en millimetres :
#   - largeur utile A4 = 210,0 - 2 x 15,0 (marges) = 180,0 mm ;
#   - colonnes de la packing list (cf. ``_delivery_columns``) =
#     8,0 + 32,0 + 26,0 + 70,0 + 26,0 = 162,0 mm ; il reste 18,0 mm ;
#   - or un Code 128 mesure, module minimal 0,25 mm et zone de silence comprise
#     (largeurs mesurees sur reportlab, pas estimees) : 35,20 mm pour "A900001"
#     (7 car.), 40,70 mm pour "IN-000001" (9 car., le format de generation
#     courant), 48,95 mm pour 20 caracteres. Il faudrait donc rogner plus de
#     22,0 mm sur la designation pour lui faire une colonne ;
#   - reduire le module sous 0,25 mm est exclu : c'est la contrainte forte du 1D,
#     un code comprime ne se scanne plus.
# => le code passe SOUS la ligne, pour les DEUX formats. Un QR de 12,0 mm
#    tiendrait dans les 18,0 mm restants, mais lui faire une colonne imposerait
#    DEUX mises en page selon le reglage, et une hauteur de ligne d'au moins
#    12,0 mm de toute facon : le gain serait nul pour le cout d'une geometrie
#    conditionnelle. CONSEQUENCE FORTE : la largeur du tableau ne depend NI du
#    format de code NI d'aucun reglage, donc aucun debordement ni chevauchement
#    de colonne n'est possible.
#
# QR : 12,0 mm de cote. Un numero de serie tient dans un QR version 1 (21 modules
# + 2 x 4 modules de zone de silence = 29 modules) jusqu'a 20 caracteres, soit un
# module de 12,0 / 29 = 0,414 mm = 1,66 x le plancher d'impression
# ``QR_MIN_MODULE_PT`` (0,25 mm). ``draw_qr`` verifie cette taille a chaque appel
# et n'est JAMAIS appele avec ``validate=False``.
_PACKING_LIST_QR_SIZE_MM = 12.0
# Code 128 : module (dimension X) 0,25 mm, plancher d'impression retenu, le meme
# que celui du QR. Hauteur de barres 8,0 mm : la regle usuelle demande au moins
# 15 % de la longueur du symbole, soit 6,11 mm pour un symbole de 40,70 mm.
_PACKING_LIST_CODE128_BAR_WIDTH_MM = 0.25
_PACKING_LIST_CODE128_HEIGHT_MM = 8.0
# Respiration au-dessus et au-dessous du bloc code, dans la ligne produit.
_PACKING_LIST_CODE_PAD_MM = 1.2
# HAUTEUR DE LIGNE. La ligne de texte fait 6,4 mm (``_FINISH_SHEET_ROW_H``) ; le
# bloc code ajoute sa hauteur + 2 x 1,2 mm :
#   - qr      : 6,4 + 12,0 + 2,4 = 20,8 mm par produit ;
#   - code128 : 6,4 +  8,0 + 2,4 = 16,8 mm par produit ;
#   - none    : 6,4 mm, soit le document strictement inchange.
# Consequence assumee, MESUREE sur un document de 100 produits sans champ
# logistique : 10 produits par page en QR et 12 en Code 128, contre 33
# aujourd'hui. Un code lisible coute de la hauteur ; le retrecir pour gagner des
# pages produirait un code que le client ne scannerait pas.


@dataclass(frozen=True)
class _RowCode:
    """Bloc « code machine » dessine sous chaque ligne produit d'un tableau.

    ``height_mm`` est la hauteur du code seul ; ``indent_mm`` le decalage
    horizontal depuis la marge gauche (le code s'aligne sous la colonne du numero
    de serie). ``draw`` recoit ``(pdf, x, y_bas, valeur, largeur_max_pt)`` et ne
    dessine RIEN si la valeur ne tient pas : un PDF d'expedition ne doit jamais
    echouer sur un probleme de mise en forme.
    """

    height_mm: float
    indent_mm: float
    draw: Callable[[canvas.Canvas, float, float, str, float], None]

    @property
    def extra_height_mm(self) -> float:
        """Hauteur ajoutee a la ligne de texte par le bloc code."""

        return self.height_mm + 2 * _PACKING_LIST_CODE_PAD_MM


def _draw_row_qr(
    pdf: canvas.Canvas, x: float, y: float, value: str, max_width_pt: float
) -> None:
    """QR du numero de serie, coin bas-gauche en (``x``, ``y``)."""

    size = _PACKING_LIST_QR_SIZE_MM * mm
    if not value or size > max_width_pt:
        return
    try:
        draw_qr(pdf, value, x, y, size)
    except LabelDataError:
        # Serie exceptionnellement longue : le module descendrait sous le
        # plancher d'impression. On prefere une ligne sans code (la serie reste
        # imprimee en texte) a un code illisible ou a un PDF en erreur.
        return


def _draw_row_code128(
    pdf: canvas.Canvas, x: float, y: float, value: str, max_width_pt: float
) -> None:
    """Code 128 du numero de serie, coin bas-gauche en (``x``, ``y``)."""

    if not value:
        return
    try:
        widget = Code128(
            value,
            barWidth=_PACKING_LIST_CODE128_BAR_WIDTH_MM * mm,
            barHeight=_PACKING_LIST_CODE128_HEIGHT_MM * mm,
            humanReadable=False,
            quiet=True,
        )
    except Exception:  # pragma: no cover - serie non encodable (donnee heritee)
        return
    # Largeur proportionnelle a la longueur de la serie : au-dela de la place
    # disponible on ne dessine pas plutot que de comprimer le module sous
    # 0,25 mm (un Code 128 comprime ne se scanne plus).
    if widget.width > max_width_pt:
        return
    widget.drawOn(pdf, x, y)


def _packing_list_row_code(code_format: str, indent_mm: float) -> _RowCode | None:
    """Bloc code correspondant au reglage, ou ``None`` pour « aucun code ».

    Le reglage est NORMALISE ici : une valeur inconnue retombe sur le defaut.
    """

    resolved = normalize_packing_list_code_format(code_format)
    if resolved == PACKING_LIST_CODE_NONE:
        return None
    if resolved == PACKING_LIST_CODE_128:
        return _RowCode(_PACKING_LIST_CODE128_HEIGHT_MM, indent_mm, _draw_row_code128)
    return _RowCode(_PACKING_LIST_QR_SIZE_MM, indent_mm, _draw_row_qr)


def _delivery_columns(
    fields: list[dict[str, Any]] | None = None,
) -> list[tuple[str, str, float, bool]]:
    """Colonnes de la packing list : (cle, entete, largeur mm, gras).

    Le document que le CLIENT recoit ne porte plus que les informations de base
    et le code machine (decision PO du 2026-07-29) : numero de ligne, numero de
    serie, reference, designation, bundle d'origine. Deux consequences :

    - les champs LOGISTIQUES configurables ne sont plus imprimes. Ils restent
      saisis, controles et conserves dans l'instantane du document (``fields``
      est toujours recu et stocke) : ce sont des informations de PREPARATION
      interne, pas des informations d'expedition. ``fields`` n'est donc plus lu
      ici, et le parametre subsiste pour ne pas casser les appelants ;
    - le SOUS-ENSEMBLE quitte le tableau : il devient le titre du bloc qui separe
      les produits (cf. ``group_key`` de ``_render_grouped_document``), ce qui
      evite de repeter la meme valeur sur chaque ligne.

    Largeurs, en millimetres, sur les 180,0 mm utiles (A4 moins 2 x 15,0 mm) :
    8,0 + 32,0 + 26,0 + 70,0 + 26,0 = 162,0 mm, soit 18,0 mm de garde. Les
    colonnes sont FIXES : la largeur du tableau ne depend plus d'aucun reglage,
    donc plus aucun debordement n'est possible. La designation passe de 32,0 a
    70,0 mm — c'est la place liberee par les colonnes retirees, et c'est elle qui
    etait tronquee en premier.
    """

    return [
        ("index", "N", 8.0, False),
        ("serial", "Numero de serie", 32.0, True),
        ("reference_code", "Reference", 26.0, True),
        ("reference_designation", "Designation", 70.0, False),
        ("bundle_serial", "Bundle", 26.0, False),
    ]


def delivery_note_pdf(
    rows: list[dict[str, Any]],
    *,
    fields: list[dict[str, Any]] | None = None,
    title: str = "Packing list",
    note_serial: str = "",
    order_number: str = "",
    bundle_serials: list[str] | None = None,
    generated_by: str = "",
    generated_at: str = "",
    code_format: str = PACKING_LIST_CODE_DEFAULT,
) -> bytes:
    """Document A4 récapitulant une expédition (packing list), groupé par famille.

    ``rows`` : une entrée par produit expédié, ``{"serial", "product_family",
    "sous_ensemble", "reference_code", "reference_designation", "bundle_serial",
    "values": {str(field_id): valeur}}``. Les produits sont regroupés par
    **sous-ensemble**, chaque bloc portant son titre : une packing list mêlant
    plusieurs sous-ensembles reste lisible sans répéter l'information ligne à
    ligne.

    ``fields`` (champs « logistique ») est toujours accepté et conservé dans
    l'instantané, mais **n'est plus imprimé** : le document du client ne porte
    que les informations de base et le code machine (cf. ``_delivery_columns``).

    ``code_format`` (``qr`` / ``code128`` / ``none``) pose sous chaque ligne un
    code lisible par machine contenant le SEUL numéro de série — la clé d'entrée
    en stock des ERP clients. Une valeur inconnue retombe sur le défaut sans
    lever. Chaque produit expédié a sa propre ligne, y compris regroupé en
    bundle (``bundle_serial`` n'est qu'une colonne) : un code par ligne suffit,
    il n'y a aucun cas particulier « bundle ».
    """
    fields = fields or []
    bundle_serials = bundle_serials or []
    meta_lines: list[str] = []
    if note_serial:
        meta_lines.append(f"Packing list : {note_serial}")
    # Le CLIENT est l'information la plus utile de l'en-tete pour son
    # destinataire : elle vient juste apres le numero de document. Elle est lue
    # dans l'instantane (fige a l'expedition), jamais dans la fiche produit
    # courante. Les documents emis avant cette evolution n'en portent pas : la
    # ligne est alors simplement absente, sans repli sur une donnee vivante qui
    # trahirait l'instantane.
    clients = list(
        dict.fromkeys(str(row.get("client") or "").strip() for row in rows if row.get("client"))
    )
    if len(clients) == 1:
        meta_lines.append(f"Client : {clients[0]}")
    elif clients:
        meta_lines.append(f"Clients : {', '.join(clients)}")
    if order_number:
        meta_lines.append(f"Commande : {order_number}")
    meta_lines.append(f"Produits expedies : {len(rows)}")
    if bundle_serials:
        meta_lines.append(f"Bundles : {len(bundle_serials)} ({', '.join(bundle_serials)})")
    # Le nom de l'auteur ne figure PLUS sur le document : c'est une information
    # interne de tracabilite, sans valeur pour le client, et elle reste portee
    # par ``delivery_notes.created_by_username`` et par le journal. Seule la date
    # d'emission est imprimee. ``generated_by`` est conserve dans la signature :
    # les appelants (web et mobile) le fournissent deja, et le retirer romprait
    # leur appel sans rien apporter.
    if generated_at:
        meta_lines.append(f"Emis le : {generated_at}")
    columns = _delivery_columns()
    # Le code s'aligne sous la colonne du numéro de série : largeur de la colonne
    # d'index (8,0 mm) + le retrait de texte des cellules (1,2 mm).
    indent_mm = (columns[0][2] if columns else 0.0) + 1.2
    return _render_grouped_document(
        rows=rows,
        columns=columns,
        title=title,
        meta_lines=meta_lines,
        empty_message="Aucun produit dans cette packing list.",
        group_label="Sous-ensemble",
        group_key="sous_ensemble",
        group_fallback="Sans sous-ensemble",
        row_code=_packing_list_row_code(code_format, indent_mm),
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
