"""Genere un PDF A3 paysage du fonctionnement Innled QR v1.19.3."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from textwrap import wrap

from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "Diagramme_fonctionnement_Innled_QR_v1.19.3_A3.pdf"

PAGE_W, PAGE_H = landscape(A3)

NAVY = colors.HexColor("#061B34")
NAVY_2 = colors.HexColor("#0E355E")
GOLD = colors.HexColor("#C59A4A")
CREAM = colors.HexColor("#FBF8F1")
PANEL = colors.HexColor("#FFFFFF")
TEXT = colors.HexColor("#071B3B")
MUTED = colors.HexColor("#536276")
LINE = colors.HexColor("#D8CCB9")
GREEN = colors.HexColor("#1B8F5A")
ORANGE = colors.HexColor("#E18A13")
RED = colors.HexColor("#C83D3D")
BLUE = colors.HexColor("#1267D8")
PURPLE = colors.HexColor("#7254E8")


def draw_wrapped(
    c: canvas.Canvas,
    text: str,
    x: float,
    y: float,
    max_width_chars: int,
    *,
    font: str = "Helvetica",
    size: int = 8,
    leading: float = 10,
    color=TEXT,
    align: str = "left",
) -> float:
    c.setFont(font, size)
    c.setFillColor(color)
    lines: list[str] = []
    for raw_line in str(text).split("\n"):
        lines.extend(wrap(raw_line, width=max_width_chars) or [""])
    for line in lines:
        if align == "center":
            c.drawCentredString(x, y, line)
        else:
            c.drawString(x, y, line)
        y -= leading
    return y


def rounded_box(
    c: canvas.Canvas,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    body: str,
    *,
    color=BLUE,
    title_size: int = 9,
    body_size: int = 7,
    width_chars: int = 22,
) -> None:
    c.setFillColor(PANEL)
    c.setStrokeColor(LINE)
    c.setLineWidth(1)
    c.roundRect(x, y, w, h, 8, fill=1, stroke=1)
    c.setFillColor(color)
    c.roundRect(x, y + h - 0.42 * cm, w, 0.42 * cm, 8, fill=1, stroke=0)
    c.setFillColor(color)
    c.rect(x, y + h - 0.22 * cm, w, 0.22 * cm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", title_size)
    c.drawCentredString(x + w / 2, y + h - 0.30 * cm, title)
    draw_wrapped(
        c,
        body,
        x + 0.18 * cm,
        y + h - 0.72 * cm,
        width_chars,
        font="Helvetica",
        size=body_size,
        leading=body_size + 2,
        color=MUTED,
    )


def arrow(c: canvas.Canvas, x1: float, y1: float, x2: float, y2: float, *, color=NAVY_2) -> None:
    c.setStrokeColor(color)
    c.setFillColor(color)
    c.setLineWidth(1.4)
    c.line(x1, y1, x2, y2)
    head = 5
    c.line(x2, y2, x2 - head, y2 + head / 2)
    c.line(x2, y2, x2 - head, y2 - head / 2)


def decision(c: canvas.Canvas, x: float, y: float, w: float, h: float, title: str, body: str, *, color=ORANGE) -> None:
    points = [
        x + w / 2,
        y + h,
        x + w,
        y + h / 2,
        x + w / 2,
        y,
        x,
        y + h / 2,
    ]
    path = c.beginPath()
    path.moveTo(points[0], points[1])
    for px, py in zip(points[2::2], points[3::2]):
        path.lineTo(px, py)
    path.close()
    c.setFillColor(colors.white)
    c.setStrokeColor(color)
    c.setLineWidth(2)
    c.drawPath(path, fill=1, stroke=1)
    c.setFont("Helvetica-Bold", 8.5)
    c.setFillColor(TEXT)
    c.drawCentredString(x + w / 2, y + h * 0.57, title)
    draw_wrapped(
        c,
        body,
        x + w / 2,
        y + h * 0.38,
        18,
        font="Helvetica",
        size=6.7,
        leading=8,
        color=MUTED,
        align="center",
    )


def tag(c: canvas.Canvas, x: float, y: float, text: str, *, color=GOLD) -> None:
    c.setFillColor(color)
    c.roundRect(x, y, 4.2 * cm, 0.42 * cm, 10, fill=1, stroke=0)
    c.setFont("Helvetica-Bold", 7.8)
    c.setFillColor(colors.white)
    c.drawCentredString(x + 2.1 * cm, y + 0.14 * cm, text)


def section_title(c: canvas.Canvas, x: float, y: float, text: str) -> None:
    c.setFillColor(NAVY)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(x, y, text)
    c.setStrokeColor(GOLD)
    c.setLineWidth(2)
    c.line(x, y - 0.11 * cm, x + 4.5 * cm, y - 0.11 * cm)


def bullet_list(c: canvas.Canvas, x: float, y: float, items: list[str], *, width_chars: int = 78) -> float:
    c.setFont("Helvetica", 8)
    for item in items:
        c.setFillColor(GOLD)
        c.circle(x, y + 2, 2.2, fill=1, stroke=0)
        y = draw_wrapped(c, item, x + 0.18 * cm, y, width_chars, size=8, leading=10, color=TEXT)
        y -= 0.08 * cm
    return y


def build() -> None:
    c = canvas.Canvas(str(OUTPUT), pagesize=landscape(A3))

    c.setFillColor(CREAM)
    c.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)

    # Header
    c.setFillColor(NAVY)
    c.roundRect(1.0 * cm, PAGE_H - 2.55 * cm, PAGE_W - 2.0 * cm, 1.65 * cm, 16, fill=1, stroke=0)
    c.setFillColor(GOLD)
    c.rect(1.0 * cm, PAGE_H - 2.55 * cm, 0.20 * cm, 1.65 * cm, fill=1, stroke=0)
    c.setFont("Helvetica-Bold", 22)
    c.setFillColor(colors.white)
    c.drawString(1.55 * cm, PAGE_H - 1.55 * cm, "Diagramme de fonctionnement - Innled QR")
    c.setFont("Helvetica", 10)
    c.setFillColor(colors.HexColor("#EAD7A4"))
    c.drawString(
        1.58 * cm,
        PAGE_H - 2.10 * cm,
        f"Version analysee : v1.19.3 | Format A3 paysage | Genere le {date.today().isoformat()}",
    )
    tag(c, PAGE_W - 5.7 * cm, PAGE_H - 1.78 * cm, "Python + Mobile + Public", color=GOLD)

    # Main flow
    section_title(c, 1.15 * cm, PAGE_H - 3.28 * cm, "Flux metier produit")
    y_main = PAGE_H - 6.25 * cm
    h = 2.18 * cm
    w = 4.45 * cm
    gap = 0.43 * cm
    x0 = 1.15 * cm
    steps = [
        ("Serie", "Generation d'une plage de numeros. Etat initial : Non affecte.", BLUE),
        ("Affectation", "Produit + sous-ensemble. Passage en Controle qualite.", PURPLE),
        ("Qualite", "Controles par etapes : en attente, OK ou Non conforme.", ORANGE),
        ("Fin fab", "Date fabrication + ordre de fabrication + champs production.", GREEN),
        ("Stock", "Entree autorisee seulement si QC OK et fiche complete.", NAVY_2),
        ("Logistique", "Client obligatoire + champs logistiques avant action.", GOLD),
        ("Sortie", "Bundle optionnel puis expedition : emplacement Expedie.", RED),
    ]
    centers = []
    for idx, (title, body, color) in enumerate(steps):
        x = x0 + idx * (w + gap)
        rounded_box(c, x, y_main, w, h, title, body, color=color, width_chars=21)
        centers.append((x + w / 2, y_main + h / 2))
        if idx:
            prev_x = x0 + (idx - 1) * (w + gap) + w
            arrow(c, prev_x + 0.06 * cm, y_main + h / 2, x - 0.06 * cm, y_main + h / 2)

    # Decision branches around quality
    d_x = x0 + 2 * (w + gap) + 0.36 * cm
    d_y = y_main - 2.0 * cm
    decision(c, d_x, d_y, 3.75 * cm, 1.45 * cm, "Resultat QC", "OK / KO / attente", color=ORANGE)
    arrow(c, centers[2][0], y_main, d_x + 1.85 * cm, d_y + 1.45 * cm)
    rounded_box(
        c,
        d_x - 4.35 * cm,
        d_y - 0.22 * cm,
        3.7 * cm,
        1.35 * cm,
        "KO",
        "Statut Non conforme. Reprise ou analyse.",
        color=RED,
        title_size=8,
        body_size=6.5,
        width_chars=18,
    )
    rounded_box(
        c,
        d_x + 4.55 * cm,
        d_y - 0.22 * cm,
        4.35 * cm,
        1.35 * cm,
        "OK",
        "Statut Fiche fin fabrication avant stock.",
        color=GREEN,
        title_size=8,
        body_size=6.5,
        width_chars=22,
    )
    c.setStrokeColor(ORANGE)
    c.setLineWidth(1.1)
    arrow(c, d_x, d_y + 0.72 * cm, d_x - 0.65 * cm, d_y + 0.72 * cm, color=RED)
    arrow(c, d_x + 3.75 * cm, d_y + 0.72 * cm, d_x + 4.55 * cm, d_y + 0.72 * cm, color=GREEN)

    # State strip
    y_strip = y_main - 4.0 * cm
    c.setFillColor(NAVY)
    c.roundRect(1.15 * cm, y_strip, PAGE_W - 2.3 * cm, 1.15 * cm, 10, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(1.55 * cm, y_strip + 0.72 * cm, "Etats principaux")
    c.setFont("Helvetica", 8.2)
    c.setFillColor(colors.HexColor("#EAD7A4"))
    c.drawString(
        5.2 * cm,
        y_strip + 0.72 * cm,
        "Non affecte -> Controle qualite -> Fiche fin fabrication -> Fin de fabrication -> Emplacement Stock -> Emplacement Expedie",
    )
    c.setFillColor(colors.white)
    c.drawString(
        5.2 * cm,
        y_strip + 0.31 * cm,
        "Regle cle v1.19.3 : le client est obligatoire avant creation de bundle ou expedition.",
    )

    # Lower panels
    left_x = 1.15 * cm
    mid_x = 14.45 * cm
    right_x = 27.1 * cm
    panel_y = 2.55 * cm
    panel_h = 8.35 * cm
    panel_w = 12.35 * cm

    for x, title in [
        (left_x, "Personnalisation"),
        (mid_x, "Architecture"),
        (right_x, "Mobile / Public"),
    ]:
        c.setFillColor(PANEL)
        c.setStrokeColor(LINE)
        c.roundRect(x, panel_y, panel_w, panel_h, 10, fill=1, stroke=1)
        c.setFillColor(NAVY)
        c.roundRect(x, panel_y + panel_h - 0.85 * cm, panel_w, 0.85 * cm, 10, fill=1, stroke=0)
        c.rect(x, panel_y + panel_h - 0.45 * cm, panel_w, 0.45 * cm, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 10)
        c.drawString(x + 0.45 * cm, panel_y + panel_h - 0.54 * cm, title)

    bullet_list(
        c,
        left_x + 0.45 * cm,
        panel_y + panel_h - 1.35 * cm,
        [
            "Champs fixes routables : fiche generale, fin de production ou logistique.",
            "Classes/champs personnalises avec entry_stage identique.",
            "Tableaux, modules et colonnes personnalisables selon les droits utilisateur.",
            "Operateur : peut masquer/redimensionner ; libelles reserves admin/superadmin.",
            "Apercu live sur fiches interne, publique et bundle.",
        ],
        width_chars=57,
    )

    bullet_list(
        c,
        mid_x + 0.45 * cm,
        panel_y + panel_h - 1.35 * cm,
        [
            "FastAPI intranet : routes HTML + API mobile sous /api.",
            "MariaDB metier : produits, QC, bundles, logs, users, reglages.",
            "Service public separe : fiches QR produit et bundle miroir.",
            "Docker NAS : apsys-qr-app, apsys-qr-db, apsys-qr-public.",
            "Directus reste isole et optionnel : aucun impact runtime metier.",
            "Journalisation : request_id, logs, page bugs superadmin.",
        ],
        width_chars=58,
    )

    bullet_list(
        c,
        right_x + 0.45 * cm,
        panel_y + panel_h - 1.35 * cm,
        [
            "Scan atelier : creation / affectation / controles selon role.",
            "Scan logistique : accepte seulement statut Fin de fabrication ou Stock avec emplacement Stock.",
            "Lot logistique : choix creer bundle ou expedier sans bundle.",
            "Bundle BDLxxxxxx : fiche interne, QR public et etiquette J8165.",
            "Fiche publique produit : QR numero de serie, champs/medias configurables.",
        ],
        width_chars=57,
    )

    # Footer
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 7.5)
    c.drawString(1.15 * cm, 1.15 * cm, "Document interne - Synthese fonctionnelle v1.19.3")
    c.drawRightString(PAGE_W - 1.15 * cm, 1.15 * cm, str(OUTPUT.name))

    c.save()


if __name__ == "__main__":
    build()
