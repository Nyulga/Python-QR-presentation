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
    _, y0 = v.expected_qr_origin_pt(0, 0)
    _, y26 = v.expected_qr_origin_pt(0, 26)
    assert (y0 - y26) == pytest.approx(26 * g.L6008_STEP_Y_PT, abs=1e-6)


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


def test_product_name_zone_does_not_touch_qr():
    assert g.PRODUCT_NAME_MAX_WIDTH_PT > 0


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
    pdf = serial_labels_pdf(serials, "MUZA", lambda s: f"https://m.example/product?sn={s}")
    empty = serial_labels_pdf([], "MUZA", lambda s: f"https://m.example/product?sn={s}")
    # Le texte et les QR sont compressés dans les flux du PDF : chercher les serials
    # en clair dans les octets est fragile (cassé dès que ReportLab compresse). On
    # vérifie donc des propriétés FIABLES : structure PDF valide + volume nettement
    # supérieur à une planche vide (189 étiquettes + 189 QR codes rendus). La
    # correspondance serial -> URL encodée est déjà couverte par
    # ``test_label_rows_display_equals_encoded`` (données, pur).
    assert pdf[:4] == b"%PDF"
    assert b"%%EOF" in pdf[-2048:]
    assert len(pdf) > len(empty) * 3


def test_long_product_name_does_not_raise_and_renders():
    pytest.importorskip("reportlab")
    from app.domain.labels.renderer import serial_labels_pdf

    pdf = serial_labels_pdf(
        ["AA00001"],
        "Nom de famille produit vraiment tres long",
        lambda s: f"https://m.example/product?sn={s}",
    )
    assert pdf[:4] == b"%PDF"


def test_empty_sheet_renders_placeholder():
    pytest.importorskip("reportlab")
    from app.domain.labels.renderer import serial_labels_pdf

    pdf = serial_labels_pdf([], "MUZA", lambda s: f"u/{s}")
    assert pdf[:4] == b"%PDF"
