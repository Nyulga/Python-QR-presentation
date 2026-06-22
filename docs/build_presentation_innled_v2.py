from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Flowable,
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
ICONS = ROOT / "app" / "static" / "icons"
OUTPUT = DOCS / "Presentation_de_l_appli_python_Innled_v2.pdf"


NAVY = colors.HexColor("#061B34")
NAVY_2 = colors.HexColor("#082344")
BLUE = colors.HexColor("#1267D8")
GOLD = colors.HexColor("#C59A4A")
GOLD_LIGHT = colors.HexColor("#E1BE70")
CREAM = colors.HexColor("#F7F2E8")
CREAM_2 = colors.HexColor("#FBF8F1")
TEXT = colors.HexColor("#071B3B")
MUTED = colors.HexColor("#536276")
BORDER = colors.HexColor("#D9D0C0")
GREEN = colors.HexColor("#19A05F")
RED = colors.HexColor("#D71920")
ORANGE = colors.HexColor("#F28C00")
PURPLE = colors.HexColor("#7254E8")
CYAN = colors.HexColor("#26A7C8")


styles = getSampleStyleSheet()
styles.add(
    ParagraphStyle(
        name="InnledTitle",
        fontName="Helvetica-Bold",
        fontSize=28,
        leading=32,
        textColor=TEXT,
        spaceAfter=10,
    )
)
styles.add(
    ParagraphStyle(
        name="InnledSubTitle",
        fontName="Helvetica",
        fontSize=12,
        leading=17,
        textColor=MUTED,
        spaceAfter=14,
    )
)
styles.add(
    ParagraphStyle(
        name="SectionTitle",
        fontName="Helvetica-Bold",
        fontSize=19,
        leading=23,
        textColor=TEXT,
        spaceBefore=4,
        spaceAfter=10,
    )
)
styles.add(
    ParagraphStyle(
        name="CardTitle",
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=14,
        textColor=TEXT,
    )
)
styles.add(
    ParagraphStyle(
        name="Body",
        fontName="Helvetica",
        fontSize=9.2,
        leading=12.4,
        textColor=TEXT,
    )
)
styles.add(
    ParagraphStyle(
        name="Small",
        fontName="Helvetica",
        fontSize=8.1,
        leading=10.5,
        textColor=MUTED,
    )
)
styles.add(
    ParagraphStyle(
        name="Tiny",
        fontName="Helvetica",
        fontSize=6.8,
        leading=8.2,
        textColor=MUTED,
    )
)
styles.add(
    ParagraphStyle(
        name="CenterSmall",
        fontName="Helvetica",
        fontSize=8.0,
        leading=10,
        textColor=TEXT,
        alignment=TA_CENTER,
    )
)
styles.add(
    ParagraphStyle(
        name="Label",
        fontName="Helvetica-Bold",
        fontSize=7.7,
        leading=9.5,
        textColor=GOLD,
        uppercase=True,
        spaceAfter=4,
    )
)
styles.add(
    ParagraphStyle(
        name="CoverTableKey",
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=12,
        textColor=colors.white,
    )
)
styles.add(
    ParagraphStyle(
        name="CoverTableValue",
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#E9D6A8"),
    )
)


def p(text: str, style: str = "Body") -> Paragraph:
    return Paragraph(text, styles[style])


def page_header_footer(canvas, doc):
    if doc.page == 1:
        return
    width, height = landscape(A4)
    canvas.saveState()
    canvas.setStrokeColor(colors.Color(0.85, 0.80, 0.72))
    canvas.line(1.2 * cm, 1.05 * cm, width - 1.2 * cm, 1.05 * cm)
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(1.2 * cm, 0.62 * cm, "Innled QR - Presentation applicative Python / Android / SQL")
    canvas.drawRightString(width - 1.2 * cm, 0.62 * cm, f"Page {doc.page}")
    canvas.restoreState()


class BoxDiagram(Flowable):
    def __init__(self, width: float, height: float, boxes: list[dict], arrows: list[tuple[str, str, str]] | None = None):
        super().__init__()
        self.width = width
        self.height = height
        self.boxes = boxes
        self.arrows = arrows or []
        self._box_by_id = {box["id"]: box for box in boxes}

    def wrap(self, availWidth, availHeight):
        return self.width, self.height

    def draw(self):
        c = self.canv
        c.saveState()
        c.setLineWidth(1)
        for box in self.boxes:
            x, y, w, h = box["x"], box["y"], box["w"], box["h"]
            fill = box.get("fill", CREAM_2)
            stroke = box.get("stroke", BORDER)
            radius = box.get("radius", 10)
            c.setFillColor(fill)
            c.setStrokeColor(stroke)
            c.roundRect(x, y, w, h, radius, fill=1, stroke=1)
            title_color = box.get("title_color", TEXT)
            body_color = box.get("body_color", MUTED)
            c.setFillColor(title_color)
            c.setFont("Helvetica-Bold", box.get("title_size", 9))
            title = box.get("title", "")
            for i, line in enumerate(wrap_text(title, int(w / 4.8))[:2]):
                c.drawCentredString(x + w / 2, y + h - 16 - i * 10, line)
            c.setFillColor(body_color)
            c.setFont("Helvetica", box.get("body_size", 7.0))
            body_lines = box.get("body_lines")
            if body_lines is None:
                body_lines = wrap_text(box.get("body", ""), int(w / 5.0))
            base_y = y + h - 38
            for i, line in enumerate(body_lines[: max(0, int((h - 42) / 9))]):
                c.drawCentredString(x + w / 2, base_y - i * 9, line)
        for start_id, end_id, label in self.arrows:
            self._draw_arrow(c, self._box_by_id[start_id], self._box_by_id[end_id], label)
        c.restoreState()

    def _draw_arrow(self, c, a, b, label: str):
        ax, ay, aw, ah = a["x"], a["y"], a["w"], a["h"]
        bx, by, bw, bh = b["x"], b["y"], b["w"], b["h"]
        x1 = ax + aw
        y1 = ay + ah / 2
        x2 = bx
        y2 = by + bh / 2
        if bx < ax:
            x1 = ax
            x2 = bx + bw
        if abs((bx + bw / 2) - (ax + aw / 2)) < 25:
            x1 = ax + aw / 2
            y1 = ay
            x2 = bx + bw / 2
            y2 = by + bh
        c.setStrokeColor(colors.HexColor("#8A6424"))
        c.setFillColor(colors.HexColor("#8A6424"))
        c.setLineWidth(1.1)
        c.line(x1, y1, x2, y2)
        angle_right = x2 >= x1
        head = 5
        if abs(x2 - x1) > abs(y2 - y1):
            if angle_right:
                c.line(x2, y2, x2 - head, y2 + head / 2)
                c.line(x2, y2, x2 - head, y2 - head / 2)
            else:
                c.line(x2, y2, x2 + head, y2 + head / 2)
                c.line(x2, y2, x2 + head, y2 - head / 2)
        else:
            c.line(x2, y2, x2 - head / 2, y2 + head)
            c.line(x2, y2, x2 + head / 2, y2 + head)
        if label:
            c.setFont("Helvetica", 6.4)
            c.setFillColor(MUTED)
            c.drawCentredString((x1 + x2) / 2, (y1 + y2) / 2 + 4, label)


class Timeline(Flowable):
    def __init__(self, width: float, steps: list[tuple[str, str, colors.Color]], height: float = 86):
        super().__init__()
        self.width = width
        self.steps = steps
        self.height = height

    def wrap(self, availWidth, availHeight):
        return self.width, self.height

    def draw(self):
        c = self.canv
        c.saveState()
        n = len(self.steps)
        pad = 22
        usable = self.width - pad * 2
        gap = usable / max(1, n - 1)
        y = self.height - 26
        c.setStrokeColor(BORDER)
        c.setLineWidth(1.5)
        c.line(pad, y, self.width - pad, y)
        for i, (title, body, color) in enumerate(self.steps):
            x = pad + gap * i
            c.setFillColor(color)
            c.circle(x, y, 12, fill=1, stroke=0)
            c.setFillColor(colors.white)
            c.setFont("Helvetica-Bold", 8)
            c.drawCentredString(x, y - 3, str(i + 1))
            c.setFillColor(TEXT)
            c.setFont("Helvetica-Bold", 7.5)
            for j, line in enumerate(wrap_text(title, 18)[:2]):
                c.drawCentredString(x, y - 28 - j * 8, line)
            c.setFillColor(MUTED)
            c.setFont("Helvetica", 6.6)
            for j, line in enumerate(wrap_text(body, 21)[:3]):
                c.drawCentredString(x, y - 47 - j * 7, line)
        c.restoreState()


def wrap_text(text: str, max_chars: int) -> list[str]:
    words = str(text).split()
    lines: list[str] = []
    current = ""
    for word in words:
        if len(current) + len(word) + (1 if current else 0) <= max_chars:
            current = f"{current} {word}".strip()
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


def card(title: str, body: str, color=GOLD) -> Table:
    data = [[p(title, "CardTitle")], [p(body, "Small")]]
    t = Table(data, colWidths=[7.5 * cm])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.white),
                ("BOX", (0, 0), (-1, -1), 0.7, BORDER),
                ("LINEBEFORE", (0, 0), (0, -1), 4, color),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
            ]
        )
    )
    return t


def section(title: str, subtitle: str | None = None):
    items = [p(title, "SectionTitle")]
    if subtitle:
        items.append(p(subtitle, "InnledSubTitle"))
    return items


def simple_table(headers: list[str], rows: list[list[str]], widths: list[float]) -> Table:
    data = [[p(h, "CardTitle") for h in headers]]
    for row in rows:
        data.append([p(cell, "Small") for cell in row])
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F0E7D7")),
                ("TEXTCOLOR", (0, 0), (-1, 0), TEXT),
                ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#E4D9C7")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return t


def cover(story):
    logo = ICONS / "innled-logo-white.png"
    story.append(Spacer(1, 1.0 * cm))
    img = Image(str(logo), width=6.1 * cm, height=1.8 * cm)
    img.hAlign = "CENTER"
    story.append(img)
    story.append(Spacer(1, 1.1 * cm))
    title = Paragraph(
        "Presentation de l'application Python Innled",
        ParagraphStyle(
            "CoverTitle",
            fontName="Helvetica-Bold",
            fontSize=30,
            leading=36,
            textColor=colors.white,
            alignment=TA_CENTER,
        ),
    )
    subtitle = Paragraph(
        "Intranet qualite, application mobile Android, base SQL principale et miroir public QR",
        ParagraphStyle(
            "CoverSub",
            fontName="Helvetica",
            fontSize=13,
            leading=18,
            textColor=colors.HexColor("#E9D6A8"),
            alignment=TA_CENTER,
        ),
    )
    story.append(title)
    story.append(Spacer(1, 0.35 * cm))
    story.append(subtitle)
    story.append(Spacer(1, 1.1 * cm))
    t = Table(
        [
            [p("Version document", "CoverTableKey"), p("V2 - lisible et complete", "CoverTableValue")],
            [p("Projet", "CoverTableKey"), p("Innled QR / Controle qualite APSYS", "CoverTableValue")],
            [p("Environnement", "CoverTableKey"), p("NAS Synology + Docker + MariaDB + Android", "CoverTableValue")],
        ],
        colWidths=[4.2 * cm, 9.5 * cm],
    )
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.Color(1, 1, 1, alpha=0.06)),
                ("BOX", (0, 0), (-1, -1), 0.7, colors.Color(1, 1, 1, alpha=0.22)),
                ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.Color(1, 1, 1, alpha=0.18)),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.white),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(t)
    story.append(PageBreak())


def cover_background(canvas, doc):
    width, height = landscape(A4)
    canvas.saveState()
    canvas.setFillColor(NAVY)
    canvas.rect(0, 0, width, height, fill=1, stroke=0)
    canvas.setFillColor(NAVY_2)
    canvas.circle(width * 0.78, height * 0.42, 220, fill=1, stroke=0)
    canvas.setStrokeColor(GOLD)
    canvas.setLineWidth(2)
    canvas.arc(-80, -160, width + 160, height + 30, 20, 145)
    canvas.setFont("Helvetica", 9)
    canvas.setFillColor(colors.HexColor("#EAD7A4"))
    canvas.drawCentredString(width / 2, 1.35 * cm, "Document de presentation interne - donnees techniques simplifiees pour demonstration")
    canvas.restoreState()


def build_story() -> list:
    story: list = []
    cover(story)

    story += section(
        "1. Ce que fait la solution Innled QR",
        "L'application relie la fabrication, les scans terrain, les controles qualite, la tracabilite SQL et la fiche publique lue par QR code.",
    )
    cards = [
        card("Generation des numeros", "L'admin ou superadmin genere des numeros de serie. Ils sont crees en base comme numeros non affectes, sans etre automatiquement en stock.", ORANGE),
        card("Travail atelier", "L'operateur scanne un ou plusieurs QR codes avec l'application Android, verifie leur existence puis affecte les numeros a un produit et a un sous-ensemble.", BLUE),
        card("Controle qualite", "Le produit avance dans des etapes de controle parametrees par produit et sous-ensemble. Les controles bloquants empechent la validation finale.", GREEN),
        card("Miroir public", "Une base miroir copie seulement les champs autorises. Le site public ne lit que cette base et ne voit jamais la base principale.", PURPLE),
    ]
    story.append(Table([[cards[0], cards[1]], [cards[2], cards[3]]], colWidths=[13.0 * cm, 13.0 * cm], rowHeights=[3.0 * cm, 3.0 * cm]))
    story.append(Spacer(1, 0.35 * cm))
    story.append(
        simple_table(
            ["Element", "Role dans la solution", "Ce que cela permet d'expliquer"],
            [
                ["Site intranet Python", "Interface admin, production, QC, sync SQL, utilisateurs.", "C'est le poste de pilotage interne APSYS / Innled."],
                ["Application mobile", "Scan QR, affectation produit, controles qualite en atelier.", "Elle evite de remplir le site web depuis le poste de production."],
                ["Base principale", "Source de verite complete : serials, users, logs, QC, attributs.", "Elle contient les donnees internes sensibles."],
                ["Base miroir", "Copie limitee et configurable des champs publics.", "Elle protege l'intranet quand un client scanne un QR code."],
            ],
            [4.5 * cm, 10.3 * cm, 10.3 * cm],
        )
    )
    story.append(PageBreak())

    story += section(
        "2. Architecture generale et sens des flux",
        "Le schema est volontairement separe en zones : utilisateurs, application FastAPI, couches internes, bases SQL et publication publique.",
    )
    boxes = [
        {"id": "browser", "x": 18, "y": 236, "w": 92, "h": 55, "title": "Navigateur web", "body": "Admin / superadmin / operateur sur reseau intranet", "fill": colors.HexColor("#EAF2FF")},
        {"id": "mobile", "x": 18, "y": 148, "w": 92, "h": 55, "title": "App Android", "body": "Kotlin, scan QR, workflow atelier", "fill": colors.HexColor("#E7F7EF")},
        {"id": "proxy", "x": 18, "y": 60, "w": 92, "h": 55, "title": "Public Internet", "body": "Client final via QR code public", "fill": colors.HexColor("#FFF1DA")},
        {"id": "fastapi", "x": 158, "y": 218, "w": 146, "h": 82, "title": "FastAPI intranet", "body": "app.main:app, port 8000, Jinja2 HTML + JSON mobile", "fill": colors.HexColor("#F7F2E8"), "stroke": GOLD},
        {"id": "routes", "x": 158, "y": 126, "w": 146, "h": 70, "title": "Routes", "body": "web/routes : pages HTML api/routes : endpoints mobile JSON", "fill": colors.white},
        {"id": "domain", "x": 158, "y": 28, "w": 146, "h": 78, "title": "Domaine", "body": "repositories, services, models SQLAlchemy, SerialService, QC, mirror_sync", "fill": colors.HexColor("#F9FBFE")},
        {"id": "main_db", "x": 365, "y": 214, "w": 122, "h": 78, "title": "MariaDB principale", "body": "apsys_qr : donnees internes completes lecture/ecriture", "fill": colors.HexColor("#FFF4DB"), "stroke": ORANGE},
        {"id": "mirror_db", "x": 365, "y": 112, "w": 122, "h": 78, "title": "MariaDB miroir", "body": "apsys_qr_mirror : champs publics autorises", "fill": colors.HexColor("#E7F7EF"), "stroke": GREEN},
        {"id": "public", "x": 365, "y": 26, "w": 122, "h": 58, "title": "Mini-app publique", "body": "app.public_main, port 8081, lecture seule", "fill": colors.HexColor("#EAF2FF"), "stroke": BLUE},
        {"id": "internet", "x": 538, "y": 72, "w": 110, "h": 62, "title": "Fiche QR publique", "body": "/product?sn=... via reverse proxy HTTPS", "fill": colors.HexColor("#E7F7EF"), "stroke": GREEN},
    ]
    arrows = [
        ("browser", "fastapi", "HTML"),
        ("mobile", "routes", "JSON"),
        ("routes", "domain", "services"),
        ("domain", "main_db", "SQL RW"),
        ("main_db", "mirror_db", "sync 24h / manuel"),
        ("public", "mirror_db", "SQL RO"),
        ("proxy", "internet", "HTTPS"),
        ("internet", "public", "fiche"),
    ]
    story.append(BoxDiagram(24.6 * cm, 11.2 * cm, boxes, arrows))
    story.append(p("Legende : RW = lecture/ecriture, RO = lecture seule. Le public ne traverse jamais les routes d'administration et ne se connecte jamais a la base principale.", "Small"))
    story.append(PageBreak())

    story += section("3. Parcours produit complet", "Le produit suit un cycle lineaire. L'application mobile garde le lot en memoire pendant les etapes atelier.")
    story.append(
        Timeline(
            25.4 * cm,
            [
                ("Generation", "Creation de Serial_Number non affectes", ORANGE),
                ("Appose QR", "Etiquette posee sur le produit physique", GOLD),
                ("Scan lot", "Android ajoute les serials a la liste", BLUE),
                ("Verification", "L'app interroge /api/mobile/scan/check", CYAN),
                ("Affectation", "Produit + sous-ensemble choisis", GREEN),
                ("QC etape 1..N", "Controles par regle, bloquants ou non", PURPLE),
                ("Decision", "Stock si OK, non conforme si bloquant KO", RED),
                ("Miroir", "Champs publics copies pour QR client", GREEN),
            ],
            height=115,
        )
    )
    story.append(Spacer(1, 0.25 * cm))
    story.append(
        simple_table(
            ["Etape", "Cote application", "Cote base SQL", "Point important"],
            [
                ["Numero genere", "Page Generer ou API mobile", "Serial_Number.serial, statut non affecte", "Le numero existe avant le produit physique."],
                ["Produit renseigne", "Fiche produit web ou ecran affectation mobile", "product_family_id + sous_ensemble_id + champs fiche", "Produit = famille, sous-ensemble = element fabrique."],
                ["Controle qualite", "Page QC web ou ecran QC mobile", "controles_qualite + quality_control_rules", "Les etapes et controles sont parametrables."],
                ["Stock / non conforme", "Action apres QC complet", "statut et emplacement mis a jour", "Stock interdit tant que les controles requis ne sont pas finis."],
                ["Fiche publique", "QR externe", "mirror_public_product_sheets", "Seuls les champs coches sont publics."],
            ],
            [4.0 * cm, 6.3 * cm, 6.8 * cm, 8.1 * cm],
        )
    )
    story.append(PageBreak())

    story += section("4. Application Python : couches internes", "La logique est separee pour eviter des routes geantes : configuration, securite, routes, services, repositories et modeles.")
    boxes = [
        {"id": "main", "x": 230, "y": 260, "w": 158, "h": 42, "title": "app/main.py", "body": "Assemblage FastAPI, lifespan, middlewares, templates, routes", "fill": colors.HexColor("#EAF2FF"), "stroke": BLUE},
        {"id": "core", "x": 34, "y": 178, "w": 144, "h": 65, "title": "app/core", "body": "config, database, auth, security headers, sessions, CSRF, rate limit", "fill": CREAM_2, "stroke": GOLD},
        {"id": "web", "x": 230, "y": 178, "w": 144, "h": 65, "title": "app/web/routes", "body": "Pages HTML : admin, products, quality, serials, users, settings", "fill": colors.HexColor("#E7F7EF"), "stroke": GREEN},
        {"id": "api", "x": 426, "y": 178, "w": 144, "h": 65, "title": "app/api/routes", "body": "JSON mobile : login, scan, dashboard, quality, users, serials", "fill": colors.HexColor("#FDECEC"), "stroke": RED},
        {"id": "domain", "x": 132, "y": 82, "w": 180, "h": 70, "title": "app/domain", "body": "services metier, repositories, mirror_sync, public_mirror, constants", "fill": colors.white, "stroke": BORDER},
        {"id": "models", "x": 358, "y": 82, "w": 180, "h": 70, "title": "models SQLAlchemy", "body": "User, Serial_Number, ProductFamily, Category, QC, Rules, Logs, Settings", "fill": colors.white, "stroke": BORDER},
        {"id": "db", "x": 244, "y": 12, "w": 158, "h": 42, "title": "MariaDB", "body": "Requetes parametrees + pooling SQLAlchemy", "fill": colors.HexColor("#FFF4DB"), "stroke": ORANGE},
    ]
    arrows = [("main", "core", ""), ("main", "web", ""), ("main", "api", ""), ("web", "domain", ""), ("api", "domain", ""), ("domain", "models", ""), ("models", "db", "")]
    story.append(BoxDiagram(24.5 * cm, 10.8 * cm, boxes, arrows))
    story.append(
        simple_table(
            ["Responsabilite", "Pourquoi c'est utile"],
            [
                ["Repository", "Isole les requetes SQL et evite que les routes manipulent directement les tables."],
                ["Service layer", "Centralise les regles : generation, import, controles qualite, synchro miroir."],
                ["Configuration .env", "Permet de changer NAS, securite, SQL, URL publique sans modifier le code."],
                ["Auto-migration", "Au redemarrage, les colonnes/tables manquantes sont creees sans intervention manuelle."],
            ],
            [6.0 * cm, 19.0 * cm],
        )
    )
    story.append(PageBreak())

    story += section("5. Base SQL principale : tables metier", "La base principale apsys_qr est la source de verite interne. Elle contient les donnees completes et les traces.")
    story.append(
        simple_table(
            ["Table", "Role", "Relations importantes"],
            [
                ["Serial_Number", "Fiche centrale d'un numero de serie : serial, produit, sous-ensemble, statut, emplacement, client, date_fab, commentaire.", "FK vers product_families, sous_ensemble_produit et users."],
                ["product_families", "Familles de produits : Muza, Technopar 4, Eve, etc.", "Parent logique des sous-ensembles."],
                ["sous_ensemble_produit", "Sous-ensembles : Caisson Muza, Tete T4, Base, etc.", "FK family_id vers product_families."],
                ["product_custom_fields", "Classes / champs supplementaires de fiche produit : Version, Couleur, Finition...", "Pilote les menus deroulants et l'affichage tableau."],
                ["product_custom_field_values", "Valeurs de ces champs pour chaque numero de serie.", "FK product_id vers Serial_Number et field_id vers product_custom_fields."],
                ["logs_produits", "Historique des actions : generation, modification, export, suppression, QC.", "Trace user_id, username, role, ancienne/nouvelle valeur."],
            ],
            [5.0 * cm, 12.0 * cm, 8.0 * cm],
        )
    )
    story.append(Spacer(1, 0.25 * cm))
    boxes = [
        {"id": "fam", "x": 42, "y": 170, "w": 110, "h": 48, "title": "product_families", "body": "Produit / famille", "fill": CREAM_2, "stroke": GOLD},
        {"id": "cat", "x": 232, "y": 170, "w": 128, "h": 48, "title": "sous_ensemble_produit", "body": "Sous-ensemble", "fill": CREAM_2, "stroke": GOLD},
        {"id": "sn", "x": 438, "y": 155, "w": 150, "h": 78, "title": "Serial_Number", "body": "Numero + statut + emplacement + dates", "fill": colors.HexColor("#EAF2FF"), "stroke": BLUE},
        {"id": "field", "x": 88, "y": 54, "w": 128, "h": 55, "title": "product_custom_fields", "body": "Classes/champs configurables", "fill": colors.white},
        {"id": "val", "x": 282, "y": 54, "w": 145, "h": 55, "title": "product_custom_field_values", "body": "Valeur champ par Serial_Number", "fill": colors.white},
        {"id": "logs", "x": 498, "y": 54, "w": 110, "h": 55, "title": "logs_produits", "body": "Audit et derniere activite", "fill": colors.HexColor("#FFF4DB"), "stroke": ORANGE},
    ]
    arrows = [("fam", "cat", "1 -> n"), ("cat", "sn", "affecte"), ("field", "val", "definit"), ("val", "sn", "valeur de"), ("sn", "logs", "trace")]
    story.append(BoxDiagram(24.2 * cm, 7.7 * cm, boxes, arrows))
    story.append(PageBreak())

    story += section("6. Base SQL principale : qualite, utilisateurs et configuration", "Ces tables expliquent les droits, les controles, les alertes et les reglages de l'application.")
    story.append(
        simple_table(
            ["Table", "Ce qu'elle contient", "Exemple d'usage"],
            [
                ["users", "Comptes admin, superadmin, operateur avec hash de mot de passe et version de session.", "Connexion web/mobile, permissions, reset mot de passe."],
                ["controles_qualite", "Etat QC par serial : resultat, etape courante, total_steps, completed_steps, details_json.", "Savoir si un produit peut passer en stock."],
                ["quality_control_rules", "Regles QC par produit / sous-ensemble : step_order, step_name, label, bloquant, ordre.", "Configurer Etape 1, Etape 2, controle bloquant ou informatif."],
                ["product_alerts", "Alertes creees quand un operateur demande un article/sous-ensemble non cree.", "Notifier admin/superadmin."],
                ["serial_generations", "Lot de generation : prefixe, quantite, premier et dernier serial.", "Retrouver la derniere generation."],
                ["serial_generation_items", "Chaque numero contenu dans un lot de generation.", "Exporter la derniere generation."],
                ["app_settings", "Textes personnalisables, URL publique QR, configuration miroir, focus du jour.", "Personnaliser sans redeployer."],
                ["demandes_sav", "Demandes SAV internes si activees.", "Historique de contact SAV."],
            ],
            [5.0 * cm, 12.0 * cm, 8.0 * cm],
        )
    )
    story.append(Spacer(1, 0.28 * cm))
    story.append(
        Timeline(
            25.4 * cm,
            [
                ("Regle QC", "Superadmin cree etapes et controles", PURPLE),
                ("Scan produit", "L'app lit les regles selon produit", BLUE),
                ("Controle", "Operateur saisit OK / KO + commentaire", GREEN),
                ("Blocage", "Controle bloquant KO empeche stock", RED),
                ("Trace", "logs_produits garde l'audit", ORANGE),
            ],
            height=92,
        )
    )
    story.append(PageBreak())

    story += section("7. Application mobile Android", "L'app mobile est l'interface atelier : scan, verification, affectation et controle qualite. Elle utilise les endpoints JSON de FastAPI.")
    boxes = [
        {"id": "login", "x": 22, "y": 210, "w": 105, "h": 55, "title": "Connexion", "body": "POST /api/mobile/login session + CSRF", "fill": colors.HexColor("#EAF2FF")},
        {"id": "scan", "x": 170, "y": 210, "w": 105, "h": 55, "title": "Scan lot", "body": "CameraX + ML Kit barcode", "fill": colors.HexColor("#E7F7EF")},
        {"id": "check", "x": 318, "y": 210, "w": 105, "h": 55, "title": "Verification", "body": "GET /api/mobile/scan/check", "fill": colors.HexColor("#FFF4DB")},
        {"id": "assign", "x": 466, "y": 210, "w": 105, "h": 55, "title": "Affectation", "body": "POST /api/mobile/scan/save", "fill": colors.HexColor("#E7F7EF")},
        {"id": "qc", "x": 170, "y": 95, "w": 138, "h": 70, "title": "Controle qualite", "body": "GET /api/mobile/quality puis POST /api/mobile/quality/save", "fill": colors.HexColor("#FDECEC"), "stroke": RED},
        {"id": "next", "x": 374, "y": 95, "w": 138, "h": 70, "title": "Etape suivante", "body": "Si plusieurs etapes, l'app propose de continuer le lot", "fill": colors.HexColor("#F7F2E8"), "stroke": GOLD},
        {"id": "done", "x": 272, "y": 14, "w": 138, "h": 50, "title": "Fin", "body": "Stock si tout OK, sinon non conforme", "fill": colors.HexColor("#E7F7EF"), "stroke": GREEN},
    ]
    arrows = [("login", "scan", ""), ("scan", "check", ""), ("check", "assign", ""), ("assign", "qc", ""), ("qc", "next", ""), ("next", "done", "")]
    story.append(BoxDiagram(24.2 * cm, 10.0 * cm, boxes, arrows))
    story.append(
        simple_table(
            ["Point mobile", "Explication"],
            [
                ["URL API", "En release intranet, l'adresse peut etre codee dans l'APK. En debug, elle peut rester configurable pour les tests."],
                ["Memoire du lot", "Les QR codes scannes restent en memoire le temps de verifier, affecter puis lancer les controles."],
                ["Securite", "L'app reutilise la session, les cookies et le CSRF de FastAPI. Les roles autorises sont controles cote serveur."],
                ["Experience operateur", "L'operateur suit une sequence lineaire : scan -> verification -> affectation -> QC -> emplacement."],
            ],
            [5.5 * cm, 19.5 * cm],
        )
    )
    story.append(PageBreak())

    story += section("8. Routes web et routes API", "Les pages HTML servent a l'intranet. Les routes mobile renvoient du JSON et reprennent les memes services metier.")
    story.append(
        simple_table(
            ["Famille de routes", "Exemples", "Role"],
            [
                ["Web intranet", "/admin, /products, /quality, /serials/generate, /settings/mirror-sync", "Pages HTML Jinja2 pour gestion, parametres et exploitation."],
                ["API mobile auth", "POST /api/mobile/login, GET /api/mobile/me, POST /api/mobile/logout", "Session utilisateur mobile."],
                ["API mobile scan", "GET /api/mobile/scan/check, POST /api/mobile/scan/save", "Verifier un serial et affecter un lot."],
                ["API mobile QC", "GET /api/mobile/quality, POST /api/mobile/quality/save", "Recuperer les regles et enregistrer les controles."],
                ["API mobile gestion", "/api/mobile/products, /serials/generate, /serials/export, /users, /password", "Fonctions admin/admin mobile selon droits."],
                ["Public miroir", "/, /product?sn=..., /health, /public-assets/...", "Consultation publique limitee, sans routes admin."],
            ],
            [5.5 * cm, 9.0 * cm, 10.5 * cm],
        )
    )
    story.append(Spacer(1, 0.35 * cm))
    story.append(p("Point important pour la presentation : l'application mobile ne remplace pas la logique metier. Elle appelle les memes regles cote serveur, ce qui evite d'avoir deux comportements differents entre web et Android.", "Body"))
    story.append(PageBreak())

    story += section("9. Miroir public et QR code", "Le QR code public pointe vers une mini-application separee. Elle lit uniquement la base miroir, jamais la base principale.")
    boxes = [
        {"id": "cfg", "x": 22, "y": 220, "w": 128, "h": 55, "title": "Superadmin", "body": "Choisit champs publics + URL publique + medias", "fill": colors.HexColor("#FFF4DB"), "stroke": GOLD},
        {"id": "main", "x": 208, "y": 220, "w": 128, "h": 55, "title": "Base principale", "body": "apsys_qr : donnees completes", "fill": colors.HexColor("#FDECEC"), "stroke": RED},
        {"id": "sync", "x": 394, "y": 220, "w": 128, "h": 55, "title": "MirrorSyncService", "body": "Liste blanche, copie controlee", "fill": colors.HexColor("#EAF2FF"), "stroke": BLUE},
        {"id": "mirror", "x": 394, "y": 110, "w": 128, "h": 55, "title": "Base miroir", "body": "apsys_qr_mirror : donnees publiques", "fill": colors.HexColor("#E7F7EF"), "stroke": GREEN},
        {"id": "reader", "x": 208, "y": 110, "w": 128, "h": 55, "title": "User SQL RO", "body": "apsys_qr_public_reader", "fill": colors.white, "stroke": BORDER},
        {"id": "public", "x": 22, "y": 110, "w": 128, "h": 55, "title": "App publique", "body": "app.public_main, port 8081", "fill": colors.HexColor("#EAF2FF"), "stroke": BLUE},
        {"id": "client", "x": 22, "y": 18, "w": 128, "h": 55, "title": "Client final", "body": "Scanne QR et consulte /product?sn=", "fill": colors.HexColor("#F7F2E8"), "stroke": GOLD},
    ]
    arrows = [("cfg", "main", "parametres"), ("main", "sync", "source"), ("sync", "mirror", "copie"), ("public", "reader", "connexion"), ("reader", "mirror", "lecture"), ("client", "public", "HTTPS")]
    story.append(BoxDiagram(22.0 * cm, 10.4 * cm, boxes, arrows))
    story.append(
        simple_table(
            ["Protection", "Mise en place"],
            [
                ["Separation logique", "Deux apps FastAPI : intranet port 8000, public port 8081."],
                ["Separation SQL", "Base apsys_qr pour l'interne, base apsys_qr_mirror pour le public."],
                ["Compte public limite", "Le site public utilise un utilisateur SQL en lecture seule."],
                ["Liste blanche", "Le superadmin choisit les champs publies ; aucun HTML/JS utilisateur n'est execute."],
                ["Reverse proxy", "Internet arrive sur HTTPS puis vers le conteneur public uniquement."],
            ],
            [5.3 * cm, 19.7 * cm],
        )
    )
    story.append(PageBreak())

    story += section("10. Base miroir : ce qui est public", "La base miroir est une projection volontairement reduite de la fiche produit.")
    story.append(
        simple_table(
            ["Element miroir", "Contenu", "Pourquoi"],
            [
                ["mirror_public_product_sheets", "Une ligne par numero de serie publie : serial, champs selectionnes, url, dates, payload JSON.", "C'est la fiche lue par /product?sn=..."],
                ["public assets", "Photos, documents techniques, videos, lien/mail SAV selon produit.", "Ressources affichees sur la fiche publique."],
                ["Champs selectionnes", "Numero de serie obligatoire + produit, sous-ensemble, QC, date fab, attributs coches.", "Le public ne voit que ce qui est autorise."],
                ["URL publique", "Parametree dans l'intranet, prioritaire sur .env si definie.", "Permet de passer a sav.votre-domaine.fr sans changer le code."],
                ["Synchronisation", "Manuelle ou automatique 24h selon configuration.", "Evite d'exposer en direct les donnees internes."],
            ],
            [5.8 * cm, 11.7 * cm, 7.5 * cm],
        )
    )
    story.append(Spacer(1, 0.25 * cm))
    story.append(p("Phrase simple pour le chef : la fiche publique n'est pas une porte ouverte sur l'intranet. C'est une copie controlee, reduite, lue par une application separee.", "Body"))
    story.append(PageBreak())

    story += section("11. Roles et permissions", "Les droits evitent qu'un operateur puisse modifier la structure de reference ou supprimer des donnees.")
    story.append(
        simple_table(
            ["Role", "Peut faire", "Ne doit pas faire"],
            [
                ["operateur", "Scanner, consulter, renseigner les fiches produit, faire les controles qualite selon workflow.", "Supprimer, gerer utilisateurs, modifier les referentiels."],
                ["admin", "Gerer produits, sous-ensembles, certains parametres, reset operateurs, exploiter la qualite.", "Modifier les reglages superadmin critiques si limites."],
                ["superadmin", "Tout parametrer : users, regles QC, fiche publique, sync SQL, libelles, referentiels.", "A utiliser avec prudence car il pilote la structure."],
                ["public", "Lire une fiche produit miroir par numero de serie.", "Aucun acces admin, aucune session intranet, aucune base principale."],
            ],
            [4.3 * cm, 12.6 * cm, 8.1 * cm],
        )
    )
    story.append(Spacer(1, 0.35 * cm))
    story.append(
        simple_table(
            ["Securite appliquee", "Exemple"],
            [
                ["Hash de mot de passe", "Les mots de passe ne sont pas stockes en clair."],
                ["CSRF", "Les actions POST passent par un token."],
                ["TrustedHost + reseaux autorises", "Limite les hotes et acces attendus."],
                ["Rate limit public", "La fiche publique limite les requetes trop rapides."],
                ["Security headers", "CSP, nosniff, frame-ancestors, Referrer-Policy."],
            ],
            [6.5 * cm, 18.5 * cm],
        )
    )
    story.append(PageBreak())

    story += section("12. Deploiement NAS Synology", "Le NAS execute les conteneurs Docker et conserve les volumes MariaDB.")
    boxes = [
        {"id": "nas", "x": 36, "y": 200, "w": 132, "h": 70, "title": "NAS Synology", "body": "/volume1/docker/apsys-qr-code", "fill": CREAM_2, "stroke": GOLD},
        {"id": "compose", "x": 238, "y": 200, "w": 132, "h": 70, "title": "Docker Compose", "body": "build, up, healthchecks, env files", "fill": colors.HexColor("#EAF2FF"), "stroke": BLUE},
        {"id": "app", "x": 452, "y": 236, "w": 132, "h": 55, "title": "apsys-qr-app", "body": "FastAPI intranet : 8000", "fill": colors.HexColor("#E7F7EF"), "stroke": GREEN},
        {"id": "public", "x": 452, "y": 154, "w": 132, "h": 55, "title": "apsys-qr-public", "body": "Fiche publique : 8081", "fill": colors.HexColor("#E7F7EF"), "stroke": GREEN},
        {"id": "db", "x": 452, "y": 72, "w": 132, "h": 55, "title": "apsys-qr-db", "body": "MariaDB : apsys_qr + miroir", "fill": colors.HexColor("#FFF4DB"), "stroke": ORANGE},
        {"id": "reverse", "x": 238, "y": 72, "w": 132, "h": 55, "title": "Reverse proxy", "body": "HTTPS public vers 8081", "fill": colors.HexColor("#FDECEC"), "stroke": RED},
    ]
    arrows = [("nas", "compose", ""), ("compose", "app", ""), ("compose", "public", ""), ("compose", "db", ""), ("reverse", "public", "HTTPS")]
    story.append(BoxDiagram(24.2 * cm, 10.5 * cm, boxes, arrows))
    story.append(
        simple_table(
            ["Commande utile", "Ce qu'elle verifie"],
            [
                ["docker compose ps", "Etat des conteneurs intranet et base."],
                ["curl http://127.0.0.1:8000/health", "Sante de l'application intranet."],
                ["curl http://127.0.0.1:8081/health", "Sante de l'application publique miroir."],
                ["docker compose logs --tail=120 apsys-qr", "Erreur backend intranet."],
                ["docker compose -f docker-compose.yml -f docker-compose.public.yml logs apsys-qr-public", "Erreur du site public."],
            ],
            [8.2 * cm, 16.8 * cm],
        )
    )
    story.append(PageBreak())

    story += section("13. Comment presenter l'application en demonstration", "Proposition de deroule simple pour montrer que la solution est coherent de bout en bout.")
    story.append(
        Timeline(
            25.4 * cm,
            [
                ("Dashboard", "Montrer focus du jour, vue rapide, activite", GOLD),
                ("Generation", "Generer un petit lot de numeros", ORANGE),
                ("Mobile", "Scanner un QR et verifier son existence", BLUE),
                ("Affectation", "Choisir produit et sous-ensemble", GREEN),
                ("QC", "Valider une etape, expliquer bloquant/non bloquant", PURPLE),
                ("SQL", "Montrer Serial_Number et controles_qualite", CYAN),
                ("Miroir", "Lancer sync et ouvrir fiche publique", GREEN),
            ],
            height=105,
        )
    )
    story.append(
        simple_table(
            ["Message cle", "Formulation simple"],
            [
                ["Tracabilite", "Chaque numero de serie existe dans la base et garde son historique."],
                ["Qualite", "Les controles ne sont pas fixes dans le code : ils se parametrent par produit/sous-ensemble."],
                ["Atelier", "L'operateur n'a pas besoin de comprendre la base : l'application mobile le guide et appelle le serveur."],
                ["Securite", "La fiche publique ne publie pas l'intranet ; elle lit une copie limitee."],
                ["Evolutivite", "Les libelles, champs fiche, media publics et URL QR peuvent evoluer sans tout redevelopper."],
            ],
            [4.5 * cm, 20.5 * cm],
        )
    )
    story.append(PageBreak())

    story += section("14. Points de vigilance et prochaines etapes", "Ce sont les sujets a surveiller avant exploitation terrain plus large.")
    story.append(
        simple_table(
            ["Sujet", "Pourquoi c'est important", "Action recommandee"],
            [
                ["Sauvegardes SQL", "La base principale est la source de verite.", "Planifier mariadb-dump et restauration testee."],
                ["Comptes admin", "Un superadmin peut modifier les referentiels.", "Limiter les comptes et tracer les actions sensibles."],
                ["Base miroir", "Elle est publique indirectement via la fiche QR.", "Verifier regulierement les champs coches et les droits SQL RO."],
                ["APK Android", "Le terrain depend de l'URL serveur et du Wi-Fi.", "Tester l'APK release intranet sur plusieurs telephones."],
                ["Performance NAS", "Plusieurs utilisateurs peuvent solliciter la base.", "Surveiller logs, pool SQL, volumes Docker et index."],
                ["HTTPS public", "Obligatoire pour une publication propre.", "Reverse proxy Synology + certificat + ports 80/443 uniquement."],
            ],
            [5.0 * cm, 10.0 * cm, 10.0 * cm],
        )
    )
    story.append(Spacer(1, 0.25 * cm))
    story.append(p("Conclusion : Innled QR est une chaine complete de tracabilite. Le coeur est la base principale, l'atelier utilise Android pour alimenter cette base, et le public ne voit qu'une projection miroir limitee.", "Body"))
    return story


def build_pdf():
    doc = SimpleDocTemplate(
        str(OUTPUT),
        pagesize=landscape(A4),
        rightMargin=1.1 * cm,
        leftMargin=1.1 * cm,
        topMargin=1.0 * cm,
        bottomMargin=1.25 * cm,
        title="Presentation de l'application Python Innled - V2",
        author="Innled / APSYS",
    )
    story = build_story()

    def on_page(canvas, doc_):
        if doc_.page == 1:
            cover_background(canvas, doc_)
        else:
            page_header_footer(canvas, doc_)

    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)


if __name__ == "__main__":
    build_pdf()
    print(OUTPUT)
