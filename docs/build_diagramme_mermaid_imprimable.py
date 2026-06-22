# -*- coding: utf-8 -*-
from __future__ import annotations

from math import atan2, cos, pi, sin
from pathlib import Path

from reportlab.lib.pagesizes import A3
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas


ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "Diagramme_fonctionnement_mermaid_imprimable_A3.pdf"

PAGE_W, PAGE_H = A3  # A3 portrait, better suited to the TD Mermaid flow.

RECT_H = 30
FONT = "Helvetica"
FONT_BOLD = "Helvetica-Bold"


def text_width(text: str, font_size: float, font: str = FONT) -> float:
    return pdfmetrics.stringWidth(text, font, font_size)


def wrap_text(text: str, max_width: float, font_size: float, font: str = FONT) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""

    for word in words:
        candidate = word if not current else f"{current} {word}"
        if text_width(candidate, font_size, font) <= max_width:
            current = candidate
            continue

        if current:
            lines.append(current)
        current = word

    if current:
        lines.append(current)

    return lines


def draw_centered_wrapped(
    c: canvas.Canvas,
    text: str,
    x: float,
    y: float,
    max_width: float,
    max_height: float,
    font_size: float = 8.5,
    font: str = FONT,
) -> None:
    size = font_size
    lines = wrap_text(text, max_width, size, font)
    while len(lines) * (size + 1.5) > max_height - 6 and size > 6.2:
        size -= 0.4
        lines = wrap_text(text, max_width, size, font)

    line_h = size + 1.5
    start_y = y + ((len(lines) - 1) * line_h) / 2 - size / 3
    c.setFillColor(colors.black)
    c.setFont(font, size)
    for index, line in enumerate(lines):
        c.drawCentredString(x, start_y - index * line_h, line)


def rect_bounds(node: dict[str, object]) -> tuple[float, float, float, float]:
    x = float(node["x"])
    y = float(node["y"])
    w = float(node["w"])
    h = float(node["h"])
    return x - w / 2, y - h / 2, x + w / 2, y + h / 2


def anchor(node: dict[str, object], side: str) -> tuple[float, float]:
    x = float(node["x"])
    y = float(node["y"])
    w = float(node["w"])
    h = float(node["h"])
    kind = str(node.get("kind", "rect"))

    if kind == "diamond":
        if side == "top":
            return x, y + h / 2
        if side == "bottom":
            return x, y - h / 2
        if side == "left":
            return x - w / 2, y
        if side == "right":
            return x + w / 2, y

    if side == "top":
        return x, y + h / 2
    if side == "bottom":
        return x, y - h / 2
    if side == "left":
        return x - w / 2, y
    if side == "right":
        return x + w / 2, y
    return x, y


def arrow_head(c: canvas.Canvas, start: tuple[float, float], end: tuple[float, float]) -> None:
    angle = atan2(end[1] - start[1], end[0] - start[0])
    length = 7
    spread = pi / 7
    p1 = (
        end[0] - length * cos(angle - spread),
        end[1] - length * sin(angle - spread),
    )
    p2 = (
        end[0] - length * cos(angle + spread),
        end[1] - length * sin(angle + spread),
    )
    c.line(end[0], end[1], p1[0], p1[1])
    c.line(end[0], end[1], p2[0], p2[1])


def draw_arrow(c: canvas.Canvas, points: list[tuple[float, float]]) -> None:
    c.setStrokeColor(colors.black)
    c.setLineWidth(0.85)
    for a, b in zip(points, points[1:]):
        c.line(a[0], a[1], b[0], b[1])
    if len(points) >= 2:
        arrow_head(c, points[-2], points[-1])


def draw_label(c: canvas.Canvas, text: str, x: float, y: float) -> None:
    c.setFont(FONT, 7.5)
    pad_x = 4
    pad_y = 2
    w = text_width(text, 7.5)
    c.setFillColor(colors.white)
    c.rect(x - w / 2 - pad_x, y - 5 - pad_y, w + 2 * pad_x, 10 + 2 * pad_y, stroke=0, fill=1)
    c.setFillColor(colors.black)
    c.drawCentredString(x, y - 3, text)


def draw_node(c: canvas.Canvas, node: dict[str, object]) -> None:
    x = float(node["x"])
    y = float(node["y"])
    w = float(node["w"])
    h = float(node["h"])
    text = str(node["text"])
    kind = str(node.get("kind", "rect"))

    c.setStrokeColor(colors.black)
    c.setFillColor(colors.white)
    c.setLineWidth(1.0)

    if kind == "diamond":
        pts = [(x, y + h / 2), (x + w / 2, y), (x, y - h / 2), (x - w / 2, y)]
        path = c.beginPath()
        path.moveTo(*pts[0])
        for px, py in pts[1:]:
            path.lineTo(px, py)
        path.close()
        c.drawPath(path, stroke=1, fill=1)
        draw_centered_wrapped(c, text, x, y, w * 0.62, h * 0.62, font_size=8.2, font=FONT_BOLD)
        return

    left, bottom, _, _ = rect_bounds(node)
    c.roundRect(left, bottom, w, h, 5, stroke=1, fill=1)
    draw_centered_wrapped(c, text, x, y, w - 12, h - 4, font_size=8.5, font=FONT)


def main() -> None:
    nodes: dict[str, dict[str, object]] = {
        "A": {"text": "Génération des numéros de série", "x": 420, "y": 1140, "w": 250, "h": RECT_H},
        "B": {"text": "Produit créé: Non affecte", "x": 420, "y": 1087, "w": 220, "h": RECT_H},
        "C": {"text": "Affectation produit / sous-ensemble", "x": 420, "y": 1034, "w": 270, "h": RECT_H},
        "D": {"text": "Statut: Controle qualite", "x": 420, "y": 981, "w": 220, "h": RECT_H},
        "E": {"text": "Contrôle qualité", "x": 420, "y": 928, "w": 190, "h": RECT_H},
        "F": {"text": "Résultat QC", "x": 420, "y": 850, "w": 150, "h": 70, "kind": "diamond"},
        "G": {"text": "Statut: Controle qualite etape X", "x": 160, "y": 760, "w": 220, "h": RECT_H},
        "H": {"text": "Statut: Non conforme", "x": 420, "y": 760, "w": 190, "h": RECT_H},
        "I": {"text": "Correction / reprise éventuelle", "x": 420, "y": 708, "w": 235, "h": RECT_H},
        "J": {"text": "Statut: Fiche fin fabrication", "x": 680, "y": 760, "w": 240, "h": RECT_H},
        "K": {"text": "Remplir fiche fin fabrication", "x": 680, "y": 708, "w": 240, "h": RECT_H},
        "L": {"text": "Date fabrication + ordre fabrication", "x": 680, "y": 656, "w": 250, "h": RECT_H},
        "M": {"text": "Champs personnalisés: Fin de production", "x": 680, "y": 604, "w": 250, "h": RECT_H},
        "N": {"text": "Statut: Fin de fabrication", "x": 680, "y": 552, "w": 225, "h": RECT_H},
        "O": {"text": "Entrée en stock", "x": 680, "y": 500, "w": 170, "h": RECT_H},
        "P": {"text": "Fiche complète et QC OK ?", "x": 680, "y": 425, "w": 190, "h": 75, "kind": "diamond"},
        "Q": {"text": "Emplacement: Stock", "x": 420, "y": 360, "w": 190, "h": RECT_H},
        "R": {"text": "Logistique", "x": 420, "y": 308, "w": 155, "h": RECT_H},
        "S": {"text": "Champs logistiques + client obligatoire", "x": 420, "y": 256, "w": 275, "h": RECT_H},
        "T": {"text": "Action logistique", "x": 420, "y": 195, "w": 150, "h": 70, "kind": "diamond"},
        "U": {"text": "Bundle BDLxxxxxx + QR + étiquette", "x": 680, "y": 130, "w": 250, "h": RECT_H},
        "V": {"text": "Expédition possible", "x": 420, "y": 130, "w": 190, "h": RECT_H},
        "W": {"text": "Emplacement: Expedie", "x": 420, "y": 78, "w": 205, "h": RECT_H},
        "X": {"text": "Produit sorti du stock", "x": 420, "y": 30, "w": 205, "h": RECT_H},
    }

    c = canvas.Canvas(str(OUTPUT), pagesize=A3)
    c.setTitle("Diagramme de fonctionnement produit")
    c.setAuthor("APSYS")

    c.setFillColor(colors.white)
    c.rect(0, 0, PAGE_W, PAGE_H, stroke=0, fill=1)
    c.setFillColor(colors.black)
    c.setFont(FONT_BOLD, 14)
    c.drawCentredString(PAGE_W / 2, 1172, "Diagramme de fonctionnement produit")
    c.setFont(FONT, 8)
    c.drawRightString(PAGE_W - 28, 18, "A3 portrait - noir et blanc")

    def connect(start: str, start_side: str, end: str, end_side: str, via: list[tuple[float, float]] | None = None) -> None:
        points = [anchor(nodes[start], start_side)]
        if via:
            points.extend(via)
        points.append(anchor(nodes[end], end_side))
        draw_arrow(c, points)

    for a, b in [("A", "B"), ("B", "C"), ("C", "D"), ("D", "E"), ("E", "F")]:
        connect(a, "bottom", b, "top")

    connect("F", "left", "G", "top", [(160, 850)])
    draw_label(c, "En attente", 235, 862)
    connect("G", "top", "E", "left", [(54, 775), (54, 928)])

    connect("F", "bottom", "H", "top")
    draw_label(c, "KO bloquant", 420, 797)
    connect("H", "bottom", "I", "top")

    connect("F", "right", "J", "top", [(680, 850)])
    draw_label(c, "OK", 560, 862)

    for a, b in [("J", "K"), ("K", "L"), ("L", "M"), ("M", "N"), ("N", "O"), ("O", "P")]:
        connect(a, "bottom", b, "top")

    connect("P", "left", "J", "left", [(540, 425), (540, 760)])
    draw_label(c, "Non", 525, 590)
    connect("P", "bottom", "Q", "top", [(680, 388), (420, 388)])
    draw_label(c, "Oui", 548, 400)

    for a, b in [("Q", "R"), ("R", "S"), ("S", "T")]:
        connect(a, "bottom", b, "top")

    connect("T", "right", "U", "top", [(680, 195)])
    draw_label(c, "Créer bundle", 574, 207)
    connect("U", "left", "V", "right")

    connect("T", "bottom", "V", "top")
    draw_label(c, "Expédier sans bundle", 347, 161)

    for a, b in [("V", "W"), ("W", "X")]:
        connect(a, "bottom", b, "top")

    for key in nodes:
        draw_node(c, nodes[key])

    c.showPage()
    c.save()
    print(OUTPUT)


if __name__ == "__main__":
    main()
