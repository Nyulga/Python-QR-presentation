"""Genere un PDF A3 noir et blanc avec le diagramme de fonctionnement produit."""

from __future__ import annotations

from pathlib import Path
from textwrap import wrap

from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "Diagramme_fonctionnement_simple_A3.pdf"

PAGE_W, PAGE_H = landscape(A3)


def draw_wrapped(
    c: canvas.Canvas,
    text: str,
    x: float,
    y: float,
    width_chars: int,
    *,
    size: float = 9,
    leading: float = 11,
    bold: bool = False,
) -> None:
    c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    c.setFillColor(colors.black)
    lines: list[str] = []
    for raw in str(text).split("\n"):
        lines.extend(wrap(raw, width=width_chars) or [""])
    start_y = y + ((len(lines) - 1) * leading / 2)
    for index, line in enumerate(lines):
        c.drawCentredString(x, start_y - index * leading, line)


def box(
    c: canvas.Canvas,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    *,
    width_chars: int = 24,
    bold: bool = False,
) -> tuple[float, float, float, float]:
    c.setStrokeColor(colors.black)
    c.setFillColor(colors.white)
    c.setLineWidth(1)
    c.roundRect(x, y, w, h, 5, fill=1, stroke=1)
    draw_wrapped(c, text, x + w / 2, y + h / 2, width_chars, bold=bold)
    return (x, y, w, h)


def diamond(
    c: canvas.Canvas,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    *,
    width_chars: int = 18,
) -> tuple[float, float, float, float]:
    path = c.beginPath()
    path.moveTo(x + w / 2, y + h)
    path.lineTo(x + w, y + h / 2)
    path.lineTo(x + w / 2, y)
    path.lineTo(x, y + h / 2)
    path.close()
    c.setStrokeColor(colors.black)
    c.setFillColor(colors.white)
    c.setLineWidth(1)
    c.drawPath(path, fill=1, stroke=1)
    draw_wrapped(c, text, x + w / 2, y + h / 2, width_chars, bold=True)
    return (x, y, w, h)


def arrow(c: canvas.Canvas, x1: float, y1: float, x2: float, y2: float) -> None:
    c.setStrokeColor(colors.black)
    c.setFillColor(colors.black)
    c.setLineWidth(1)
    c.line(x1, y1, x2, y2)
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


def poly_arrow(c: canvas.Canvas, points: list[tuple[float, float]]) -> None:
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        c.setStrokeColor(colors.black)
        c.setLineWidth(1)
        c.line(x1, y1, x2, y2)
    x1, y1 = points[-2]
    x2, y2 = points[-1]
    dx = x2 - x1
    dy = y2 - y1
    c.setFillColor(colors.black)
    if abs(dx) >= abs(dy):
        sign = 1 if dx >= 0 else -1
        c.line(x2, y2, x2 - sign * 6, y2 + 4)
        c.line(x2, y2, x2 - sign * 6, y2 - 4)
    else:
        sign = 1 if dy >= 0 else -1
        c.line(x2, y2, x2 - 4, y2 - sign * 6)
        c.line(x2, y2, x2 + 4, y2 - sign * 6)


def label(c: canvas.Canvas, text: str, x: float, y: float) -> None:
    c.setFont("Helvetica", 8)
    c.setFillColor(colors.black)
    c.drawCentredString(x, y, text)


def center(shape: tuple[float, float, float, float]) -> tuple[float, float]:
    x, y, w, h = shape
    return x + w / 2, y + h / 2


def build() -> None:
    c = canvas.Canvas(str(OUTPUT), pagesize=landscape(A3))
    c.setTitle("Diagramme de fonctionnement simple")

    c.setFillColor(colors.white)
    c.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)

    c.setFont("Helvetica-Bold", 18)
    c.setFillColor(colors.black)
    c.drawCentredString(PAGE_W / 2, PAGE_H - 1.45 * cm, "Diagramme de fonctionnement produit")
    c.setFont("Helvetica", 10)
    c.drawCentredString(PAGE_W / 2, PAGE_H - 1.95 * cm, "Version v1.19.3 - flux synthetique de la creation a l'expedition")

    w = 4.75 * cm
    h = 1.55 * cm
    gap = 0.45 * cm
    top_y = PAGE_H - 4.15 * cm
    x0 = 1.15 * cm

    a = box(c, x0, top_y, w, h, "Generation des numeros de serie", bold=True)
    b = box(c, x0 + (w + gap), top_y, w, h, "Produit cree:\nNon affecte")
    c1 = box(c, x0 + 2 * (w + gap), top_y, w, h, "Affectation produit /\nsous-ensemble")
    d = box(c, x0 + 3 * (w + gap), top_y, w, h, "Statut:\nControle qualite")
    e = box(c, x0 + 4 * (w + gap), top_y, w, h, "Controle qualite")
    f = diamond(c, x0 + 5 * (w + gap) + 0.15 * cm, top_y - 0.12 * cm, 4.15 * cm, 1.80 * cm, "Resultat QC ?")

    for left, right in [(a, b), (b, c1), (c1, d), (d, e)]:
        lx, ly, lw, lh = left
        rx, ry, _, rh = right
        arrow(c, lx + lw, ly + lh / 2, rx, ry + rh / 2)
    ex, ey, ew, eh = e
    fx, fy, _, fh = f
    arrow(c, ex + ew, ey + eh / 2, fx, fy + fh / 2)

    # Branches QC
    branch_y = top_y - 3.25 * cm
    g = box(c, 3.2 * cm, branch_y, 5.25 * cm, h, "Statut:\nControle qualite etape X")
    hko = box(c, 13.1 * cm, branch_y, 4.75 * cm, h, "Statut:\nNon conforme")
    i = box(c, 18.5 * cm, branch_y, 4.95 * cm, h, "Correction / reprise\neventuelle")
    j = box(c, 27.2 * cm, branch_y, 5.25 * cm, h, "Statut:\nFiche fin fabrication")

    fc = center(f)
    label(c, "En attente", 7.0 * cm, branch_y + h + 0.25 * cm)
    poly_arrow(c, [(fc[0], fy), (fc[0], branch_y + h + 0.35 * cm), (5.8 * cm, branch_y + h + 0.35 * cm), (5.8 * cm, branch_y + h)])
    gx, gy, gw, gh = g
    poly_arrow(c, [(gx + gw / 2, gy), (gx + gw / 2, gy - 0.55 * cm), (ex + ew / 2, gy - 0.55 * cm), (ex + ew / 2, ey)])

    label(c, "KO bloquant", 15.45 * cm, branch_y + h + 0.25 * cm)
    poly_arrow(c, [(fc[0], fy), (fc[0], branch_y + h + 0.72 * cm), (15.5 * cm, branch_y + h + 0.72 * cm), (15.5 * cm, branch_y + h)])
    hx, hy, hw, hh = hko
    ix, iy, _, ih = i
    arrow(c, hx + hw, hy + hh / 2, ix, iy + ih / 2)

    label(c, "OK", 29.85 * cm, branch_y + h + 0.25 * cm)
    poly_arrow(c, [(fx + 4.15 * cm, fy + fh / 2), (29.85 * cm, fy + fh / 2), (29.85 * cm, branch_y + h)])

    # Fin fabrication
    mid_y = branch_y - 3.10 * cm
    k = box(c, 2.0 * cm, mid_y, w, h, "Remplir fiche\nfin fabrication")
    l = box(c, 7.4 * cm, mid_y, w, h, "Date fabrication +\nordre fabrication")
    m = box(c, 12.8 * cm, mid_y, w, h, "Champs personnalises:\nFin de production")
    n = box(c, 18.2 * cm, mid_y, w, h, "Statut:\nFin de fabrication")
    o = box(c, 23.6 * cm, mid_y, w, h, "Entree en stock")
    p = diamond(c, 29.2 * cm, mid_y - 0.15 * cm, 4.75 * cm, 1.90 * cm, "Fiche complete\net QC OK ?")

    jx, jy, jw, _ = j
    poly_arrow(c, [(jx + jw / 2, jy), (jx + jw / 2, mid_y + h + 0.35 * cm), (2.0 * cm, mid_y + h + 0.35 * cm), (2.0 * cm, mid_y + h / 2)])
    for left, right in [(k, l), (l, m), (m, n), (n, o)]:
        lx, ly, lw, lh = left
        rx, ry, _, rh = right
        arrow(c, lx + lw, ly + lh / 2, rx, ry + rh / 2)
    ox, oy, ow, oh = o
    px, py, _, ph = p
    arrow(c, ox + ow, oy + oh / 2, px, py + ph / 2)

    # Retour fiche incomplete
    label(c, "Non", 35.1 * cm, mid_y + h + 0.22 * cm)
    poly_arrow(c, [(px + 4.75 * cm, py + ph / 2), (36.9 * cm, py + ph / 2), (36.9 * cm, branch_y + h + 0.30 * cm), (jx + jw, branch_y + h + 0.30 * cm), (jx + jw, branch_y + h / 2)])

    # Logistique
    bottom_y = mid_y - 3.20 * cm
    q = box(c, 4.4 * cm, bottom_y, w, h, "Emplacement:\nStock")
    r = box(c, 9.8 * cm, bottom_y, w, h, "Logistique")
    s = box(c, 15.2 * cm, bottom_y, w, h, "Champs logistiques +\nclient obligatoire")
    t = diamond(c, 20.8 * cm, bottom_y - 0.15 * cm, 4.75 * cm, 1.90 * cm, "Action\nlogistique")
    u = box(c, 26.4 * cm, bottom_y + 1.25 * cm, w, h, "Creer bundle:\nBDLxxxxxx")
    v = box(c, 26.4 * cm, bottom_y - 1.10 * cm, w, h, "Expedier\nsans bundle")
    wexp = box(c, 32.0 * cm, bottom_y, w, h, "Emplacement:\nExpedie")
    x = box(c, 36.9 * cm, bottom_y, 3.55 * cm, h, "Produit sorti\ndu stock", width_chars=18)

    label(c, "Oui", 31.65 * cm, mid_y - 0.45 * cm)
    poly_arrow(c, [(px + 2.38 * cm, py), (px + 2.38 * cm, bottom_y + h + 0.45 * cm), (4.4 * cm, bottom_y + h + 0.45 * cm), (4.4 * cm, bottom_y + h / 2)])
    for left, right in [(q, r), (r, s)]:
        lx, ly, lw, lh = left
        rx, ry, _, rh = right
        arrow(c, lx + lw, ly + lh / 2, rx, ry + rh / 2)
    sx, sy, sw, sh = s
    tx, ty, _, th = t
    arrow(c, sx + sw, sy + sh / 2, tx, ty + th / 2)

    label(c, "Bundle", 25.9 * cm, bottom_y + 2.1 * cm)
    poly_arrow(c, [(tx + 4.75 * cm, ty + th * 0.72), (26.4 * cm, bottom_y + 2.02 * cm)])
    label(c, "Expedition directe", 25.95 * cm, bottom_y - 0.55 * cm)
    poly_arrow(c, [(tx + 4.75 * cm, ty + th * 0.28), (26.4 * cm, bottom_y - 0.33 * cm)])

    ux, uy, uw, uh = u
    vx, vy, vw, vh = v
    wx, wy, ww, wh = wexp
    poly_arrow(c, [(ux + uw, uy + uh / 2), (31.35 * cm, uy + uh / 2), (31.35 * cm, wy + wh / 2), (wx, wy + wh / 2)])
    poly_arrow(c, [(vx + vw, vy + vh / 2), (31.35 * cm, vy + vh / 2), (31.35 * cm, wy + wh / 2), (wx, wy + wh / 2)])
    xx, xy, _, xh = x
    arrow(c, wx + ww, wy + wh / 2, xx, xy + xh / 2)

    c.setFont("Helvetica", 8)
    c.drawCentredString(PAGE_W / 2, 0.75 * cm, "Resume : Numero genere -> Non affecte -> Controle qualite -> Fiche fin fabrication -> Fin de fabrication -> Stock -> Bundle optionnel -> Expedie")

    c.save()


if __name__ == "__main__":
    build()
