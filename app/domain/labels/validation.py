"""Controles de non-regression sur la planche L6008 (purs, sans reportlab).

Verifie les invariants geometriques et de donnees attendus d'une planche
complete : nombre d'emplacements, grille 7 x 27, positions du premier et du
dernier QR, absence de debordement hors page, et coherence affiche/encode.
"""

from __future__ import annotations

from app.domain.labels import geometry as g
from app.domain.labels.serials import LabelRow


def expected_qr_origin_pt(
    col: int, row: int, page_height_pt: float = g.PAGE_HEIGHT_PT
) -> tuple[float, float]:
    """Coin bas-gauche absolu de la boite QR pour la cellule (col, row)."""
    cell_left, cell_bottom = g.cell_origin_pt(col, row, page_height_pt)
    box = g.LABEL_LAYOUT["qr_outer_box"]
    return cell_left + box["x"], cell_bottom + box["y"]


def grid_issues() -> list[str]:
    """Anomalies structurelles de la grille (liste vide = conforme)."""
    issues: list[str] = []
    if g.L6008_COLS != 7:
        issues.append(f"colonnes attendues 7, obtenu {g.L6008_COLS}")
    if g.L6008_ROWS != 27:
        issues.append(f"lignes attendues 27, obtenu {g.L6008_ROWS}")
    if g.L6008_PER_PAGE != 189:
        issues.append(f"emplacements attendus 189, obtenu {g.L6008_PER_PAGE}")

    # Le QR de la derniere cellule ne doit pas sortir de la page.
    last_left, last_bottom = expected_qr_origin_pt(g.L6008_COLS - 1, g.L6008_ROWS - 1)
    box = g.LABEL_LAYOUT["qr_outer_box"]
    if last_left + box["size"] > g.PAGE_WIDTH_PT:
        issues.append("le QR de la derniere colonne deborde a droite")
    if last_bottom < 0:
        issues.append("le QR de la derniere ligne deborde en bas de page")

    # Aucune des deux lignes de texte (serie en haut, code de verification en
    # bas — lot R2) ne doit mordre sur la boite QR : leur largeur disponible doit
    # rester strictement positive. Remplace explicitement l'ancien controle
    # ``nom produit`` (le nom produit ne figure plus sur l'etiquette).
    if g.SERIAL_MAX_WIDTH_PT <= 0:
        issues.append("la zone numero de serie chevauche la boite QR")
    if g.VERIFICATION_CODE_MAX_WIDTH_PT <= 0:
        issues.append("la zone code de verification chevauche la boite QR")
    return issues


def data_issues(rows: list[LabelRow], expected_count: int | None = None) -> list[str]:
    """Anomalies de donnees : unicite, coherence affiche/encode, comptage."""
    issues: list[str] = []
    serials = [r.serial for r in rows]
    if expected_count is not None and len(serials) != expected_count:
        issues.append(f"{expected_count} serials attendus, obtenu {len(serials)}")
    if len(set(serials)) != len(serials):
        issues.append("serials en double sur la planche")
    for row in rows:
        # Le serial affiche doit etre present dans l'URL encodee (meme source).
        if row.serial and row.serial not in row.qr_url:
            issues.append(f"incoherence affiche/encode pour {row.serial}")
    return issues
