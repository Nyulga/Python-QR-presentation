from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image,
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
OUTPUT = DOCS / "Presentation_de_l_appli_python_Innled_v3.pdf"


NAVY = colors.HexColor("#061B34")
NAVY_DARK = colors.HexColor("#031326")
NAVY_2 = colors.HexColor("#082344")
BLUE = colors.HexColor("#1267D8")
GOLD = colors.HexColor("#C59A4A")
GOLD_LIGHT = colors.HexColor("#E1BE70")
CREAM = colors.HexColor("#F7F2E8")
CREAM_2 = colors.HexColor("#FBF8F1")
WHITE = colors.white
TEXT = colors.HexColor("#071B3B")
MUTED = colors.HexColor("#536276")
BORDER = colors.HexColor("#D9D0C0")
GREEN = colors.HexColor("#19A05F")
RED = colors.HexColor("#D71920")
ORANGE = colors.HexColor("#F28C00")
PURPLE = colors.HexColor("#7254E8")
CYAN = colors.HexColor("#26A7C8")
SOFT_BLUE = colors.HexColor("#E8F1FF")
SOFT_GREEN = colors.HexColor("#E7F7EF")
SOFT_RED = colors.HexColor("#FDECEC")
SOFT_GOLD = colors.HexColor("#F8EFD9")


styles = getSampleStyleSheet()
styles.add(
    ParagraphStyle(
        "TitleV3",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=27,
        leading=32,
        textColor=TEXT,
        spaceAfter=8,
    )
)
styles.add(
    ParagraphStyle(
        "SubtitleV3",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=12.5,
        leading=17,
        textColor=MUTED,
        spaceAfter=12,
    )
)
styles.add(
    ParagraphStyle(
        "H2V3",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=18,
        leading=22,
        textColor=TEXT,
        spaceBefore=4,
        spaceAfter=8,
    )
)
styles.add(
    ParagraphStyle(
        "BodyV3",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10.2,
        leading=14.2,
        textColor=TEXT,
    )
)
styles.add(
    ParagraphStyle(
        "SmallV3",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11.3,
        textColor=MUTED,
    )
)
styles.add(
    ParagraphStyle(
        "TinyV3",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7.2,
        leading=9.2,
        textColor=MUTED,
    )
)
styles.add(
    ParagraphStyle(
        "CardTitleV3",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10.3,
        leading=12.8,
        textColor=TEXT,
    )
)
styles.add(
    ParagraphStyle(
        "BoxTitleV3",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9.4,
        leading=11.2,
        textColor=TEXT,
        alignment=TA_CENTER,
    )
)
styles.add(
    ParagraphStyle(
        "BoxTextV3",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7.6,
        leading=9.3,
        textColor=MUTED,
        alignment=TA_CENTER,
    )
)
styles.add(
    ParagraphStyle(
        "CoverTitleV3",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=31,
        leading=37,
        textColor=WHITE,
        alignment=TA_CENTER,
    )
)
styles.add(
    ParagraphStyle(
        "CoverSubV3",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=13,
        leading=18,
        textColor=colors.HexColor("#E9D6A8"),
        alignment=TA_CENTER,
    )
)


def p(text: str, style: str = "BodyV3") -> Paragraph:
    return Paragraph(text, styles[style])


def page_bg(canvas, doc):
    width, height = landscape(A4)
    canvas.saveState()
    if doc.page == 1:
        canvas.setFillColor(NAVY_DARK)
        canvas.rect(0, 0, width, height, fill=1, stroke=0)
        canvas.setFillColor(NAVY_2)
        canvas.circle(width * 0.78, height * 0.40, 235, fill=1, stroke=0)
        canvas.setStrokeColor(GOLD)
        canvas.setLineWidth(2)
        canvas.arc(-80, -150, width + 160, height + 20, 20, 145)
        canvas.setFont("Helvetica", 8.5)
        canvas.setFillColor(colors.HexColor("#EAD7A4"))
        canvas.drawCentredString(width / 2, 1.2 * cm, "Support de presentation interne - Innled QR")
    else:
        canvas.setFillColor(CREAM_2)
        canvas.rect(0, 0, width, height, fill=1, stroke=0)
        canvas.setStrokeColor(colors.HexColor("#E3D6BF"))
        canvas.line(1.1 * cm, 1.0 * cm, width - 1.1 * cm, 1.0 * cm)
        canvas.setFillColor(MUTED)
        canvas.setFont("Helvetica", 7.3)
        canvas.drawString(1.1 * cm, 0.58 * cm, "Innled QR - fonctionnement Python, mobile, SQL et miroir public")
        canvas.drawRightString(width - 1.1 * cm, 0.58 * cm, f"Page {doc.page}")
    canvas.restoreState()


def title(story, text: str, subtitle: str | None = None):
    story.append(p(text, "TitleV3"))
    if subtitle:
        story.append(p(subtitle, "SubtitleV3"))


def h2(story, text: str):
    story.append(p(text, "H2V3"))


def paragraph_block(texts: list[str], width: float = 25.2 * cm) -> Table:
    data = [[p(t, "BodyV3")] for t in texts]
    t = Table(data, colWidths=[width])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.white),
                ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#E6D9C6")),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    return t


def info_grid(items: list[tuple[str, str, colors.Color]], columns: int = 2) -> Table:
    rows = []
    for i in range(0, len(items), columns):
        row = []
        for title_text, body_text, color in items[i : i + columns]:
            cell = Table(
                [[p(title_text, "CardTitleV3")], [p(body_text, "SmallV3")]],
                colWidths=[12.1 * cm],
            )
            cell.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), WHITE),
                        ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#E3D8C8")),
                        ("LINEBEFORE", (0, 0), (0, -1), 4, color),
                        ("LEFTPADDING", (0, 0), (-1, -1), 10),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                        ("TOPPADDING", (0, 0), (-1, -1), 8),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                    ]
                )
            )
            row.append(cell)
        while len(row) < columns:
            row.append("")
        rows.append(row)
    outer = Table(rows, colWidths=[12.55 * cm] * columns)
    outer.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    return outer


def table(headers: list[str], rows: list[list[str]], widths: list[float]) -> Table:
    data = [[p(h, "CardTitleV3") for h in headers]]
    for row in rows:
        data.append([p(cell, "SmallV3") for cell in row])
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EFE4D0")),
                ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#D6C8B5")),
                ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#E6DCCB")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return t


def flow_row(steps: list[tuple[str, str, colors.Color]], box_width: float = 4.1 * cm) -> Table:
    cells = []
    widths = []
    for index, (head, body, color) in enumerate(steps):
        cell = Table(
            [[p(str(index + 1), "BoxTitleV3"), p(head, "BoxTitleV3")], [p("", "TinyV3"), p(body, "BoxTextV3")]],
            colWidths=[0.65 * cm, box_width - 0.65 * cm],
        )
        cell.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (0, 0), color),
                    ("TEXTCOLOR", (0, 0), (0, 0), WHITE),
                    ("BACKGROUND", (0, 0), (-1, -1), WHITE),
                    ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#D8CCB9")),
                    ("LINEABOVE", (0, 0), (-1, 0), 3, color),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 7),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ]
            )
        )
        cells.append(cell)
        widths.append(box_width)
        if index < len(steps) - 1:
            cells.append(p("→", "BoxTitleV3"))
            widths.append(0.55 * cm)
    t = Table([cells], colWidths=widths)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    return t


def lane_diagram(lanes: list[tuple[str, list[tuple[str, str, colors.Color]]]]) -> Table:
    data = []
    for lane_title, steps in lanes:
        data.append(
            [
                Table(
                    [[p(lane_title, "CardTitleV3")]],
                    colWidths=[3.5 * cm],
                    rowHeights=[1.4 * cm],
                ),
                flow_row(steps, box_width=3.45 * cm),
            ]
        )
    t = Table(data, colWidths=[3.8 * cm, 21.2 * cm])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), NAVY),
                ("TEXTCOLOR", (0, 0), (0, -1), WHITE),
                ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#D8CCB9")),
                ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#E6DCCB")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    return t


def vertical_flow(steps: list[tuple[str, str, colors.Color]], width: float = 23.8 * cm) -> Table:
    data = []
    for i, (head, body, color) in enumerate(steps):
        data.append([p(str(i + 1), "BoxTitleV3"), p(head, "CardTitleV3"), p(body, "SmallV3")])
        if i < len(steps) - 1:
            data.append(["", p("↓", "BoxTitleV3"), ""])
    t = Table(data, colWidths=[1.0 * cm, 5.4 * cm, width - 6.4 * cm])
    style = [
        ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#D8CCB9")),
        ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#EDE3D3")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    row = 0
    for idx, (_head, _body, color) in enumerate(steps):
        style.append(("BACKGROUND", (0, row), (0, row), color))
        style.append(("TEXTCOLOR", (0, row), (0, row), WHITE))
        style.append(("BACKGROUND", (1, row), (-1, row), WHITE))
        if idx < len(steps) - 1:
            style.append(("BACKGROUND", (0, row + 1), (-1, row + 1), CREAM_2))
            style.append(("ALIGN", (1, row + 1), (1, row + 1), "CENTER"))
        row += 2
    t.setStyle(TableStyle(style))
    return t


def cover(story):
    story.append(Spacer(1, 0.9 * cm))
    logo = ICONS / "innled-logo-white.png"
    img = Image(str(logo), width=6.3 * cm, height=1.85 * cm)
    img.hAlign = "CENTER"
    story.append(img)
    story.append(Spacer(1, 0.95 * cm))
    story.append(p("Presentation de l'application Python Innled", "CoverTitleV3"))
    story.append(Spacer(1, 0.25 * cm))
    story.append(p("Intranet qualite, application mobile Android, base SQL principale et miroir public QR", "CoverSubV3"))
    story.append(Spacer(1, 0.9 * cm))
    story.append(
        Table(
            [
                [p("Objectif", "CardTitleV3"), p("Expliquer clairement le fonctionnement complet, le sens des flux, la base de donnees et le role du mobile.", "SmallV3")],
                [p("Version", "CardTitleV3"), p("V3 - presentation plus detaillee, schemas sans croisement de fleches.", "SmallV3")],
                [p("Projet", "CardTitleV3"), p("Innled QR / controle qualite APSYS sur NAS Synology.", "SmallV3")],
            ],
            colWidths=[4.0 * cm, 11.0 * cm],
            style=TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.Color(1, 1, 1, alpha=0.08)),
                    ("BOX", (0, 0), (-1, -1), 0.7, colors.Color(1, 1, 1, alpha=0.28)),
                    ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.Color(1, 1, 1, alpha=0.18)),
                    ("LEFTPADDING", (0, 0), (-1, -1), 10),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ]
            ),
        )
    )
    story.append(PageBreak())


def build_story() -> list:
    story: list = []
    cover(story)

    title(
        story,
        "1. Message simple a retenir",
        "Innled QR est une chaine de tracabilite : on genere un numero, on l'appose sur un produit, l'atelier scanne, l'application enregistre, le controle qualite valide, puis une fiche publique limitee peut etre consultee par QR code.",
    )
    story.append(
        paragraph_block(
            [
                "Le projet ne se limite pas a une page web. Il contient une application Python FastAPI pour l'intranet, une application mobile Android pour l'atelier, une base SQL principale pour les donnees internes, et une base SQL miroir pour publier uniquement les informations choisies.",
                "La logique centrale reste cote serveur. Le mobile n'invente pas ses propres regles : il appelle les endpoints JSON de FastAPI. Cela permet d'avoir les memes decisions metier entre le site web et l'application Android.",
                "La partie publique est volontairement separee : elle lit uniquement la base miroir. Meme si un client scanne un QR code depuis Internet, il n'arrive pas sur l'administration interne.",
            ]
        )
    )
    story.append(Spacer(1, 0.35 * cm))
    story.append(
        info_grid(
            [
                ("Pour l'atelier", "Scanner des lots, affecter les numeros, faire les controles qualite et avancer etape par etape.", BLUE),
                ("Pour l'administration", "Parametrer produits, sous-ensembles, controles qualite, champs de fiche, utilisateurs et synchronisation miroir.", GOLD),
                ("Pour la tracabilite", "Chaque numero de serie garde son historique, son statut, son emplacement, son controle qualite et ses modifications.", GREEN),
                ("Pour le public", "Afficher une fiche produit propre, limitee, sans exposer la base principale ni les pages d'administration.", PURPLE),
            ]
        )
    )
    story.append(PageBreak())

    title(story, "2. Vue d'ensemble des flux", "Chaque ligne est un flux independant. Les fleches vont uniquement de gauche a droite pour eviter les croisements.")
    story.append(
        lane_diagram(
            [
                (
                    "Flux intranet",
                    [
                        ("Navigateur", "admin / operateur", BLUE),
                        ("FastAPI 8000", "pages HTML", GOLD),
                        ("Services", "regles metier", CYAN),
                        ("MariaDB principale", "lecture / ecriture", GREEN),
                    ],
                ),
                (
                    "Flux mobile",
                    [
                        ("App Android", "scan QR", GREEN),
                        ("API mobile", "JSON + session", BLUE),
                        ("Services", "affectation / QC", CYAN),
                        ("MariaDB principale", "serial + QC", GREEN),
                    ],
                ),
                (
                    "Flux miroir",
                    [
                        ("Base principale", "donnees completes", ORANGE),
                        ("MirrorSync", "liste blanche", GOLD),
                        ("Base miroir", "donnees publiques", GREEN),
                        ("App publique 8081", "lecture seule", BLUE),
                    ],
                ),
                (
                    "Flux client",
                    [
                        ("QR code", "lien public", PURPLE),
                        ("HTTPS", "reverse proxy NAS", BLUE),
                        ("Fiche publique", "/product?sn=...", GREEN),
                        ("Base miroir", "lecture seule", GREEN),
                    ],
                ),
            ]
        )
    )
    story.append(Spacer(1, 0.3 * cm))
    story.append(
        paragraph_block(
            [
                "Le point cle : seul le flux intranet et le flux mobile ecrivent dans la base principale. Le flux public ne fait que lire une copie reduite.",
                "Cette separation rend l'explication plus simple : l'interne travaille, le miroir publie, le public consulte.",
            ]
        )
    )
    story.append(PageBreak())

    title(story, "3. Architecture technique, sans croisement", "On peut presenter l'architecture comme quatre couches superposees : utilisateurs, application, metier, donnees.")
    story.append(
        vertical_flow(
            [
                ("Utilisateurs", "Navigateur intranet pour admin/superadmin/operateur, application Android pour l'atelier, navigateur public pour la fiche QR.", BLUE),
                ("FastAPI", "app.main:app sert l'intranet sur le port 8000. app.public_main:app sert uniquement la fiche publique sur le port 8081.", GOLD),
                ("Routes", "web/routes renvoie les pages HTML Jinja2. api/routes renvoie le JSON utilise par l'application mobile.", CYAN),
                ("Services metier", "Generation de numeros, affectation produit, controle qualite, import/export, logs, synchronisation miroir.", PURPLE),
                ("Repositories", "Acces SQL centralise et parametre : produits, utilisateurs, regles QC, serials, app_settings.", ORANGE),
                ("Bases SQL", "apsys_qr pour l'interne complet. apsys_qr_mirror pour la fiche publique limitee.", GREEN),
            ],
            width=25.0 * cm,
        )
    )
    story.append(PageBreak())

    title(story, "4. Parcours metier d'un produit", "Voici le cycle complet depuis la generation du numero jusqu'a la fiche publique.")
    story.append(
        vertical_flow(
            [
                ("Generation du numero de serie", "Un admin genere un lot. Les numeros sont crees comme non affectes. Ils ne sont pas en stock automatiquement.", ORANGE),
                ("Appose du QR sur le produit", "Hors logiciel : un humain colle ou imprime le numero sur le produit fabrique.", GOLD),
                ("Scan atelier", "L'operateur scanne un ou plusieurs QR codes avec Android. La liste du lot reste en memoire.", BLUE),
                ("Verification", "L'application appelle le serveur pour verifier que les numeros existent dans Serial_Number.", CYAN),
                ("Affectation produit", "L'operateur choisit la famille produit et le sous-ensemble. Exemple : Muza > Caisson Muza.", GREEN),
                ("Controle qualite", "Selon le produit et le sous-ensemble, le serveur renvoie les etapes QC a faire. Chaque controle peut etre bloquant ou non.", PURPLE),
                ("Decision finale", "Si tout est valide, le produit peut passer en stock. Si un controle bloquant echoue, il part en non conforme.", RED),
                ("Publication miroir", "Si le superadmin l'autorise, certaines informations sont copiees vers la base miroir pour la fiche publique.", GREEN),
            ],
            width=25.0 * cm,
        )
    )
    story.append(PageBreak())

    title(story, "5. Ce que fait le site intranet Python", "Le site est le poste de pilotage de l'ensemble du systeme.")
    story.append(
        table(
            ["Page / module", "Role pour l'utilisateur", "Donnees utilisees"],
            [
                ["Accueil / Dashboard", "Vue rapide, focus du jour, activite recente, progression des produits.", "Serial_Number, logs_produits, controles_qualite, app_settings."],
                ["Produits", "Recherche, filtres, affichage des numeros, modification des fiches, corbeille.", "Serial_Number, familles, sous-ensembles, champs personnalises."],
                ["Controle qualite", "Liste des produits a controler ou deja controles, nettoyage historique test.", "controles_qualite, quality_control_rules, Serial_Number."],
                ["Generateur", "Creation de lots de numeros, export de generation.", "serial_generations, serial_generation_items, Serial_Number."],
                ["Referentiel produits", "Creation de familles et sous-ensembles.", "product_families, sous_ensemble_produit."],
                ["Personnalisation fiche interne", "Ajout de classes/champs visibles sur la fiche produit.", "product_custom_fields, product_custom_field_values."],
                ["Regles QC", "Creation des etapes et controles par produit/sous-ensemble.", "quality_control_rules."],
                ["Fiche publique / Sync SQL", "Choix des champs publics, medias, URL publique, synchronisation miroir.", "app_settings, base miroir, assets publics."],
                ["Utilisateurs", "Creation, roles, reset password, suppression.", "users."],
            ],
            [5.0 * cm, 12.0 * cm, 8.0 * cm],
        )
    )
    story.append(PageBreak())

    title(story, "6. Ce que fait l'application mobile Android", "L'application mobile est faite pour l'atelier : elle simplifie les operations terrain sans exposer toute l'administration.")
    story.append(
        lane_diagram(
            [
                (
                    "Scan par lot",
                    [
                        ("Camera", "lecture QR", GREEN),
                        ("Liste locale", "lot en memoire", GOLD),
                        ("Verifier", "existence SQL", BLUE),
                        ("Ecarter erreurs", "serial inconnu", RED),
                    ],
                ),
                (
                    "Affectation",
                    [
                        ("Lot valide", "serials OK", GREEN),
                        ("Choix produit", "famille", GOLD),
                        ("Choix sous-ensemble", "element fabrique", GOLD),
                        ("Enregistrer", "API scan/save", BLUE),
                    ],
                ),
                (
                    "Controle qualite",
                    [
                        ("Etape 1", "controles a faire", PURPLE),
                        ("Valider / KO", "bloquant ou non", RED),
                        ("Etape suivante", "si elle existe", PURPLE),
                        ("Fin", "stock / non conforme", GREEN),
                    ],
                ),
            ]
        )
    )
    story.append(Spacer(1, 0.25 * cm))
    story.append(
        paragraph_block(
            [
                "Le mobile ne stocke pas la verite definitive. Il garde temporairement le lot scanne pour accompagner l'operateur, puis il envoie les decisions au serveur.",
                "Le serveur controle les droits, verifie les donnees et applique les memes regles que le site web. C'est important pour eviter deux logiques concurrentes.",
            ]
        )
    )
    story.append(PageBreak())

    title(story, "7. API mobile : les endpoints importants", "Ces routes JSON relient Android a FastAPI.")
    story.append(
        table(
            ["Endpoint", "Utilisation mobile", "Effet cote serveur"],
            [
                ["POST /api/mobile/login", "Connexion de l'operateur/admin.", "Cree la session et renvoie le contexte CSRF."],
                ["GET /api/mobile/dashboard", "Charge la vue rapide mobile.", "Renvoie statistiques, produits QC, contexte utilisateur."],
                ["GET /api/mobile/scan/check", "Verifie un numero scanne.", "Dit si le serial existe, s'il est affecte, et quelle action suivre."],
                ["POST /api/mobile/scan/save", "Enregistre l'affectation d'un lot.", "Met a jour Serial_Number avec produit, sous-ensemble, utilisateur."],
                ["GET /api/mobile/quality", "Charge les controles a effectuer.", "Renvoie regles QC, etapes, statut actuel."],
                ["POST /api/mobile/quality/save", "Enregistre les controles saisis.", "Met a jour controles_qualite et avance l'etape si possible."],
                ["GET/POST /api/mobile/serials/generate", "Fonctions admin mobile si autorise.", "Generation et export de numeros."],
                ["GET/POST /api/mobile/users/password", "Gestion compte si autorisee.", "Respecte les roles serveur."],
            ],
            [7.2 * cm, 8.4 * cm, 9.4 * cm],
        )
    )
    story.append(PageBreak())

    title(story, "8. Base de donnees principale : coeur du systeme", "La table centrale est Serial_Number. Autour d'elle gravitent les produits, sous-ensembles, champs de fiche, controles et logs.")
    story.append(
        table(
            ["Table", "Explication metier", "Lien avec les autres tables"],
            [
                ["Serial_Number", "Une ligne par numero de serie. Contient serial, famille produit, sous-ensemble, statut, emplacement, client, date fabrication, commentaire.", "Reference product_families, sous_ensemble_produit et users."],
                ["product_families", "Les grands produits : Muza, Technopar 4, Eve, etc.", "Un produit contient plusieurs sous-ensembles."],
                ["sous_ensemble_produit", "Les pieces ou sous-ensembles : Caisson Muza, Tete T4, Base...", "Chaque sous-ensemble peut etre rattache a une famille produit."],
                ["product_custom_fields", "Les champs configurables de la fiche : Version, Couleur, Finition...", "Definit ce qui est visible et eventuellement en colonne tableau."],
                ["product_custom_field_values", "La valeur d'un champ configurable pour un numero donne.", "Relie Serial_Number et product_custom_fields."],
                ["logs_produits", "Historique d'audit : qui a fait quoi, quand, sur quel serial.", "Lie a Serial_Number et users quand possible."],
            ],
            [5.2 * cm, 12.6 * cm, 7.2 * cm],
        )
    )
    story.append(Spacer(1, 0.3 * cm))
    story.append(
        paragraph_block(
            [
                "Pour expliquer simplement : Serial_Number est la fiche principale. product_families et sous_ensemble_produit decrivent ce qu'est le produit. product_custom_fields ajoute les informations variables. logs_produits raconte l'histoire de la fiche.",
            ]
        )
    )
    story.append(PageBreak())

    title(story, "9. Modele SQL visuel, lisible", "Au lieu d'un schema avec des fleches partout, voici les relations dans le sens de lecture.")
    story.append(
        lane_diagram(
            [
                (
                    "Produit",
                    [
                        ("product_families", "Muza / T4 / Eve", GOLD),
                        ("sous_ensemble_produit", "Caisson / Tete", GOLD),
                        ("Serial_Number", "numero physique", BLUE),
                        ("logs_produits", "historique", ORANGE),
                    ],
                ),
                (
                    "Fiche",
                    [
                        ("product_custom_fields", "classes/champs", PURPLE),
                        ("options", "choix rapides", CYAN),
                        ("product_custom_field_values", "valeur par serial", BLUE),
                        ("Serial_Number", "fiche complete", BLUE),
                    ],
                ),
                (
                    "Qualite",
                    [
                        ("quality_control_rules", "etapes/regles", PURPLE),
                        ("controles_qualite", "resultat par serial", GREEN),
                        ("Serial_Number", "statut final", BLUE),
                        ("logs_produits", "trace QC", ORANGE),
                    ],
                ),
                (
                    "Publication",
                    [
                        ("app_settings", "champs autorises", GOLD),
                        ("MirrorSyncService", "copie controlee", GREEN),
                        ("apsys_qr_mirror", "base publique", GREEN),
                        ("public_main", "fiche QR", BLUE),
                    ],
                ),
            ]
        )
    )
    story.append(PageBreak())

    title(story, "10. Controle qualite : logique actuelle", "Les controles ne sont pas ajoutes au hasard. Ils sont parametres par produit et sous-ensemble.")
    story.append(
        vertical_flow(
            [
                ("Configuration", "Le superadmin definit les regles QC : produit complet ou sous-ensemble, etape, ordre, controle, bloquant ou non bloquant.", PURPLE),
                ("Scan / ouverture fiche", "Quand un serial est scanne, le serveur sait quel produit et sous-ensemble sont concernes.", BLUE),
                ("Selection des regles", "FastAPI recupere les controles actifs correspondant au produit et a l'etape courante.", CYAN),
                ("Saisie operateur", "L'operateur remplit chaque controle : OK, KO, commentaire si besoin.", GOLD),
                ("Decision d'etape", "Si tous les controles bloquants sont OK, on avance. Sinon, le produit reste a traiter ou devient non conforme.", RED),
                ("Fin de process", "Quand toutes les etapes sont terminees, le produit peut etre mis en stock ou dans un autre emplacement autorise.", GREEN),
            ],
            width=25.0 * cm,
        )
    )
    story.append(PageBreak())

    title(story, "11. Base miroir publique : pourquoi elle existe", "Le miroir evite d'exposer l'intranet quand un QR code est lu par un client ou un intervenant externe.")
    story.append(
        paragraph_block(
            [
                "La base principale contient des informations internes : utilisateurs, logs complets, commentaires, statuts de fabrication et donnees d'exploitation. Ces donnees ne doivent pas etre visibles depuis Internet.",
                "La base miroir est une deuxieme base SQL. Elle ne recoit que les champs selectionnes par le superadmin dans l'onglet de synchronisation. Le site public utilise un compte SQL en lecture seule.",
                "Le QR code pointe vers une URL publique comme https://your-public-domain.example/product?sn=TT0002 ou, plus tard, sav.votre-domaine.fr. Cette URL ouvre uniquement la mini-application publique.",
            ]
        )
    )
    story.append(Spacer(1, 0.35 * cm))
    story.append(
        lane_diagram(
            [
                (
                    "Copie",
                    [
                        ("Superadmin", "choisit champs", GOLD),
                        ("Base principale", "source complete", RED),
                        ("Sync SQL", "filtre autorise", BLUE),
                        ("Base miroir", "copie limitee", GREEN),
                    ],
                ),
                (
                    "Consultation",
                    [
                        ("Client", "scan QR", PURPLE),
                        ("Reverse proxy", "HTTPS", BLUE),
                        ("App publique", "lecture seule", GREEN),
                        ("Base miroir", "pas d'admin", GREEN),
                    ],
                ),
            ]
        )
    )
    story.append(PageBreak())

    title(story, "12. Securite : ce qui protege le systeme", "La securite repose sur plusieurs niveaux plutot qu'une seule barriere.")
    story.append(
        table(
            ["Niveau", "Protection", "Pourquoi c'est important"],
            [
                ["Reseau", "L'intranet est limite aux reseaux autorises. Le public passe par reverse proxy vers l'app publique.", "Evite que le port d'administration soit ouvert a Internet."],
                ["Application", "Sessions, roles, CSRF, TrustedHost, security headers, rate limiting public.", "Evite les actions non autorisees et reduit les attaques classiques."],
                ["Base SQL", "Comptes separes : application interne, synchronisation miroir, lecteur public.", "Le public ne peut pas ecrire et ne peut pas lire la base principale."],
                ["Donnees", "Liste blanche des champs publics. Pas de publication automatique des secrets ou logs internes.", "Seules les donnees choisies sont exposees."],
                ["Audit", "logs_produits trace les actions importantes.", "Permet de comprendre qui a modifie quoi."],
            ],
            [4.0 * cm, 10.5 * cm, 10.5 * cm],
        )
    )
    story.append(PageBreak())

    title(story, "13. Deploiement sur NAS", "Le NAS heberge les conteneurs Docker. L'intranet et le public peuvent tourner en parallele mais avec des roles differents.")
    story.append(
        lane_diagram(
            [
                (
                    "Intranet",
                    [
                        ("apsys-qr-app", "FastAPI 8000", BLUE),
                        ("apsys-qr-db", "MariaDB", ORANGE),
                        ("Volume SQL", "donnees persistantes", GREEN),
                        ("Health", "/health", CYAN),
                    ],
                ),
                (
                    "Public",
                    [
                        ("apsys-qr-public", "FastAPI 8081", BLUE),
                        ("Reverse proxy", "Synology HTTPS", GOLD),
                        ("DNS", "No-IP / domaine", PURPLE),
                        ("Fiche QR", "/product?sn=", GREEN),
                    ],
                ),
                (
                    "Maintenance",
                    [
                        ("tar update", "envoi code", ORANGE),
                        ("docker build", "image neuve", BLUE),
                        ("docker up", "recreate", GREEN),
                        ("logs", "diagnostic", RED),
                    ],
                ),
            ]
        )
    )
    story.append(Spacer(1, 0.3 * cm))
    story.append(
        table(
            ["Verification", "Commande type"],
            [
                ["Intranet", "curl http://127.0.0.1:8000/health"],
                ["Public miroir", "curl http://127.0.0.1:8081/health"],
                ["Conteneurs", "sudo docker ps"],
                ["Logs intranet", "sudo docker compose logs --tail=160 apsys-qr"],
                ["Logs public", "sudo docker compose -f docker-compose.yml -f docker-compose.public.yml logs --tail=120 apsys-qr-public"],
            ],
            [6.0 * cm, 19.0 * cm],
        )
    )
    story.append(PageBreak())

    title(story, "14. Deroule conseille pour presenter au chef", "Cette page est une trame orale simple.")
    story.append(
        vertical_flow(
            [
                ("Commencer par le besoin", "Nous voulons tracer chaque produit fabrique, depuis son numero de serie jusqu'a son controle qualite et sa fiche publique.", GOLD),
                ("Montrer le dashboard", "Vue rapide, focus du jour, activite recente : c'est le poste de pilotage.", BLUE),
                ("Generer un lot", "Expliquer que les numeros existent avant d'etre affectes au produit physique.", ORANGE),
                ("Montrer le mobile", "Scanner plusieurs QR, verifier qu'ils existent, affecter le lot au produit.", GREEN),
                ("Montrer le QC", "Les controles sont parametrables par produit/sous-ensemble, avec etapes et controles bloquants.", PURPLE),
                ("Montrer la base SQL", "Serial_Number est le coeur. Autour : famille, sous-ensemble, champs, QC, logs.", CYAN),
                ("Montrer le miroir public", "La fiche QR publique lit une copie limitee, pas l'intranet.", GREEN),
                ("Conclure", "La solution est evolutive : on peut ajouter produits, champs, regles QC et medias publics sans repartir de zero.", GOLD),
            ],
            width=25.0 * cm,
        )
    )
    story.append(PageBreak())

    title(story, "15. Questions probables et reponses", "Quelques reponses pretes pour la presentation.")
    story.append(
        table(
            ["Question", "Reponse claire"],
            [
                ["Pourquoi deux bases SQL ?", "Pour separer les donnees internes de la fiche publique. Le public ne lit qu'une copie limitee."],
                ["Est-ce que le mobile fonctionne tout seul ?", "Non, il appelle l'API Python. Le serveur reste la source de verite."],
                ["Peut-on ajouter un nouveau produit ?", "Oui, via le referentiel produits : famille puis sous-ensemble."],
                ["Peut-on changer les controles qualite ?", "Oui, les regles QC sont configurables par produit/sous-ensemble et par etape."],
                ["Est-ce securise ?", "L'administration reste intranet. La partie publique est separee, limitee, et lit avec un compte SQL lecture seule."],
                ["Que se passe-t-il si un QR est inconnu ?", "L'application l'ecarte de l'operation et affiche une erreur."],
                ["Le produit passe-t-il en stock automatiquement ?", "Il ne doit passer en stock qu'apres controles requis termines et valides."],
            ],
            [7.0 * cm, 18.0 * cm],
        )
    )
    story.append(PageBreak())

    title(story, "16. Glossaire rapide", "Les mots a utiliser pour eviter les confusions.")
    story.append(
        table(
            ["Terme", "Definition dans le projet"],
            [
                ["Numero de serie / Serial_Number", "Identifiant unique colle au produit et stocke en base."],
                ["Produit / famille", "Grand ensemble : Muza, Technopar 4, Eve..."],
                ["Sous-ensemble", "Element fabrique dans une famille : Caisson Muza, Tete T4, Base..."],
                ["Classe / champ de fiche", "Information configurable ajoutee a la fiche : Version, Couleur, Finition."],
                ["Emplacement", "Ou se trouve le produit : Stock, SAV, etc."],
                ["Statut", "Etape de production ou de controle, pilotee par le workflow."],
                ["Controle bloquant", "Controle dont l'echec empeche la validation de l'etape."],
                ["Base miroir", "Copie publique limitee de certaines donnees de la base principale."],
            ],
            [6.2 * cm, 18.8 * cm],
        )
    )
    story.append(PageBreak())

    title(story, "17. Conclusion", "Ce qu'il faut retenir en une minute.")
    story.append(
        paragraph_block(
            [
                "Innled QR est une solution de tracabilite et de controle qualite. Elle relie le terrain, l'administration et la consultation publique sans melanger les niveaux d'acces.",
                "Le site Python est le centre de controle : il gere les numeros, les produits, les controles, les utilisateurs, les exports et la synchronisation publique.",
                "L'application Android est l'outil atelier : elle guide l'operateur dans une suite logique de scan, verification, affectation et controle qualite.",
                "La base SQL principale garde toute la verite interne. La base miroir ne publie que ce que le superadmin choisit. C'est la separation cle pour exposer une fiche QR sans exposer l'intranet.",
            ]
        )
    )
    story.append(Spacer(1, 0.4 * cm))
    story.append(
        info_grid(
            [
                ("Valeur metier", "Moins d'erreurs de saisie, plus de tracabilite, un processus qualite plus clair.", GREEN),
                ("Valeur technique", "Architecture separee, donnees structurees, API mobile, publication publique limitee.", BLUE),
                ("Valeur exploitation", "Deploiement Docker sur NAS, supervision par healthcheck, logs consultables.", ORANGE),
                ("Valeur evolutive", "Ajout de produits, champs, regles QC, medias publics et URL QR sans refonte totale.", GOLD),
            ]
        )
    )
    return story


def build_pdf():
    doc = SimpleDocTemplate(
        str(OUTPUT),
        pagesize=landscape(A4),
        leftMargin=1.05 * cm,
        rightMargin=1.05 * cm,
        topMargin=1.0 * cm,
        bottomMargin=1.22 * cm,
        title="Presentation de l'application Python Innled - V3",
        author="Innled / APSYS",
    )
    doc.build(build_story(), onFirstPage=page_bg, onLaterPages=page_bg)
    print(OUTPUT)


if __name__ == "__main__":
    build_pdf()
