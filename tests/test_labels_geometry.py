"""Tests des planches d'etiquettes L6008.

Deux familles :
- tests de GEOMETRIE et de DONNEES, purs (pas de reportlab) : toujours actifs ;
- tests de RENDU et de DECODAGE QR : actifs seulement si reportlab (et un
  decodeur) sont installes, sinon ``skip`` propre.
"""

from __future__ import annotations

import pytest

from app.domain.labels import geometry as g
from app.domain.labels import validation as v
from app.domain.labels.serials import build_label_rows


# --------------------------------------------------------------------------- #
# A. Geometrie (pur)                                                          #
# --------------------------------------------------------------------------- #
def test_grid_is_7x27_189():
    assert g.L6008_COLS == 7
    assert g.L6008_ROWS == 27
    assert g.L6008_PER_PAGE == 189
    assert v.grid_issues() == []


def test_steps_are_measured_not_rounded():
    # Pas horizontal mesure (et NON 28 mm arrondi = 79,37 pt).
    assert g.L6008_STEP_X_PT == pytest.approx(79.2, abs=1e-6)
    assert g.L6008_STEP_Y_PT == pytest.approx(28.34646, abs=1e-5)


def test_first_qr_x_matches_reference_and_is_vertically_centered():
    left, bottom = v.expected_qr_origin_pt(0, 0)
    # x inchange (gabarit Avery) : marge gauche 8,48 mm + decalage QR 41,5 pt
    # => x ~= 65,54 pt.
    assert left == pytest.approx(65.54, abs=0.05)
    # y : la boite QR (10,80 mm) est desormais CENTREE verticalement dans la
    # cellule (10 mm) => meme debord en haut et en bas.
    cell_left, cell_bottom = g.cell_origin_pt(0, 0)
    overflow_bottom = cell_bottom - bottom
    overflow_top = (bottom + g.L6008_QR_SIZE_PT) - (cell_bottom + g.L6008_CELL_H_PT)
    assert overflow_bottom == pytest.approx(overflow_top, abs=1e-6)
    assert overflow_bottom > 0  # la boite depasse la cellule (cadre blanc transparent)


def test_last_qr_stays_in_page():
    left, bottom = v.expected_qr_origin_pt(g.L6008_COLS - 1, g.L6008_ROWS - 1)
    assert left + g.L6008_QR_SIZE_PT <= g.PAGE_WIDTH_PT
    assert bottom >= 0


def test_no_cumulative_drift_across_columns_and_rows():
    # L'ecart entre 1re et derniere colonne = exactement 6 pas, pas d'arrondi.
    x0, _ = v.expected_qr_origin_pt(0, 0)
    x6, _ = v.expected_qr_origin_pt(6, 0)
    assert (x6 - x0) == pytest.approx(6 * g.L6008_STEP_X_PT, abs=1e-6)
    # En Y : 26 pas EXACTS eux aussi, mais au pas compense (cf. L6008_V_SCALE).
    # L'invariant teste ici reste l'absence d'arrondi cumule, pas la valeur du pas.
    _, y0 = v.expected_qr_origin_pt(0, 0)
    _, y26 = v.expected_qr_origin_pt(0, 26)
    assert (y0 - y26) == pytest.approx(26 * g.L6008_STEP_Y_PT * g.L6008_V_SCALE, abs=1e-6)


def test_vertical_magnification_compensation():
    """La grille remonte de la derive mesuree, proportionnellement a la rangee.

    L'imprimante etire la planche dans le sens d'avance papier : le contenu part
    +1,0 mm trop bas sur la derniere rangee. On contracte donc l'axe Y du meme
    facteur. Verification de bout en bout : ecart nul en haut de page, exactement
    la derive mesuree en bas, et lineaire entre les deux.
    """
    drift_mm = g.L6008_V_DRIFT_MM
    assert drift_mm > 0  # sinon la compensation est desactivee : test caduc

    def raw_top_pt(row: int) -> float:
        """Position non compensee (gabarit Avery pur)."""
        return g.L6008_TOP_MARGIN_PT + row * g.L6008_STEP_Y_PT

    # Derniere rangee : remontee EXACTEMENT egale a la derive mesuree.
    gained_last_mm = (raw_top_pt(26) - g.cell_top_from_page_top_pt(26)) / g.MM
    assert gained_last_mm == pytest.approx(drift_mm, abs=1e-9)

    # Haut de page : quasi immobile (0,05 mm), le gabarit n'est pas deforme la ou
    # il etait deja bon.
    gained_first_mm = (raw_top_pt(0) - g.cell_top_from_page_top_pt(0)) / g.MM
    assert gained_first_mm == pytest.approx(
        drift_mm * g.AVERY_L6008_MM["top_margin"] / g.L6008_V_DRIFT_REF_MM, abs=1e-9
    )
    assert gained_first_mm < 0.1

    # Milieu de planche : correction proportionnelle (~la moitie), pas un saut.
    gained_mid_mm = (raw_top_pt(13) - g.cell_top_from_page_top_pt(13)) / g.MM
    assert gained_first_mm < gained_mid_mm < gained_last_mm
    assert gained_mid_mm == pytest.approx(drift_mm * raw_top_pt(13) / raw_top_pt(26), abs=1e-9)


def test_vertical_compensation_reference_matches_last_row():
    # La distance de reference doit bien etre celle du bord haut de la rangee 26.
    assert g.L6008_V_DRIFT_REF_MM == pytest.approx(273.50, abs=1e-9)
    assert g.L6008_V_DRIFT_REF_MM == pytest.approx(
        (g.L6008_TOP_MARGIN_PT + 26 * g.L6008_STEP_Y_PT) / g.MM, abs=1e-9
    )


def test_print_registration_offset_calibrated():
    # Calage retenu apres impression reelle : pas de decalage horizontal,
    # contenu descendu de 0,5 mm (Y negatif = vers le bas, cf. renderer).
    assert g.L6008_PRINT_OFFSET_X_PT == 0.0
    assert g.L6008_PRINT_OFFSET_Y_PT == pytest.approx(-0.5 * g.MM, abs=1e-6)


def test_print_offset_keeps_all_labels_within_page():
    # Apres correction de calage, aucune etiquette ne sort de la page.
    from app.domain.labels import geometry as geo

    for col in (0, geo.L6008_COLS - 1):
        for row in (0, geo.L6008_ROWS - 1):
            left, bottom = geo.cell_origin_pt(col, row)
            left -= geo.L6008_PRINT_OFFSET_X_PT
            bottom += geo.L6008_PRINT_OFFSET_Y_PT
            assert left >= 0
            assert bottom >= 0
            assert left + geo.L6008_CELL_W_PT <= geo.PAGE_WIDTH_PT
            assert bottom + geo.L6008_CELL_H_PT <= geo.PAGE_HEIGHT_PT


def test_qr_is_larger_than_legacy():
    # L'ancien rendu faisait 6,77 mm ; la cible doit etre nettement plus grande.
    assert g.L6008_QR_SIZE_PT / g.MM > 10.0


def test_text_zone_does_not_touch_qr():
    """La ligne de texte (numero de serie) s'arrete avant la boite QR.

    Depuis la refonte v1.31.0 c'est le seul slot de texte variable (code
    supprime). L'invariant anti-chevauchement reste verte.
    """
    assert g.SERIAL_MAX_WIDTH_PT > 0
    # La largeur disponible s'arrete bien a la marge de securite avant le QR.
    assert (
        g.LABEL_LAYOUT["serial"]["x"] + g.SERIAL_MAX_WIDTH_PT
        == pytest.approx(g.L6008_QR_X_PT - g.TEXT_QR_SAFETY_MARGIN_PT, abs=1e-9)
    )


def test_layout_keeps_only_serial_line():
    """Refonte v1.31.0 : la serie occupe la ligne HAUTE (gras). Ni nom produit,
    ni code de verification ne figurent plus dans le layout.

    Coordonnees mesurees sur le gabarit : inchangees.
    """
    assert "product_name" not in g.LABEL_LAYOUT
    assert "verification_code" not in g.LABEL_LAYOUT
    assert not hasattr(g, "VERIFICATION_CODE_MAX_WIDTH_PT")
    serial = g.LABEL_LAYOUT["serial"]
    assert (serial["x"], serial["baseline_y"], serial["size"]) == (19.679, 12.77, 6.07)


def test_qr_and_fixed_art_untouched_by_r2():
    """Garde-fou : le lot R2 ne touche ni au QR ni aux pictos ni au calage."""
    assert g.L6008_QR_X_PT == 41.5
    assert g.L6008_QR_SIZE_PT == 30.625
    assert g.L6008_FIXED_ART == (
        ("innled-logo.png", 19.3, 21.45, 22.0, 6.25),
        ("ce.png", 7.25, 18.2, 9.3, 6.64),
        ("weee.png", 8.00, 3.29, 9.72, 10.23),
    )


# --------------------------------------------------------------------------- #
# B. Donnees (pur)                                                            #
# --------------------------------------------------------------------------- #
def test_label_rows_display_equals_encoded():
    serials = [f"AA{n:05d}" for n in range(1, 190)]
    rows = build_label_rows(serials, lambda s: f"https://m.example/product?sn={s}")
    assert len(rows) == 189
    assert v.data_issues(rows, expected_count=189) == []
    # Chaque serial affiche est bien present dans son URL.
    assert all(r.serial in r.qr_url for r in rows)


def test_duplicate_serials_are_flagged():
    rows = build_label_rows(["AA1", "AA1"], lambda s: f"u/{s}")
    assert any("double" in issue for issue in v.data_issues(rows))


def test_label_rows_have_no_code_field():
    """Refonte v1.31.0 : la ligne d'etiquette ne porte plus de code."""
    rows = build_label_rows(["AA1"], lambda s: f"u/{s}")
    assert not hasattr(rows[0], "code")
    assert rows[0].serial == "AA1"
    assert rows[0].qr_url == "u/AA1"


# --------------------------------------------------------------------------- #
# C. QR : garde-fou de lisibilite (reportlab requis pour le rendu, mais la    #
#    validation de taille de module n'utilise que la lib ``qrcode``)          #
# --------------------------------------------------------------------------- #
def test_module_size_validation():
    qr = pytest.importorskip("app.domain.labels.qr")
    # URL courte realiste : module bien au-dessus du minimum.
    size = qr.validate_module_size(
        "https://m.example/product?sn=AA00001", g.L6008_QR_SIZE_PT
    )
    assert size >= g.QR_MIN_MODULE_PT
    # URL absurde : doit lever (trop dense pour le gabarit).
    with pytest.raises(qr.LabelDataError):
        qr.validate_module_size("https://example.com/" + "x" * 1200, g.L6008_QR_SIZE_PT)


# --------------------------------------------------------------------------- #
# D. Rendu (reportlab requis)                                                 #
# --------------------------------------------------------------------------- #
@pytest.mark.slow
def test_full_sheet_renders_pdf():
    pytest.importorskip("reportlab")
    from app.domain.labels.renderer import serial_labels_pdf

    serials = [f"AA{n:05d}" for n in range(1, 190)]
    pdf = serial_labels_pdf(serials, lambda s: f"https://m.example/product?sn={s}")
    empty = serial_labels_pdf([], lambda s: f"https://m.example/product?sn={s}")
    # Le texte et les QR sont compressés dans les flux du PDF : chercher les serials
    # en clair dans les octets est fragile (cassé dès que ReportLab compresse). On
    # vérifie donc des propriétés FIABLES : structure PDF valide + volume nettement
    # supérieur à une planche vide (189 étiquettes + 189 QR codes rendus). La
    # correspondance serial -> URL encodée est déjà couverte par
    # ``test_label_rows_display_equals_encoded`` (données, pur).
    assert pdf[:4] == b"%PDF"
    assert b"%%EOF" in pdf[-2048:]
    assert len(pdf) > len(empty) * 3


def test_empty_sheet_renders_placeholder():
    pytest.importorskip("reportlab")
    from app.domain.labels.renderer import serial_labels_pdf

    pdf = serial_labels_pdf([], lambda s: f"u/{s}")
    assert pdf[:4] == b"%PDF"


# --------------------------------------------------------------------------- #
# E. Lot R2 : ajustement automatique de police (invariant anti-chevauchement)  #
# --------------------------------------------------------------------------- #
def _fit_tools():
    """(fit_font_size, stringWidth, polices) ou skip si reportlab absent."""
    pytest.importorskip("reportlab")
    from reportlab.pdfbase import pdfmetrics

    from app.domain.labels.fonts import label_fonts
    from app.domain.labels.renderer import fit_font_size

    return fit_font_size, pdfmetrics.stringWidth, label_fonts()


@pytest.mark.parametrize("length", list(range(1, 31)))
def test_fit_font_size_never_crosses_the_qr_margin(length):
    """PROPRIETE : 1 a 30 caracteres, la serie tient TOUJOURS dans la largeur.

    C'est l'invariant central du lot R2 : le texte ne franchit jamais la marge
    de securite avant la boite QR — et il n'est jamais tronque (on mesure la
    chaine COMPLETE, telle qu'elle sera dessinee).
    """
    fit_font_size, string_width, (_regular, bold) = _fit_tools()
    start = g.LABEL_LAYOUT["serial"]["size"]

    text = ("PREFIXE-9876543210" * 3)[:length]
    size = fit_font_size(text, bold, g.SERIAL_MAX_WIDTH_PT, start)

    assert size > 0
    assert size <= start
    assert string_width(text, bold, size) <= g.SERIAL_MAX_WIDTH_PT + 1e-9


def test_fit_font_size_is_monotone_with_length():
    """Un texte plus long ne donne jamais une police plus grande."""
    fit_font_size, _string_width, (_regular, bold) = _fit_tools()
    start = g.LABEL_LAYOUT["serial"]["size"]

    sizes = [
        fit_font_size(("W" * n), bold, g.SERIAL_MAX_WIDTH_PT, start) for n in range(1, 31)
    ]
    assert all(later <= earlier for earlier, later in zip(sizes, sizes[1:]))
    # Et la reduction est REELLE au-dela d'un certain point (sinon le test ne
    # prouverait rien).
    assert sizes[-1] < sizes[0]


def test_fit_font_size_keeps_full_size_when_it_fits():
    fit_font_size, _string_width, (_regular, bold) = _fit_tools()
    start = g.LABEL_LAYOUT["serial"]["size"]
    # Une serie courte tient a taille pleine : aucune reduction inutile.
    assert fit_font_size("00001", bold, g.SERIAL_MAX_WIDTH_PT, start) == start
    # Texte vide : taille de depart inchangee (rien a dessiner de toute facon).
    assert fit_font_size("", bold, g.SERIAL_MAX_WIDTH_PT, start) == start


def test_serial_sizes_measured_on_representative_serials():
    """Tailles REELLES atteintes (Liberation Sans) — figees pour la recette PO.

    Constat de mesure du lot R2 : a 6,07 pt une serie de 7 caracteres fait deja
    23,6 pt de large pour 20,8 pt disponibles — c'est le bug de chevauchement
    signale (police fixe => la serie mordait sur le QR). Apres ajustement, tout
    tient. Les valeurs ci-dessous sont celles que le PO verra sur papier.
    """
    fit_font_size, string_width, (_regular, bold) = _fit_tools()
    start = g.LABEL_LAYOUT["serial"]["size"]

    # Preuve du bug corrige : a taille fixe, 7 chiffres debordaient.
    assert string_width("0000001", bold, start) > g.SERIAL_MAX_WIDTH_PT

    attendu = {
        "00001": 6.07,  # court : taille pleine
        "0000001": 5.30,  # ancienne generation simple sans prefixe (parc existant)
        "AA00001": 4.90,
        "IN-000001": 4.45,  # generation automatique par defaut (9 caracteres)
        "A900001": 5.10,  # prefixe du parc historique, bloc reserve (7 caracteres)
        "PRE0000001": 3.45,  # plafond de generation (10 caracteres)
    }
    for serial, size in attendu.items():
        obtenu = fit_font_size(serial, bold, g.SERIAL_MAX_WIDTH_PT, start)
        assert obtenu == pytest.approx(size, abs=1e-9), serial
        assert string_width(serial, bold, obtenu) <= g.SERIAL_MAX_WIDTH_PT

    # Justification MESUREE du choix de 6 chiffres pour le prefixe par defaut :
    # a 7 chiffres (``IN-0000001``, 10 caracteres = plafond) la police tombe a
    # 3,95 pt, soit 11 % plus petite que les 4,45 pt de ``IN-000001``. Un cran
    # sous le plafond se paie donc directement en lisibilite sur le papier.
    assert fit_font_size("IN-0000001", bold, g.SERIAL_MAX_WIDTH_PT, start) < attendu["IN-000001"]


def test_sheet_renders_with_short_long_and_legacy_serials():
    """Planche generee sans exception : series courtes, au plafond, legacy longues."""
    pytest.importorskip("reportlab")
    from app.domain.labels.renderer import serial_labels_pdf

    serials = ["1", "0000001", "PRE0000001", "LEGACY-PREFIXE-0000000123456"]
    pdf = serial_labels_pdf(serials, lambda s: f"https://m.example/p/{s}")
    assert pdf[:4] == b"%PDF"
    assert b"%%EOF" in pdf[-2048:]


def test_rendered_serial_stays_left_of_the_qr_box(monkeypatch):
    """Preuve au niveau du RENDU (pas seulement du helper) : rien ne mord le QR.

    On espionne ``drawString`` pendant la generation d'une planche et on verifie,
    pour CHAQUE numero de serie dessine, que son bord droit reste avant la boite
    QR de la meme cellule — y compris apres l'offset de calage imprimante — et
    qu'il est bien sur la ligne HAUTE, en GRAS. Depuis la refonte v1.31.0 la
    serie est le seul texte horizontal variable (code supprime).
    """
    pytest.importorskip("reportlab")
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfgen import canvas

    from app.domain.labels.renderer import serial_labels_pdf

    traces: list[tuple[float, float, str, str, float]] = []
    vrai_draw_string = canvas.Canvas.drawString
    vrai_set_font = canvas.Canvas.setFont
    police_courante: dict[str, tuple[str, float]] = {}

    def espion_set_font(self, psfontname, size, *args, **kwargs):
        police_courante["actuelle"] = (psfontname, size)
        return vrai_set_font(self, psfontname, size, *args, **kwargs)

    def espion_draw_string(self, x, y, text, *args, **kwargs):
        font, size = police_courante.get("actuelle", ("Helvetica", 0.0))
        traces.append((x, y, text, font, size))
        return vrai_draw_string(self, x, y, text, *args, **kwargs)

    monkeypatch.setattr(canvas.Canvas, "setFont", espion_set_font)
    monkeypatch.setattr(canvas.Canvas, "drawString", espion_draw_string)

    serials = ["1", "0000001", "PRE0000001", "LEGACY-PREFIXE-0000000123456"]
    serial_labels_pdf(serials, lambda s: f"https://m.example/p/{s}")

    # "innled.fr" vertical est dessine dans un repere tourne : on ne juge que les
    # textes horizontaux (serie), reperes par leur contenu.
    par_serial = {t[2]: t for t in traces if t[2] in serials}
    assert set(par_serial) == set(serials)

    for index, serial in enumerate(serials):
        col, grid_row = g.col_row_for_slot(g.slot_for_index(index))
        cell_left, cell_bottom = g.cell_origin_pt(col, grid_row, g.PAGE_HEIGHT_PT)
        cell_left -= g.L6008_PRINT_OFFSET_X_PT
        cell_bottom += g.L6008_PRINT_OFFSET_Y_PT
        limite = cell_left + g.L6008_QR_X_PT - g.TEXT_QR_SAFETY_MARGIN_PT

        x_serie, y_serie, _texte, font, size = par_serial[serial]
        assert x_serie == pytest.approx(cell_left + g.LABEL_LAYOUT["serial"]["x"], abs=1e-9)
        assert y_serie == pytest.approx(
            cell_bottom + g.LABEL_LAYOUT["serial"]["baseline_y"], abs=1e-9
        )
        assert x_serie + pdfmetrics.stringWidth(serial, font, size) <= limite + 1e-9
        # La serie est en GRAS.
        assert "Bold" in font


def test_labels_package_stays_pure():
    """Invariant : ``app/domain/labels`` reste un paquet de rendu PUR.

    Ni acces a la configuration, ni primitive cryptographique : le paquet ne
    construit que des coordonnees et du dessin. Garde-fou conserve apres la
    suppression du code de verification (refonte v1.31.0) — il verrouille aussi
    la non-reintroduction d'un derive de secret. Controle sur les IMPORTS reels
    (AST), pas sur la prose des docstrings.
    """
    import ast
    from pathlib import Path

    interdits = {"hmac", "hashlib", "app.core.config"}
    package = Path(__file__).resolve().parent.parent / "app" / "domain" / "labels"
    for module in sorted(package.glob("*.py")):
        tree = ast.parse(module.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = {alias.name for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                names = {node.module or ""}
            else:
                continue
            assert not (names & interdits), f"{module.name} importe {names & interdits}"
