"""Genere un poster A3 geant du fonctionnement metier Innled QR v1.19.3."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from textwrap import wrap

from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "Diagramme_geant_fonctionnement_Innled_QR_v1.19.3_A3.pdf"

PAGE_W, PAGE_H = landscape(A3)

NAVY = colors.HexColor("#061B34")
NAVY_DARK = colors.HexColor("#031326")
BLUE = colors.HexColor("#1267D8")
BLUE_2 = colors.HexColor("#0B4FA3")
GOLD = colors.HexColor("#C59A4A")
GOLD_LIGHT = colors.HexColor("#F1E3C4")
CREAM = colors.HexColor("#FBF8F1")
WHITE = colors.white
TEXT = colors.HexColor("#071B3B")
MUTED = colors.HexColor("#536276")
LINE = colors.HexColor("#D8CCB9")
GREEN = colors.HexColor("#1B8F5A")
GREEN_LIGHT = colors.HexColor("#E7F5EE")
ORANGE = colors.HexColor("#E18A13")
ORANGE_LIGHT = colors.HexColor("#FFF0D7")
RED = colors.HexColor("#C83D3D")
RED_LIGHT = colors.HexColor("#FBE6E6")
PURPLE = colors.HexColor("#7254E8")
PURPLE_LIGHT = colors.HexColor("#EEEAFD")
CYAN = colors.HexColor("#268EA6")
CYAN_LIGHT = colors.HexColor("#E6F5F8")


def text_lines(text: str, width: int) -> list[str]:
    lines: list[str] = []
    for raw in str(text).split("\n"):
        lines.extend(wrap(raw, width=width) or [""])
    return lines


def draw_lines(
    c: canvas.Canvas,
    text: str,
    x: float,
    y: float,
    width: int,
    *,
    font: str = "Helvetica",
    size: float = 7.3,
    leading: float = 9.0,
    color=TEXT,
    center: bool = False,
) -> float:
    c.setFont(font, size)
    c.setFillColor(color)
    for line in text_lines(text, width):
        if center:
            c.drawCentredString(x, y, line)
        else:
            c.drawString(x, y, line)
        y -= leading
    return y


def arrow(
    c: canvas.Canvas,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    *,
    color=NAVY,
    width: float = 1.3,
) -> None:
    c.saveState()
    c.setStrokeColor(color)
    c.setFillColor(color)
    c.setLineWidth(width)
    c.line(x1, y1, x2, y2)
    # small arrow head, enough for horizontal and vertical-ish links
    dx = x2 - x1
    dy = y2 - y1
    if abs(dx) >= abs(dy):
        sign = 1 if dx >= 0 else -1
        c.line(x2, y2, x2 - sign * 6, y2 + 4)
        c.line(x2, y2, x2 - sign * 6, y2 - 4)
    else:
        sign = 1 if dy >= 0 else -1
        c.line(x2, y2, x2 - 4, y2 - sign * 6)
        c.line(x2, y2, x2 + 4, y2 - sign * 6)
    c.restoreState()


def connector(
    c: canvas.Canvas,
    points: list[tuple[float, float]],
    *,
    color=NAVY,
    width: float = 1.25,
) -> None:
    c.saveState()
    c.setStrokeColor(color)
    c.setFillColor(color)
    c.setLineWidth(width)
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        c.line(x1, y1, x2, y2)
    x1, y1 = points[-2]
    x2, y2 = points[-1]
    dx = x2 - x1
    dy = y2 - y1
    if abs(dx) >= abs(dy):
        sign = 1 if dx >= 0 else -1
        c.line(x2, y2, x2 - sign * 6, y2 + 4)
        c.line(x2, y2, x2 - sign * 6, y2 - 4)
    else:
        sign = 1 if dy >= 0 else -1
        c.line(x2, y2, x2 - 4, y2 - sign * 6)
        c.line(x2, y2, x2 + 4, y2 - sign * 6)
    c.restoreState()


def box(
    c: canvas.Canvas,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    body: str,
    *,
    color=BLUE,
    fill=WHITE,
    title_size: float = 8.5,
    body_size: float = 6.7,
    body_width: int = 23,
    number: str | None = None,
) -> None:
    c.saveState()
    c.setFillColor(fill)
    c.setStrokeColor(LINE)
    c.setLineWidth(0.9)
    c.roundRect(x, y, w, h, 7, fill=1, stroke=1)
    c.setFillColor(color)
    c.roundRect(x, y + h - 0.48 * cm, w, 0.48 * cm, 7, fill=1, stroke=0)
    c.rect(x, y + h - 0.25 * cm, w, 0.25 * cm, fill=1, stroke=0)
    if number:
        c.setFillColor(NAVY_DARK)
        c.circle(x + 0.28 * cm, y + h - 0.24 * cm, 0.17 * cm, fill=1, stroke=0)
        c.setFont("Helvetica-Bold", 7)
        c.setFillColor(WHITE)
        c.drawCentredString(x + 0.28 * cm, y + h - 0.32 * cm, number)
        title_x = x + 0.55 * cm
        c.setFont("Helvetica-Bold", title_size)
        c.setFillColor(WHITE)
        c.drawString(title_x, y + h - 0.34 * cm, title)
    else:
        c.setFont("Helvetica-Bold", title_size)
        c.setFillColor(WHITE)
        c.drawCentredString(x + w / 2, y + h - 0.34 * cm, title)
    draw_lines(
        c,
        body,
        x + 0.18 * cm,
        y + h - 0.78 * cm,
        body_width,
        size=body_size,
        leading=body_size + 1.7,
        color=MUTED,
    )
    c.restoreState()


def decision(
    c: canvas.Canvas,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    body: str,
    *,
    color=ORANGE,
) -> None:
    c.saveState()
    path = c.beginPath()
    path.moveTo(x + w / 2, y + h)
    path.lineTo(x + w, y + h / 2)
    path.lineTo(x + w / 2, y)
    path.lineTo(x, y + h / 2)
    path.close()
    c.setFillColor(WHITE)
    c.setStrokeColor(color)
    c.setLineWidth(1.8)
    c.drawPath(path, fill=1, stroke=1)
    c.setFillColor(TEXT)
    c.setFont("Helvetica-Bold", 8.2)
    c.drawCentredString(x + w / 2, y + h * 0.58, title)
    draw_lines(
        c,
        body,
        x + w / 2,
        y + h * 0.38,
        18,
        size=6.4,
        leading=7.8,
        color=MUTED,
        center=True,
    )
    c.restoreState()


def lane(
    c: canvas.Canvas,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    *,
    color=NAVY,
    fill=colors.Color(1, 1, 1, alpha=0.35),
) -> None:
    c.saveState()
    c.setFillColor(fill)
    c.setStrokeColor(colors.HexColor("#E5D9C6"))
    c.setLineWidth(0.5)
    c.roundRect(x, y, w, h, 9, fill=1, stroke=1)
    c.setFillColor(color)
    c.roundRect(x, y + h - 0.55 * cm, w, 0.55 * cm, 9, fill=1, stroke=0)
    c.rect(x, y + h - 0.30 * cm, w, 0.30 * cm, fill=1, stroke=0)
    c.setFillColor(WHITE)
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(x + 0.25 * cm, y + h - 0.37 * cm, title)
    c.restoreState()


def mini_card(
    c: canvas.Canvas,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    lines: list[str],
    *,
    color=GOLD,
) -> None:
    c.saveState()
    c.setFillColor(WHITE)
    c.setStrokeColor(LINE)
    c.roundRect(x, y, w, h, 7, fill=1, stroke=1)
    c.setStrokeColor(color)
    c.setLineWidth(3)
    c.line(x, y + h, x + w, y + h)
    c.setFillColor(TEXT)
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(x + 0.24 * cm, y + h - 0.42 * cm, title)
    yy = y + h - 0.78 * cm
    c.setFont("Helvetica", 6.8)
    c.setFillColor(MUTED)
    for item in lines:
        c.setFillColor(color)
        c.circle(x + 0.30 * cm, yy + 2, 1.8, fill=1, stroke=0)
        yy = draw_lines(c, item, x + 0.46 * cm, yy, 43, size=6.8, leading=8.2, color=MUTED)
        yy -= 0.05 * cm
    c.restoreState()


def build() -> None:
    c = canvas.Canvas(str(OUTPUT), pagesize=landscape(A3))
    c.setTitle("Diagramme geant fonctionnement Innled QR v1.19.3")

    c.setFillColor(CREAM)
    c.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)

    # Header
    c.setFillColor(NAVY)
    c.roundRect(0.8 * cm, PAGE_H - 2.35 * cm, PAGE_W - 1.6 * cm, 1.65 * cm, 15, fill=1, stroke=0)
    c.setFillColor(GOLD)
    c.rect(0.8 * cm, PAGE_H - 2.35 * cm, 0.18 * cm, 1.65 * cm, fill=1, stroke=0)
    c.setFillColor(WHITE)
    c.setFont("Helvetica-Bold", 21)
    c.drawString(1.28 * cm, PAGE_H - 1.35 * cm, "Fonctionnement synthetique complet - Innled QR")
    c.setFont("Helvetica", 9.5)
    c.setFillColor(GOLD_LIGHT)
    c.drawString(
        1.30 * cm,
        PAGE_H - 1.93 * cm,
        "Cycle produit : numero de serie -> qualite -> fin fabrication -> stock -> bundle / expedition | v1.19.3",
    )
    c.setFillColor(GOLD)
    c.roundRect(PAGE_W - 6.7 * cm, PAGE_H - 1.72 * cm, 5.4 * cm, 0.58 * cm, 12, fill=1, stroke=0)
    c.setFillColor(WHITE)
    c.setFont("Helvetica-Bold", 8.8)
    c.drawCentredString(PAGE_W - 4.0 * cm, PAGE_H - 1.52 * cm, f"A3 paysage - {date.today().isoformat()}")

    # Lanes
    lane_y = PAGE_H - 15.80 * cm
    lane_h = 12.95 * cm
    lane_x = 0.9 * cm
    lane_w = PAGE_W - 1.8 * cm
    lane(c, lane_x, lane_y + 9.20 * cm, lane_w, 3.45 * cm, "1. Creation / Atelier", color=BLUE_2, fill=colors.HexColor("#F4F8FD"))
    lane(c, lane_x, lane_y + 5.05 * cm, lane_w, 3.70 * cm, "2. Controle qualite et decision", color=ORANGE, fill=ORANGE_LIGHT)
    lane(c, lane_x, lane_y + 1.02 * cm, lane_w, 3.55 * cm, "3. Fin fabrication / Stock", color=GREEN, fill=GREEN_LIGHT)
    lane(c, lane_x, 1.10 * cm, lane_w, 4.35 * cm, "4. Logistique / Public / Mobile", color=NAVY, fill=colors.HexColor("#F4F1EA"))

    # Top row
    bw = 4.55 * cm
    bh = 2.20 * cm
    gap = 0.52 * cm
    x1 = 1.35 * cm
    y1 = lane_y + 9.78 * cm
    top = [
        ("Generation serie", "Admin genere une plage. PDF etiquettes L6008 possible. Chaque QR pointe vers la fiche publique.", BLUE, "1"),
        ("Numero cree", "Produit actif mais non qualifie : produit = Numero non affecte, statut = Non affecte.", BLUE, "2"),
        ("Affectation", "Choix produit + sous-ensemble. Si absent : alerte article non cree.", PURPLE, "3"),
        ("Controle qualite", "Le produit entre dans le circuit QC, avec controles standards ou regles par sous-ensemble.", ORANGE, "4"),
    ]
    top_centers: list[tuple[float, float]] = []
    for i, (title, body, color, num) in enumerate(top):
        x = x1 + i * (bw + gap)
        box(c, x, y1, bw, bh, title, body, color=color, body_width=24, number=num)
        top_centers.append((x + bw / 2, y1 + bh / 2))
        if i:
            arrow(c, x - gap + 0.13 * cm, y1 + bh / 2, x - 0.10 * cm, y1 + bh / 2, color=NAVY)

    # Side admin customization in top lane
    mini_card(
        c,
        23.3 * cm,
        y1,
        8.2 * cm,
        bh,
        "Reglages qui pilotent le flux",
        [
            "Referentiel Produits / sous-ensembles",
            "Regles QC par produit et sous-ensemble",
            "Champs fixes et classes routes par etape",
            "Layouts et colonnes personnalises par user",
        ],
        color=PURPLE,
    )
    mini_card(
        c,
        32.0 * cm,
        y1,
        8.7 * cm,
        bh,
        "Systeme",
        [
            "FastAPI intranet + API mobile",
            "MariaDB metier",
            "Logs + page bugs superadmin",
            "Directus isole et optionnel",
        ],
        color=NAVY,
    )

    # Quality decisions row
    y2 = lane_y + 5.70 * cm
    qc_x = x1 + 3 * (bw + gap)
    decision(c, qc_x + 0.35 * cm, y2 + 0.30 * cm, 3.75 * cm, 1.85 * cm, "Resultat QC", "attente / KO / OK", color=ORANGE)
    connector(
        c,
        [
            (top_centers[3][0], y1),
            (top_centers[3][0], y2 + 2.15 * cm),
            (qc_x + 2.22 * cm, y2 + 2.15 * cm),
        ],
        color=ORANGE,
    )

    box(
        c,
        2.05 * cm,
        y2,
        5.1 * cm,
        2.35 * cm,
        "En attente",
        "Une ou plusieurs etapes restent a faire. Statut : Controle qualite etape X. Retour QC.",
        color=ORANGE,
        fill=WHITE,
        body_width=27,
    )
    box(
        c,
        8.0 * cm,
        y2,
        5.1 * cm,
        2.35 * cm,
        "Non conforme",
        "KO bloquant. Statut : Non conforme. Produit bloque tant qu'il n'est pas repris.",
        color=RED,
        fill=RED_LIGHT,
        body_width=27,
    )
    box(
        c,
        20.0 * cm,
        y2,
        5.55 * cm,
        2.35 * cm,
        "QC OK",
        "Tous les controles obligatoires sont OK. Le produit passe en Fiche fin fabrication.",
        color=GREEN,
        fill=GREEN_LIGHT,
        body_width=29,
    )
    box(
        c,
        27.0 * cm,
        y2,
        6.35 * cm,
        2.35 * cm,
        "Journalisation",
        "Chaque action cree un log produit : creation, affectation, controle, statut, bundle, expedition.",
        color=NAVY,
        fill=WHITE,
        body_width=34,
    )
    box(
        c,
        34.0 * cm,
        y2,
        6.7 * cm,
        2.35 * cm,
        "Erreurs applicatives",
        "Exceptions capturees avec request_id, source, utilisateur/IP, traceback redacte et page /admin/bugs.",
        color=RED,
        fill=WHITE,
        body_width=36,
    )

    arrow(c, qc_x + 0.35 * cm, y2 + 1.22 * cm, 7.15 * cm, y2 + 1.22 * cm, color=ORANGE)
    arrow(c, qc_x + 0.35 * cm, y2 + 0.85 * cm, 13.1 * cm, y2 + 0.85 * cm, color=RED)
    arrow(c, qc_x + 4.10 * cm, y2 + 1.22 * cm, 20.0 * cm, y2 + 1.22 * cm, color=GREEN)

    # Production / stock row
    y3 = lane_y + 1.65 * cm
    prod_steps = [
        ("Fiche fin fabrication", "Saisie par lot ou individuelle. Date fabrication et OF obligatoires.", GREEN, "5"),
        ("Champs production", "Champs fixes/classes routes vers Fin de production sont remplis ici.", GREEN, "6"),
        ("Fin de fabrication", "Validation possible uniquement si QC OK. Statut : Fin de fabrication.", GREEN, "7"),
        ("Entree stock", "Controle : fiche complete + statut finalise. Emplacement passe a Stock.", NAVY, "8"),
    ]
    prod_centers: list[tuple[float, float]] = []
    x3 = 5.05 * cm
    for i, (title, body, color, num) in enumerate(prod_steps):
        x = x3 + i * (bw + gap)
        box(c, x, y3, bw, bh, title, body, color=color, body_width=24, number=num)
        prod_centers.append((x + bw / 2, y3 + bh / 2))
        if i:
            arrow(c, x - gap + 0.13 * cm, y3 + bh / 2, x - 0.10 * cm, y3 + bh / 2, color=GREEN if i < 3 else NAVY)
    connector(c, [(22.8 * cm, y2), (22.8 * cm, y3 + bh + 0.1 * cm), (x3, y3 + bh + 0.1 * cm), (x3, y3 + bh / 2)], color=GREEN)

    mini_card(
        c,
        27.0 * cm,
        y3,
        6.2 * cm,
        bh,
        "Regle de stock",
        [
            "Le vrai stock = Emplacement Stock",
            "Le statut reste Fin de fabrication",
            "Impossible avant fiche complete",
        ],
        color=NAVY,
    )
    mini_card(
        c,
        33.8 * cm,
        y3,
        6.9 * cm,
        bh,
        "Personnalisation v1.19.3",
        [
            "Client, Emplacement, Date, OF routables",
            "Menus deroulants + saisie libre",
            "Client par lot ou par ligne",
        ],
        color=GOLD,
    )

    # Logistics / public / mobile row
    y4 = 1.75 * cm
    log_steps = [
        ("Logistique", "Liste des produits avec Emplacement Stock. Saisie champs logistiques.", NAVY, "9"),
        ("Client obligatoire", "Avant bundle ou expedition, chaque produit selectionne doit avoir un client.", GOLD, "10"),
        ("Choix action", "Creer un bundle ou expedier sans bundle.", PURPLE, "11"),
        ("Bundle BDL", "Numero BDLxxxxxx, QR public, etiquette J8165 et fiche bundle.", BLUE, "12"),
        ("Expedition", "Sortie de stock : Emplacement passe de Stock a Expedie.", RED, "13"),
    ]
    x4 = 1.35 * cm
    for i, (title, body, color, num) in enumerate(log_steps):
        x = x4 + i * (bw + gap)
        box(c, x, y4, bw, 2.28 * cm, title, body, color=color, body_width=24, number=num)
        if i:
            arrow(c, x - gap + 0.13 * cm, y4 + 1.14 * cm, x - 0.10 * cm, y4 + 1.14 * cm, color=NAVY)

    connector(c, [(prod_centers[-1][0], y3), (prod_centers[-1][0], 5.20 * cm), (x4 + 0.2 * cm, 5.20 * cm), (x4 + 0.2 * cm, y4 + 2.28 * cm)], color=NAVY)

    mini_card(
        c,
        27.15 * cm,
        y4 + 1.18 * cm,
        6.25 * cm,
        2.35 * cm,
        "Application mobile",
        [
            "Scan atelier / QC / logistique",
            "Scan logistique refuse hors Stock",
            "Lot : bundle ou expedition",
        ],
        color=CYAN,
    )
    mini_card(
        c,
        34.0 * cm,
        y4 + 1.18 * cm,
        6.65 * cm,
        2.35 * cm,
        "Public QR",
        [
            "Fiche produit publique",
            "Fiche bundle publique",
            "Colonnes et medias configurables",
        ],
        color=BLUE,
    )

    # Synthetic strip
    c.setFillColor(NAVY_DARK)
    c.roundRect(0.95 * cm, 0.42 * cm, PAGE_W - 1.9 * cm, 0.47 * cm, 10, fill=1, stroke=0)
    c.setFillColor(GOLD_LIGHT)
    c.setFont("Helvetica-Bold", 7.4)
    c.drawCentredString(
        PAGE_W / 2,
        0.57 * cm,
        "Synthese : Numero genere -> Non affecte -> Controle qualite -> Fiche fin fabrication -> Fin de fabrication -> Stock -> Bundle optionnel -> Expedie",
    )

    c.setFillColor(MUTED)
    c.setFont("Helvetica", 6.5)
    c.drawRightString(PAGE_W - 0.95 * cm, 0.18 * cm, OUTPUT.name)

    c.save()


if __name__ == "__main__":
    build()
