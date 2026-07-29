"""Geometrie des planches d'etiquettes Avery.

Ce module ne contient QUE des constantes et des calculs de coordonnees : pas
de dependance a reportlab, pas d'I/O, pas de logique metier. Il est donc
importable et testable sans aucune dependance externe (cf. tests/test_labels_geometry.py).

Toutes les valeurs L6008 sont MESUREES sur le gabarit de reference fourni
(``AveryL6008-Etiquettesinaltérables.pdf``) au niveau des operateurs PDF, pas
approximees a l'oeil :

- page A4 portrait ;
- cellule mesuree : 72 x 28,34646 pt (= 25,40 x 10,00 mm) ;
- pas horizontal 79,200 pt (PAS un arrondi a 28 mm) / pas vertical 28,34646 pt ;
- premiere cellule (col 0) : bord gauche a x = 24,0 pt ;
- premiere rangee (row 0) : bord haut a 38,36 pt du haut de page.

Repere : reportlab travaille depuis le COIN BAS-GAUCHE de la page. Les positions
internes d'une etiquette (``LABEL_LAYOUT``) sont exprimees depuis le coin
BAS-GAUCHE de la cellule. Les helpers ci-dessous font la conversion haut/bas.
"""

from __future__ import annotations

# 1 mm en points PostScript (72 pt = 1 pouce = 25,4 mm). Defini ici pour rester
# independant de reportlab.lib.units.
MM: float = 72.0 / 25.4

# --- Gabarit officiel Avery L6008 (SOURCE DE VERITE UNIQUE) ---
# Valeurs extraites du fichier de reference Avery `Avery-Etiquette-L6008.avery`
# (gabarit officiel), exprimees en MILLIMETRES et utilisees telles quelles.
# TOUTE la grille ci-dessous en est derivee par conversion mm -> points : ne plus
# coder de constante de grille en points en dur, tout ajuster ICI.
AVERY_L6008_MM: dict[str, float] = {
    "page_width": 210.0,
    "page_height": 297.0,
    "columns": 7,
    "rows": 27,
    "label_width": 25.4,
    "label_height": 10.0,
    "left_margin": 8.48,
    "top_margin": 13.50,
    "horizontal_pitch": 27.94,
    "vertical_pitch": 10.0,
    "horizontal_gap": 2.54,
    "vertical_gap": 0.0,
}

# --- Page A4 (= dimensions du gabarit, impression a 100 %) ---
PAGE_WIDTH_PT: float = AVERY_L6008_MM["page_width"] * MM  # 210 mm
PAGE_HEIGHT_PT: float = AVERY_L6008_MM["page_height"] * MM  # 297 mm

# --- Grille L6008 (etiquettes serie), DERIVEE du gabarit officiel ---
L6008_COLS: int = int(AVERY_L6008_MM["columns"])
L6008_ROWS: int = int(AVERY_L6008_MM["rows"])
L6008_PER_PAGE: int = L6008_COLS * L6008_ROWS  # 189

L6008_COL0_X_PT: float = AVERY_L6008_MM["left_margin"] * MM  # bord gauche cellule col 0 (8,48 mm)
L6008_TOP_MARGIN_PT: float = AVERY_L6008_MM["top_margin"] * MM  # haut page -> bord haut cellule row 0 (13,50 mm)
L6008_STEP_X_PT: float = AVERY_L6008_MM["horizontal_pitch"] * MM  # pas horizontal (25,4 + 2,54 gap = 27,94 mm)
L6008_STEP_Y_PT: float = AVERY_L6008_MM["vertical_pitch"] * MM  # pas vertical (10 mm, gap nul)
L6008_CELL_W_PT: float = AVERY_L6008_MM["label_width"] * MM  # 25,40 mm
L6008_CELL_H_PT: float = AVERY_L6008_MM["label_height"] * MM  # 10,00 mm

# Decalage horizontal applique a TOUT le contenu d'une etiquette (textes,
# pictos, QR) sans toucher a la grille. Mis a 0 apres calibrage reel : a 4 pt le
# contenu etait pousse vers la droite et le bord droit du QR debordait de ~1,46 mm
# dans le vide entre deux etiquettes (hors autocollant). A 0 le QR rentre
# entierement dans la cellule (debord droit ~0,04 mm = cadre blanc transparent).
L6008_CONTENT_X_SHIFT_PT: float = 0.0

# --- Correction de calage (registration) imprimante ---
# Decalage applique a TOUT le contenu au rendu (renderer.py), SANS toucher au
# gabarit (le contour de cellule reste a la position Avery officielle).
# Convention : X negatif = vers la droite, Y negatif = vers le bas
# (cf. renderer : cell_left -= OFFSET_X ; cell_bottom += OFFSET_Y).
# Cale apres test d'impression reel : contenu descendu de 0,5 mm (Y = -0,5 mm) ;
# pas de decalage horizontal. Le residu fin restant peut toujours se regler cote
# imprimante (fonction "Image Shift" du pilote Konica Minolta bizhub C258).
L6008_PRINT_OFFSET_X_PT: float = 0.0
L6008_PRINT_OFFSET_Y_PT: float = -0.5 * MM  # contenu descendu de 0,5 mm

# --- Correction de MAGNIFICATION verticale (derive progressive) ---
# A NE PAS confondre avec l'offset ci-dessus. Symptome mesure a l'impression
# (Konica bizhub C258, 2026-07-28) : le contenu ne se decale pas d'un bloc, il
# descend PROGRESSIVEMENT rangee apres rangee, l'ecart atteignant +1,0 mm sur la
# derniere (rangee 26). C'est une erreur d'agrandissement du moteur (avance
# papier), pas un decalage : elle est PROPORTIONNELLE a la distance depuis le
# bord d'attaque (haut de page). Consequence pratique : la fonction
# "Image Shift" du pilote, qui ne fait que TRANSLATER, ne peut pas la corriger.
# Ce n'est pas non plus un defaut de la grille : celle-ci est calculee en
# flottants exacts (13,50 mm + row * 10 mm), l'erreur numerique est ~1e-13 mm.
#
# Compensation : on contracte tout l'axe Y du gabarit du meme facteur, applique
# dans ``cell_top_from_page_top_pt`` (point de passage unique de la grille
# verticale). La rangee 0 ne bouge que de 0,05 mm, la rangee 26 remonte de
# 1,00 mm, les rangees intermediaires au prorata.
# La hauteur de cellule n'est PAS mise a l'echelle : seules les POSITIONS
# derivent (l'etirement a l'interieur d'une etiquette vaut 0,04 mm, negligeable).
#
# /!\ Facteur propre a CETTE imprimante, comme L6008_PRINT_OFFSET_Y_PT :
# remettre L6008_V_DRIFT_MM a 0.0 pour retrouver le gabarit Avery pur.
# Signe : positif = le contenu imprime part TROP BAS en fin de planche.
L6008_V_DRIFT_MM: float = 1.0
# Distance de reference sur laquelle cette derive a ete mesuree : du haut de page
# au bord haut de la derniere rangee (13,50 + 26 x 10 = 273,50 mm).
L6008_V_DRIFT_REF_MM: float = (
    AVERY_L6008_MM["top_margin"]
    + (AVERY_L6008_MM["rows"] - 1) * AVERY_L6008_MM["vertical_pitch"]
)
# Facteur applique aux ordonnees mesurees depuis le HAUT de page (~0,996344).
L6008_V_SCALE: float = 1.0 - L6008_V_DRIFT_MM / L6008_V_DRIFT_REF_MM

# --- Boite QR (variable) ---
# Carre blanc + QR vectoriel de 30,625 pt (10,80 mm). La boite depasse la cellule
# (10 mm) : c'est le cadre blanc, transparent a l'impression, donc sans gene
# (confirme par le client). x = 41,5 pt mesure sur la reference.
# y : CENTRE verticalement dans la cellule apres calibrage (debord egal ~0,40 mm
# en haut et en bas), au lieu de l'ancien -1,35 pt qui le calait trop bas.
L6008_QR_X_PT: float = 41.5
L6008_QR_SIZE_PT: float = 30.625  # 10,80 mm (l'ancien rendu ne faisait que 6,77 mm)
L6008_QR_Y_PT: float = (L6008_CELL_H_PT - L6008_QR_SIZE_PT) / 2.0  # QR centre verticalement

# Zone de silence (quiet zone) minimale exigee, en nombre de modules.
QR_QUIET_MODULES: int = 4
# Taille de module minimale fiable a l'impression.
QR_MIN_MODULE_PT: float = 0.25 * MM  # ~0,7087 pt

# --- Mise en page d'une etiquette L6008 ---
# Positions internes (origine = coin BAS-GAUCHE de la cellule). ``x`` = decalage
# horizontal ; pour le texte ``baseline_y`` = ordonnee de la ligne de base.
# Pour les pictogrammes : ``top`` = distance depuis le bord HAUT de la cellule.
#
# Les elements VARIABLES (QR, numero de serie, "innled.fr" vertical) sont
# calibres sur les mesures exactes de la reference. Les pictogrammes fixes (logo
# innled, CE, DEEE) conservent leur placement PNG mesure, situe dans la bande
# gauche (0-12 pt) sans collision avec le QR agrandi.
#
# HISTORIQUE : le lot R2 (v1.29.1) avait mis le NUMERO DE SERIE en gras sur la
# ligne HAUTE (ex-nom produit) et un CODE DE VERIFICATION sur la ligne BASSE. La
# refonte v1.31.0 SUPPRIME le code : il ne reste que la ligne HAUTE (numero de
# serie, gras). Le nom produit ne figure plus sur l'etiquette (information
# accessible sur la fiche via le QR). Les COORDONNEES de la serie sont celles
# mesurees sur le gabarit, inchangees.
LABEL_LAYOUT: dict[str, dict[str, float]] = {
    # QR code (variable).
    "qr_outer_box": {
        "x": L6008_QR_X_PT,
        "y": L6008_QR_Y_PT,
        "size": L6008_QR_SIZE_PT,
    },
    # "innled.fr" vertical sur le bord gauche (rotation 90 deg).
    "vertical_url": {
        "x": -1.6085,
        "y": 2.851,
        "td_x": 0.4697,
        "td_y": -8.0942,
        "size": 6.0,
    },
    # Numero de serie (variable, GRAS) : ligne HAUTE, ligne de base mesuree a
    # y ~= 12,77 pt (ancienne position du nom produit).
    "serial": {
        "x": 19.679,
        "baseline_y": 12.77,
        "size": 6.07,
    },
}

# Pictogrammes fixes : (fichier, x_pt, y_bas_pt, largeur_pt, hauteur_pt).
# Coordonnees MESUREES sur le gabarit de reference (chaque picto y est une image
# placee par une matrice ``cm`` precise) ; origine = coin BAS-GAUCHE de la
# cellule, en points. Les boites sont remplies EXACTEMENT (cf. renderer, sans
# preservation du ratio) pour reproduire la planche a l'identique ; la
# transparence des PNG gere le reste (ex. le nom produit passe sous la zone
# transparente du logo). Ces boites remplacent les anciennes valeurs en mm qui
# entraient en collision avec les textes/QR repositionnes.
#
# CE (ratio 1,40) et DEEE (0,95) ont le meme ratio que les images du gabarit :
# leurs boites sont reprises telles quelles (remplissage exact = pas de
# deformation). Le logo innled de notre asset est plus large/fin (ratio 3,52)
# que l'image du gabarit : on le place dans la bande HAUTE, entre le CE et le
# QR, a une taille respectant son ratio (donc sans deformation) et sans
# chevaucher le nom produit (qui passe dessous) ni le QR (a droite).
L6008_FIXED_ART: tuple[tuple[str, float, float, float, float], ...] = (
    ("innled-logo.png", 19.3, 21.45, 22.0, 6.25),
    ("ce.png", 7.25, 18.2, 9.3, 6.64),
    ("weee.png", 8.00, 3.29, 9.72, 10.23),
)

# --- Largeurs de texte disponibles avant la boite QR (invariant anti-chevauchement) ---
# Marge de securite avant le bord GAUCHE de la boite QR : le texte ne franchit
# JAMAIS cette limite (le rendu reduit la police pour tenir, cf.
# ``renderer.fit_font_size``). Valeur historique du nom produit, conservee.
TEXT_QR_SAFETY_MARGIN_PT: float = 1.0

# Largeur de texte disponible pour le numero de serie (la largeur depend du
# ``x`` du slot). Seul slot de texte variable restant depuis la refonte v1.31.0.
SERIAL_MAX_WIDTH_PT: float = (
    L6008_QR_X_PT - LABEL_LAYOUT["serial"]["x"] - TEXT_QR_SAFETY_MARGIN_PT
)


# --- Helpers de coordonnees (purs) ---
def slot_for_index(index: int) -> int:
    """Position (0..188) de l'etiquette ``index`` sur sa page."""
    return index % L6008_PER_PAGE


def col_row_for_slot(slot: int) -> tuple[int, int]:
    """(colonne, ligne) lues de gauche a droite puis de haut en bas."""
    return slot % L6008_COLS, slot // L6008_COLS


def cell_left_pt(col: int) -> float:
    """Bord gauche de la cellule de colonne ``col`` (origine bas-gauche page)."""
    return L6008_COL0_X_PT + col * L6008_STEP_X_PT


def cell_top_from_page_top_pt(row: int) -> float:
    """Distance entre le haut de page et le bord HAUT de la cellule ``row``.

    Le resultat est contracte par ``L6008_V_SCALE`` : compensation de la
    magnification verticale de l'imprimante (cf. la section dediee plus haut).
    C'est le SEUL point ou la grille verticale est produite, donc le seul endroit
    a corriger.
    """
    return (L6008_TOP_MARGIN_PT + row * L6008_STEP_Y_PT) * L6008_V_SCALE


def cell_bottom_pt(row: int, page_height_pt: float = PAGE_HEIGHT_PT) -> float:
    """Bord BAS de la cellule ``row`` dans le repere reportlab (bas-gauche)."""
    return page_height_pt - cell_top_from_page_top_pt(row) - L6008_CELL_H_PT


def cell_origin_pt(
    col: int, row: int, page_height_pt: float = PAGE_HEIGHT_PT
) -> tuple[float, float]:
    """Coin bas-gauche de la cellule (col, row) en points reportlab."""
    return cell_left_pt(col), cell_bottom_pt(row, page_height_pt)
