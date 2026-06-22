"""Genere le PDF "Analyse fonctionnelle et organique - Innled QR".

Couvre les trois fronts (intranet Python FastAPI, application mobile Android,
application publique miroir) avec schemas. Reutilise le style visuel de la
presentation v3 (navy / or / creme, diagrammes en couloirs sans croisement).

Lancer :  python docs/build_analyse_innled.py
"""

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
OUTPUT = DOCS / "Analyse_fonctionnelle_et_organique_Innled.pdf"

NAVY = colors.HexColor("#061B34")
NAVY_DARK = colors.HexColor("#031326")
NAVY_2 = colors.HexColor("#082344")
BLUE = colors.HexColor("#1267D8")
GOLD = colors.HexColor("#C59A4A")
CREAM_2 = colors.HexColor("#FBF8F1")
WHITE = colors.white
TEXT = colors.HexColor("#071B3B")
MUTED = colors.HexColor("#536276")
GREEN = colors.HexColor("#19A05F")
RED = colors.HexColor("#D71920")
ORANGE = colors.HexColor("#F28C00")
PURPLE = colors.HexColor("#7254E8")
CYAN = colors.HexColor("#26A7C8")

styles = getSampleStyleSheet()


def _style(name, **kw):
    styles.add(ParagraphStyle(name, parent=styles["Normal"], **kw))


_style("TitleV3", fontName="Helvetica-Bold", fontSize=25, leading=30, textColor=TEXT, spaceAfter=7)
_style("SubtitleV3", fontName="Helvetica", fontSize=12, leading=16, textColor=MUTED, spaceAfter=11)
_style("H2V3", fontName="Helvetica-Bold", fontSize=15, leading=19, textColor=TEXT, spaceBefore=4, spaceAfter=6)
_style("BodyV3", fontName="Helvetica", fontSize=10.2, leading=14.2, textColor=TEXT)
_style("SmallV3", fontName="Helvetica", fontSize=8.6, leading=11.4, textColor=MUTED)
_style("TinyV3", fontName="Helvetica", fontSize=7.2, leading=9.2, textColor=MUTED)
_style("CardTitleV3", fontName="Helvetica-Bold", fontSize=10.2, leading=12.8, textColor=TEXT)
_style("LaneTitleV3", fontName="Helvetica-Bold", fontSize=10.2, leading=12.8, textColor=WHITE)
_style("BoxTitleV3", fontName="Helvetica-Bold", fontSize=9.2, leading=11.0, textColor=TEXT, alignment=TA_CENTER)
_style("BoxTextV3", fontName="Helvetica", fontSize=7.5, leading=9.2, textColor=MUTED, alignment=TA_CENTER)
_style("CoverTitleV3", fontName="Helvetica-Bold", fontSize=30, leading=35, textColor=WHITE, alignment=TA_CENTER)
_style("CoverSubV3", fontName="Helvetica", fontSize=12.5, leading=17, textColor=colors.HexColor("#E9D6A8"), alignment=TA_CENTER)
_style("PartLabel", fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=GOLD, spaceAfter=2)


def p(text, style="BodyV3"):
    return Paragraph(text, styles[style])


def page_bg(canvas, doc):
    width, height = landscape(A4)
    canvas.saveState()
    if doc.page == 1:
        canvas.setFillColor(NAVY_DARK)
        canvas.rect(0, 0, width, height, fill=1, stroke=0)
        canvas.setFillColor(NAVY_2)
        canvas.circle(width * 0.80, height * 0.42, 235, fill=1, stroke=0)
        canvas.setStrokeColor(GOLD)
        canvas.setLineWidth(2)
        canvas.arc(-80, -150, width + 160, height + 20, 20, 145)
        canvas.setFont("Helvetica", 8.5)
        canvas.setFillColor(colors.HexColor("#EAD7A4"))
        canvas.drawCentredString(width / 2, 1.2 * cm, "Document interne - Innled QR / APSYS")
    else:
        canvas.setFillColor(CREAM_2)
        canvas.rect(0, 0, width, height, fill=1, stroke=0)
        canvas.setStrokeColor(colors.HexColor("#E3D6BF"))
        canvas.line(1.1 * cm, 1.0 * cm, width - 1.1 * cm, 1.0 * cm)
        canvas.setFillColor(MUTED)
        canvas.setFont("Helvetica", 7.3)
        canvas.drawString(1.1 * cm, 0.58 * cm, "Analyse fonctionnelle et organique - Innled QR (Python, mobile Android, public miroir)")
        canvas.drawRightString(width - 1.1 * cm, 0.58 * cm, f"Page {doc.page}")
    canvas.restoreState()


def title(story, text, subtitle=None):
    story.append(p(text, "TitleV3"))
    if subtitle:
        story.append(p(subtitle, "SubtitleV3"))


def part_banner(story, label, text):
    cell = Table(
        [[p(label, "PartLabel")], [p(text, "CoverTitleV3")]],
        colWidths=[25.2 * cm],
    )
    cell.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), NAVY),
                ("LEFTPADDING", (0, 0), (-1, -1), 18),
                ("RIGHTPADDING", (0, 0), (-1, -1), 18),
                ("TOPPADDING", (0, 0), (-1, -1), 16),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 16),
                ("LINEBEFORE", (0, 0), (0, -1), 6, GOLD),
            ]
        )
    )
    story.append(Spacer(1, 3.6 * cm))
    story.append(cell)


def paragraph_block(texts, width=25.2 * cm):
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


def info_grid(items, columns=2):
    rows = []
    for i in range(0, len(items), columns):
        row = []
        for title_text, body_text, color in items[i : i + columns]:
            cell = Table([[p(title_text, "CardTitleV3")], [p(body_text, "SmallV3")]], colWidths=[12.1 * cm])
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


def table(headers, rows, widths):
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
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return t


def flow_row(steps, box_width=4.1 * cm):
    cells, widths = [], []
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
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        cells.append(cell)
        widths.append(box_width)
        if index < len(steps) - 1:
            cells.append(p("&#8594;", "BoxTitleV3"))
            widths.append(0.55 * cm)
    t = Table([cells], colWidths=widths)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    return t


def lane_diagram(lanes, lane_w=3.8 * cm, box_width=3.45 * cm):
    data = []
    for lane_title, steps in lanes:
        data.append(
            [
                Table([[p(lane_title, "LaneTitleV3")]], colWidths=[lane_w - 0.3 * cm], rowHeights=[1.4 * cm]),
                flow_row(steps, box_width=box_width),
            ]
        )
    t = Table(data, colWidths=[lane_w, 25.0 * cm - lane_w])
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
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    return t


def vertical_flow(steps, width=25.0 * cm):
    data = []
    for i, (head, body, color) in enumerate(steps):
        data.append([p(str(i + 1), "BoxTitleV3"), p(head, "CardTitleV3"), p(body, "SmallV3")])
        if i < len(steps) - 1:
            data.append(["", p("&#8595;", "BoxTitleV3"), ""])
    t = Table(data, colWidths=[1.0 * cm, 5.6 * cm, width - 6.6 * cm])
    style = [
        ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#D8CCB9")),
        ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#EDE3D3")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    row = 0
    for idx, (_h, _b, color) in enumerate(steps):
        style.append(("BACKGROUND", (0, row), (0, row), color))
        style.append(("TEXTCOLOR", (0, row), (0, row), WHITE))
        style.append(("BACKGROUND", (1, row), (-1, row), WHITE))
        if idx < len(steps) - 1:
            style.append(("BACKGROUND", (0, row + 1), (-1, row + 1), CREAM_2))
            style.append(("ALIGN", (1, row + 1), (1, row + 1), "CENTER"))
        row += 2
    t.setStyle(TableStyle(style))
    return t


def layer_stack(layers, width=25.0 * cm):
    """Pile de couches (analyse organique en couches superposees)."""
    data = []
    for name, desc, color in layers:
        data.append([p(name, "BoxTitleV3"), p(desc, "SmallV3")])
    t = Table(data, colWidths=[5.6 * cm, width - 5.6 * cm])
    style = [
        ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#D8CCB9")),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, WHITE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
    ]
    for i, (_n, _d, color) in enumerate(layers):
        style.append(("BACKGROUND", (0, i), (0, i), color))
        style.append(("TEXTCOLOR", (0, i), (0, i), WHITE))
        style.append(("BACKGROUND", (1, i), (1, i), WHITE))
    t.setStyle(TableStyle(style))
    return t


def cover(story):
    story.append(Spacer(1, 0.7 * cm))
    logo = ICONS / "innled-logo-white.png"
    if logo.exists():
        img = Image(str(logo), width=6.3 * cm, height=1.85 * cm)
        img.hAlign = "CENTER"
        story.append(img)
    story.append(Spacer(1, 0.85 * cm))
    story.append(p("Analyse fonctionnelle et organique", "CoverTitleV3"))
    story.append(Spacer(1, 0.2 * cm))
    story.append(p("Application Python FastAPI, application mobile Android et application publique miroir QR", "CoverSubV3"))
    story.append(Spacer(1, 0.8 * cm))
    story.append(
        Table(
            [
                [p("Objet", "CardTitleV3"), p("Decrire ce que fait le systeme (analyse fonctionnelle) puis comment il est construit (analyse organique).", "SmallV3")],
                [p("Perimetre", "CardTitleV3"), p("Les trois fronts : intranet qualite, application atelier Android, mini-site public de consultation QR.", "SmallV3")],
                [p("Projet", "CardTitleV3"), p("Innled QR / controle qualite APSYS, deploye en conteneurs Docker sur NAS Synology.", "SmallV3")],
            ],
            colWidths=[3.6 * cm, 13.0 * cm],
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


def build_story():
    story = []
    cover(story)

    # --- 1. Methode ---
    title(
        story,
        "1. Methode et perimetre",
        "Deux lectures complementaires du meme systeme : l'analyse fonctionnelle (le QUOI) et l'analyse organique (le COMMENT).",
    )
    story.append(
        info_grid(
            [
                ("Analyse fonctionnelle - le QUOI", "Les fonctions rendues aux utilisateurs : acteurs, cas d'usage, cycle de vie du produit, regles de gestion. Independante de la technologie.", BLUE),
                ("Analyse organique - le COMMENT", "La realisation technique : couches logicielles, composants, modele de donnees, patrons de conception, deploiement et securite.", GOLD),
                ("Trois fronts analyses", "Intranet Python FastAPI (pilotage), application mobile Android (atelier), application publique miroir (consultation QR client).", GREEN),
                ("Principe directeur", "Toute la logique metier vit cote serveur. Le mobile et le public consomment, ils ne reinventent pas les regles.", PURPLE),
            ]
        )
    )
    story.append(Spacer(1, 0.3 * cm))
    story.append(
        paragraph_block(
            [
                "Innled QR est une chaine de tracabilite et de controle qualite. On genere un numero de serie, on l'appose sur un produit, l'atelier le scanne, le serveur enregistre et fait avancer le produit etape par etape, puis une fiche publique limitee devient consultable par QR code.",
            ]
        )
    )
    story.append(PageBreak())

    # --- 2. Vue d'ensemble des 3 fronts ---
    title(story, "2. Vue d'ensemble des trois fronts", "Chaque ligne est un flux independant. Les fleches vont de gauche a droite, sans croisement.")
    story.append(
        lane_diagram(
            [
                ("Front intranet", [
                    ("Navigateur", "admin / operateur", BLUE),
                    ("FastAPI 8000", "pages HTML Jinja2", GOLD),
                    ("Services", "regles metier", CYAN),
                    ("MariaDB principale", "lecture / ecriture", GREEN),
                ]),
                ("Front mobile", [
                    ("App Android", "scan camera QR", GREEN),
                    ("API JSON", "session + CSRF", BLUE),
                    ("Services", "memes regles", CYAN),
                    ("MariaDB principale", "serial + QC", GREEN),
                ]),
                ("Front public", [
                    ("Client QR", "navigateur web", PURPLE),
                    ("FastAPI 8081", "lecture seule", BLUE),
                    ("Base miroir", "copie limitee", GREEN),
                    ("Aucun acces", "a la base interne", RED),
                ]),
            ]
        )
    )
    story.append(Spacer(1, 0.3 * cm))
    story.append(
        paragraph_block(
            [
                "Point cle : seuls l'intranet et le mobile ecrivent dans la base principale. Le front public ne fait que lire une copie reduite (base miroir) alimentee par une synchronisation a liste blanche.",
                "Cette separation est aussi une frontiere de securite : meme expose sur Internet, le public n'atteint jamais l'administration ni les donnees internes.",
            ]
        )
    )
    story.append(PageBreak())

    # ============ PARTIE A : ANALYSE FONCTIONNELLE ============
    part_banner(story, "PARTIE A", "Analyse fonctionnelle")
    story.append(PageBreak())

    # --- A1. Acteurs ---
    title(story, "A1. Acteurs et roles", "Trois roles internes hierarchises, plus l'acteur public externe.")
    story.append(
        table(
            ["Acteur", "Acces", "Ce qu'il peut faire"],
            [
                ["Superadmin", "Intranet + mobile", "Tout : utilisateurs, regles QC, champs de fiche, parametres, synchronisation miroir, fiche publique, generation de numeros."],
                ["Admin", "Intranet + mobile", "Pilotage operationnel : produits, generation de numeros, referentiel, controle qualite, corbeille - sans la gestion des utilisateurs ni la sync."],
                ["Operateur", "Mobile + intranet", "Terrain : scan, affectation des numeros, saisie des controles qualite, fin de fabrication, mise en stock et logistique."],
                ["Client / public", "Site public seul", "Consulter la fiche publique d'un produit ou d'un bundle via le QR code. Aucune ecriture, aucune authentification."],
            ],
            [4.0 * cm, 5.2 * cm, 15.8 * cm],
        )
    )
    story.append(Spacer(1, 0.3 * cm))
    story.append(
        paragraph_block(
            [
                "Les roles sont portes par le serveur (table users, valeurs superadmin / admin / operateur). La strategie RolePolicy adapte dynamiquement les categories et statuts autorises selon le role - la meme regle s'applique au web et au mobile.",
            ]
        )
    )
    story.append(PageBreak())

    # --- A2. Cartographie fonctionnelle ---
    title(story, "A2. Cartographie fonctionnelle", "Les grandes fonctions du systeme, regroupees en sept domaines metier.")
    story.append(
        info_grid(
            [
                ("F1 - Identification", "Generer des lots de numeros de serie, les exporter, imprimer les planches d'etiquettes QR Avery (logo, CE, DEEE, numero).", ORANGE),
                ("F2 - Affectation", "Scanner les numeros, verifier leur existence, affecter famille produit et sous-ensemble au lot scanne.", BLUE),
                ("F3 - Controle qualite", "Derouler des controles parametrables par produit, par etape, bloquants ou non, jusqu'a OK ou non conforme.", PURPLE),
                ("F4 - Fin de fabrication", "Renseigner date et ordre de fabrication, puis autoriser le passage en stock sous conditions.", CYAN),
                ("F5 - Logistique", "Regrouper des produits en bundle (QR de colis) ou les expedier, gerer les emplacements.", GREEN),
                ("F6 - Publication", "Choisir les champs et medias publics, synchroniser vers la base miroir, exposer la fiche QR.", GOLD),
                ("F7 - Administration", "Referentiel produits, champs de fiche, regles QC, utilisateurs, journal des bugs, parametres.", RED),
                ("Fonction transverse", "Tracabilite : chaque action importante est horodatee et journalisee (qui, quoi, quand, sur quel numero).", NAVY),
            ]
        )
    )
    story.append(PageBreak())

    # --- A3. Cycle de vie produit ---
    title(story, "A3. Cycle de vie d'un produit", "Le parcours metier complet, du numero vierge jusqu'a la fiche publique. Les statuts sont pilotes par le serveur.")
    story.append(
        vertical_flow(
            [
                ("Numero genere (Non affecte)", "Un admin genere un lot. Les numeros existent en base mais ne sont rattaches a aucun produit et ne sont pas en stock.", ORANGE),
                ("Appose physique du QR", "Hors logiciel : l'etiquette QR est imprimee et collee sur le produit fabrique.", GOLD),
                ("Scan et affectation", "L'operateur scanne le lot, le serveur verifie l'existence des numeros, puis l'operateur choisit famille et sous-ensemble.", BLUE),
                ("Controle qualite (en cours)", "Le serveur renvoie les etapes QC du produit. Tant que tout n'est pas OK, le produit reste en controle.", PURPLE),
                ("Non conforme (si echec bloquant)", "Un controle bloquant en echec bascule le produit en Non conforme : il ne peut pas avancer.", RED),
                ("Fiche fin fabrication", "QC OK : le produit passe en fiche fin fabrication, ou l'on saisit date et ordre de fabrication.", CYAN),
                ("Mise en stock", "Sous conditions (QC OK, fiche remplie), le produit prend l'emplacement Stock.", GREEN),
                ("Logistique puis publication", "Bundle ou expedition cote logistique ; en parallele, publication controlee vers le miroir pour la fiche QR publique.", GOLD),
            ]
        )
    )
    story.append(PageBreak())

    # --- A4. Fonctions intranet ---
    title(story, "A4. Fonctions de l'intranet (poste de pilotage)", "Un module par domaine. C'est l'outil complet de l'administration.")
    story.append(
        table(
            ["Module", "Role pour l'utilisateur", "Donnees principales"],
            [
                ["Accueil / Dashboard", "Vue rapide, focus du jour, activite recente, progression des produits.", "Serial_Number, logs_produits, controles_qualite."],
                ["Produits", "Recherche, filtres, fiche, modification, colonnes personnalisables, corbeille.", "Serial_Number, familles, sous-ensembles, champs."],
                ["Controle qualite", "Liste a controler / controles, saisie multi-etapes, nettoyage des tests.", "controles_qualite, quality_control_rules."],
                ["Fin fabrication", "Saisie date + ordre de fabrication, passage en stock conditionne.", "Serial_Number, champs fin de production."],
                ["Logistique", "Constitution de bundles, expedition, emplacements.", "bundles, bundle_items, Serial_Number."],
                ["Generateur de numeros", "Creation de lots, export de generation, planches d'etiquettes QR.", "serial_generations, serial_generation_items."],
                ["Referentiel / champs / regles QC", "Familles, sous-ensembles, champs de fiche, regles de controle.", "product_families, sous_ensemble_produit, custom_fields."],
                ["Fiche publique / Sync SQL", "Choix des champs et medias publics, URL publique, synchronisation miroir.", "app_settings, base miroir, assets publics."],
                ["Utilisateurs / Journal des bugs", "Comptes et roles ; suivi des exceptions applicatives.", "users, error_logs."],
            ],
            [4.8 * cm, 11.6 * cm, 8.6 * cm],
        )
    )
    story.append(PageBreak())

    # --- A5. Fonctions mobile ---
    title(story, "A5. Fonctions de l'application mobile (atelier)", "Le mobile guide l'operateur dans une suite logique, sans exposer toute l'administration.")
    story.append(
        lane_diagram(
            [
                ("Scan par lot", [
                    ("Camera", "lecture QR", GREEN),
                    ("Liste locale", "lot en memoire", GOLD),
                    ("Verifier", "existence SQL", BLUE),
                    ("Ecarter", "numero inconnu", RED),
                ]),
                ("Affectation", [
                    ("Lot valide", "numeros OK", GREEN),
                    ("Famille", "produit", GOLD),
                    ("Sous-ensemble", "element", GOLD),
                    ("Enregistrer", "scan/save", BLUE),
                ]),
                ("Qualite", [
                    ("Etape 1", "controles", PURPLE),
                    ("OK / KO", "bloquant ?", RED),
                    ("Suivante", "si existe", PURPLE),
                    ("Fin", "fiche fab.", GREEN),
                ]),
                ("Logistique", [
                    ("Scan logistique", "statut verifie", CYAN),
                    ("Bundle", "ou expedier", GOLD),
                    ("Stock", "emplacement", GREEN),
                    ("Export", "vers le site", BLUE),
                ]),
            ]
        )
    )
    story.append(Spacer(1, 0.25 * cm))
    story.append(
        paragraph_block(
            [
                "Le mobile ne detient pas la verite definitive : il conserve temporairement le lot scanne pour accompagner l'operateur, puis envoie chaque decision au serveur, qui controle les droits et applique les memes regles que le site web.",
                "Le controle qualite mobile ne propose plus le stock direct : un produit OK est renvoye vers la fiche fin fabrication de l'intranet, garantissant un parcours unique.",
            ]
        )
    )
    story.append(PageBreak())

    # --- A6. Fonctions publiques + A7 regles ---
    title(story, "A6. Fonction publique et regles de gestion cles", "Ce que voit le client, et les regles non negociables du systeme.")
    story.append(
        lane_diagram(
            [
                ("Consultation", [
                    ("Scan QR", "client externe", PURPLE),
                    ("Redirection", "produit / bundle", BLUE),
                    ("Fiche publique", "champs limites", GREEN),
                    ("Medias", "photo / doc / SAV", GOLD),
                ]),
            ]
        )
    )
    story.append(Spacer(1, 0.3 * cm))
    story.append(
        table(
            ["Regle de gestion", "Enonce"],
            [
                ["Pas de stock sans qualite", "Un produit ne passe en stock que si tous les controles bloquants sont OK ET la fiche fin fabrication (date + ordre) est remplie."],
                ["Controle bloquant", "Un controle bloquant en echec fait basculer le produit en Non conforme et interdit l'avancement."],
                ["Numero inconnu ecarte", "Au scan, tout numero absent de la base est ecarte du lot et signale a l'operateur."],
                ["Reaffectation = reset QC", "Changer le produit d'un numero deja affecte reinitialise son controle qualite."],
                ["Publication a liste blanche", "Seuls les champs explicitement autorises par le superadmin sont copies vers la base miroir publique."],
                ["Article non cree = alerte", "Le choix Article non cree ne lance pas de QC : il remonte une alerte aux administrateurs."],
            ],
            [6.2 * cm, 18.8 * cm],
        )
    )
    story.append(PageBreak())

    # ============ PARTIE B : ANALYSE ORGANIQUE ============
    part_banner(story, "PARTIE B", "Analyse organique")
    story.append(PageBreak())

    # --- B1. Architecture en couches ---
    title(story, "B1. Architecture en couches", "L'intranet suit une Clean Architecture legere : chaque couche ne connait que la couche directement inferieure.")
    story.append(
        layer_stack(
            [
                ("Presentation", "Templates Jinja2 (app/templates) + CSS/JS + PWA (manifest, service worker). Rendu HTML pour le navigateur.", BLUE),
                ("Routes", "app/web/routes (pages HTML) et app/api/routes (JSON mobile). Point d'entree HTTP, validation, reponses.", GOLD),
                ("Services metier", "app/domain/services : ProductImportService, RolePolicy, SerialService, MirrorSyncService, ProductLogger. Regles partagees web + mobile.", PURPLE),
                ("Repositories", "app/domain/repositories : acces SQL parametre derriere des interfaces Abstract*Repository (DIP).", ORANGE),
                ("Modele de donnees", "app/domain/models : mapping SQLAlchemy 2.0 des 18 tables MariaDB.", CYAN),
                ("Base SQL", "MariaDB 11.4 - base principale apsys_qr ; base miroir apsys_qr_mirror pour le public.", GREEN),
            ]
        )
    )
    story.append(Spacer(1, 0.25 * cm))
    story.append(
        paragraph_block(
            [
                "Les services dependent des interfaces de repository (app/domain/repositories/base.py), pas des implementations concretes : c'est l'inversion de dependance (DIP) qui rend la logique testable et la base remplacable.",
            ]
        )
    )
    story.append(PageBreak())

    # --- B2. Cartographie des composants ---
    title(story, "B2. Cartographie des composants", "Deux applications FastAPI distinctes partagent le code metier mais pas les acces base.")
    story.append(
        lane_diagram(
            [
                ("Intranet", [
                    ("app.main:app", "port 8000", BLUE),
                    ("web + api routes", "HTML + JSON", GOLD),
                    ("services / repos", "metier", PURPLE),
                    ("apsys_qr", "base complete", GREEN),
                ]),
                ("Mobile", [
                    ("APK Android", "Kotlin / XML", GREEN),
                    ("Retrofit", "OkHttp + cookies", BLUE),
                    ("/api/mobile/*", "24 endpoints", GOLD),
                    ("app.main", "memes services", PURPLE),
                ]),
                ("Public", [
                    ("app.public_main", "port 8081", BLUE),
                    ("public_mirror", "lecture seule", CYAN),
                    ("apsys_qr_mirror", "copie limitee", GREEN),
                    ("Cloisonne", "pas d'app interne", RED),
                ]),
                ("Synchro", [
                    ("MirrorSyncService", "tache de fond", PURPLE),
                    ("liste blanche", "champs autorises", GOLD),
                    ("ecrit le miroir", "1x / 24h + manuel", BLUE),
                    ("app_settings", "configuration", GREEN),
                ]),
            ]
        )
    )
    story.append(Spacer(1, 0.25 * cm))
    story.append(
        paragraph_block(
            [
                "app.main:app (intranet, port 8000) monte les routes web et api, les middlewares de securite, la boucle de synchronisation miroir et la gestion centralisee des erreurs. app.public_main:app (port 8081) ne monte aucune route interne et se connecte uniquement au moteur SQL miroir en lecture.",
            ]
        )
    )
    story.append(PageBreak())

    # --- B3. Modele de donnees ---
    title(story, "B3. Modele de donnees - table centrale Serial_Number", "18 tables MariaDB. Serial_Number est la fiche pivot ; tout gravite autour.")
    story.append(
        table(
            ["Table", "Role", "Relations cles"],
            [
                ["Serial_Number", "Fiche d'un numero : produit, sous-ensemble, statut, emplacement, client, dates, commentaire, audit.", "FK product_families, sous_ensemble_produit, users."],
                ["product_families", "Familles produit : Muza, Technopar 4, Eve...", "1 famille - N sous-ensembles."],
                ["sous_ensemble_produit", "Sous-ensembles fabriques : Caisson Muza, Tete T4...", "FK product_families (family_id)."],
                ["product_custom_fields / _values", "Champs configurables de fiche et leur valeur par numero (general / fin prod / logistique).", "values relie Serial_Number et custom_fields."],
                ["controles_qualite", "Resultat QC par numero : etapes, details JSON, statut.", "1 ligne par serial."],
                ["quality_control_rules", "Regles QC parametrees par produit / sous-ensemble, etape, bloquant.", "FK families et sous_ensemble_produit."],
                ["bundles / bundle_items", "Colis logistique (QR propre) et produits qu'il contient.", "bundle_items - product_serial."],
                ["serial_generations / _items", "Historique des lots de numeros generes.", "items - generation."],
                ["logs_produits / error_logs", "Audit metier (qui/quoi/quand) et journal des bugs applicatifs.", "FK Serial_Number, users."],
                ["users / app_settings / demandes_sav", "Comptes et roles ; parametres cle-valeur ; demandes SAV publiques.", "app_settings pilote la publication."],
            ],
            [4.6 * cm, 12.4 * cm, 8.0 * cm],
        )
    )
    story.append(PageBreak())

    # --- B4. Patrons de conception ---
    title(story, "B4. Patrons de conception", "Des choix volontairement simples et explicites, inspires de Refactoring.Guru.")
    story.append(
        info_grid(
            [
                ("Repository", "Tout le SQL est isole derriere ProductRepository, CategoryRepository, BundleRepository... Les requetes sont parametrees (anti-injection).", ORANGE),
                ("Service layer", "Les regles (import, ecriture mobile, audit, generation, synchro) vivent dans des services reutilises par le web et l'API.", PURPLE),
                ("Strategy", "RolePolicy adapte categories et statuts autorises selon le role, sans dupliquer la logique par ecran.", BLUE),
                ("Facade", "Les routes FastAPI consomment des services propres au lieu de connaitre toutes les tables.", CYAN),
                ("DIP / interfaces", "Les services dependent des Abstract*Repository (base.py), pas des classes concretes : testable, remplacable.", GREEN),
                ("Isolation publique", "public_main ne charge pas les routes intranet et n'accede jamais a la base principale : separation par construction.", RED),
            ]
        )
    )
    story.append(PageBreak())

    # --- B5. Organique intranet ---
    title(story, "B5. Realisation de l'intranet (FastAPI)", "app/main.py assemble l'application et son cycle de vie.")
    story.append(
        table(
            ["Element technique", "Role"],
            [
                ["Middlewares", "SecurityHeaders, PrivateNetwork (reseaux autorises), SessionMiddleware (cookie signe), TrustedHost, CORS restreint GET/POST."],
                ["Lifespan", "Au demarrage : verification/auto-migration du schema QC, puis lancement de la boucle de synchronisation miroir en tache de fond."],
                ["Boucle miroir", "_mirror_sync_loop : premiere passe apres 60 s puis toutes les 24 h ; n'interrompt jamais l'app en cas d'erreur."],
                ["request_id", "Chaque requete recoit un identifiant unique, expose en en-tete X-Request-ID et injecte dans les logs."],
                ["Gestion d'erreurs", "Handlers ApiError / HTTPException / Exception : JSON pour /api, texte pour le web ; persistance redactee dans error_logs."],
                ["Healthcheck", "/health teste la base (SELECT 1) et renvoie la version ; utilise par Docker."],
            ],
            [5.6 * cm, 19.4 * cm],
        )
    )
    story.append(PageBreak())

    # --- B6. Organique mobile ---
    title(story, "B6. Realisation de l'application mobile (Android natif)", "Application Kotlin XML-native, orientee atelier, qui delegue toute la logique au serveur.")
    story.append(
        table(
            ["Composant", "Technologie / role"],
            [
                ["MainActivity.kt", "Ecran unique et workflow operateur (scan, verification, affectation, QC, fin fabrication, logistique) en vues XML natives."],
                ["QrAnalyzer.kt", "Analyse camera temps reel des QR codes (CameraX), conservation du dernier zoom par pincement."],
                ["ApsysApi.kt", "Contrat Retrofit : 24 endpoints /api/mobile/* et leurs DTO (Gson)."],
                ["ApiClient.kt", "OkHttp + Retrofit + Gson ; JavaNetCookieJar conserve la session ; intercepteur qui deballe les enveloppes JSON."],
                ["Variantes de build", "debug (URL configurable) et intranetRelease (URL verrouillee sur le NAS, HTTP clair autorise via network_security_config)."],
                ["Version", "versionName 0.9.22 / versionCode 32. Les correctifs serveur ne necessitent pas de reconstruire l'APK."],
            ],
            [5.0 * cm, 20.0 * cm],
        )
    )
    story.append(Spacer(1, 0.25 * cm))
    story.append(
        paragraph_block(
            [
                "Le mobile s'authentifie par session (cookie) comme le navigateur et envoie le jeton CSRF sur les ecritures. Il partage ainsi exactement les memes services metier et les memes regles que l'intranet : il n'existe pas de seconde logique cote terminal.",
            ]
        )
    )
    story.append(PageBreak())

    # --- B7. API mobile ---
    title(story, "B7. Contrat d'API mobile", "Les routes JSON qui relient Android a FastAPI (extrait des 24 endpoints).")
    story.append(
        table(
            ["Endpoint", "Usage mobile", "Effet serveur"],
            [
                ["POST /api/mobile/login", "Connexion operateur / admin.", "Cree la session, renvoie le contexte et le jeton CSRF."],
                ["GET /api/mobile/scan/check", "Verifier un numero scanne.", "Existence, affectation, prochaine action a effectuer."],
                ["POST /api/mobile/scan/save", "Enregistrer l'affectation d'un lot.", "Met a jour Serial_Number (produit, sous-ensemble, user)."],
                ["GET /api/mobile/dashboard", "Charger la vue rapide.", "Statistiques, produits a controler, contexte utilisateur."],
                ["GET/POST /api/mobile/quality", "Charger / enregistrer les controles.", "Renvoie les regles QC, avance l'etape, met a jour le statut."],
                ["POST /api/mobile/product/save", "Saisir une fiche produit.", "Upsert produit ; passage stock soumis aux regles serveur."],
                ["POST /api/mobile/bundle/create + /ship", "Constituer un bundle / expedier.", "Cree le colis (QR) ou met l'emplacement a Expedie."],
                ["GET/POST /api/mobile/serials/*", "Generer, gerer, exporter des numeros (admin).", "Generation, corbeille, export XLS, etiquettes."],
            ],
            [7.0 * cm, 8.6 * cm, 9.4 * cm],
        )
    )
    story.append(PageBreak())

    # --- B8. Securite ---
    title(story, "B8. Securite multi-niveaux", "La protection repose sur plusieurs barrieres independantes plutot qu'une seule.")
    story.append(
        table(
            ["Niveau", "Protection", "Benefice"],
            [
                ["Reseau", "Intranet limite aux reseaux autorises (PrivateNetworkMiddleware) ; public expose via reverse proxy HTTPS.", "Le port d'administration n'est jamais ouvert a Internet."],
                ["Application", "Sessions signees, roles, CSRF, TrustedHost, security headers, rate limiting des routes publiques.", "Bloque les actions non autorisees et les attaques classiques."],
                ["Base SQL", "Comptes separes : application interne (RW), synchronisation miroir, lecteur public (RO).", "Le public ne peut ni ecrire ni lire la base principale."],
                ["Donnees", "Liste blanche des champs publics ; aucune publication automatique des logs ou secrets.", "Seules les informations choisies sont exposees."],
                ["Observabilite", "logs_produits (audit metier) et error_logs (exceptions redactees, request_id).", "On sait qui a fait quoi, et on diagnostique les incidents."],
            ],
            [3.8 * cm, 11.0 * cm, 10.2 * cm],
        )
    )
    story.append(PageBreak())

    # --- B9. Deploiement ---
    title(story, "B9. Deploiement sur NAS Synology", "Conteneurs Docker. Le code est integre a l'image (COPY + pip install), donc toute mise a jour exige un rebuild.")
    story.append(
        lane_diagram(
            [
                ("Intranet", [
                    ("apsys-qr-app", "FastAPI 8000", BLUE),
                    ("apsys-qr-db", "MariaDB 11.4", ORANGE),
                    ("volumes", "backups + logs", GREEN),
                    ("healthcheck", "/health", CYAN),
                ]),
                ("Public", [
                    ("apsys-qr-public", "FastAPI 8081", BLUE),
                    ("reverse proxy", "Synology HTTPS", GOLD),
                    ("DNS", "domaine / No-IP", PURPLE),
                    ("fiche QR", "/product?sn=", GREEN),
                ]),
                ("Mise a jour", [
                    ("tar du code", "scp vers /tmp", ORANGE),
                    ("sudo mv", "dossier projet", GOLD),
                    ("compose build", "image neuve", BLUE),
                    ("up -d", "recreate", GREEN),
                ]),
            ]
        )
    )
    story.append(Spacer(1, 0.3 * cm))
    story.append(
        table(
            ["Verification", "Commande type"],
            [
                ["Version deployee", "sudo docker compose exec apsys-qr python -c \"import app; print(app.__version__)\""],
                ["Intranet", "curl http://127.0.0.1:8000/health"],
                ["Public miroir", "curl http://127.0.0.1:8081/health"],
                ["Logs intranet", "sudo docker compose logs --tail=160 apsys-qr"],
            ],
            [5.6 * cm, 19.4 * cm],
        )
    )
    story.append(PageBreak())

    # --- Synthese ---
    title(story, "Synthese : du fonctionnel a l'organique", "Chaque grande fonction se traduit par des composants techniques precis.")
    story.append(
        table(
            ["Fonction (le QUOI)", "Realisation (le COMMENT)"],
            [
                ["Identifier les produits", "Generateur de numeros, serial_generations, module labels.py (etiquettes QR Avery L6008)."],
                ["Affecter au scan", "App Android (CameraX) + /api/mobile/scan/* + ProductRepository + Serial_Number."],
                ["Controler la qualite", "quality_control_rules + controles_qualite + services QC (etapes, bloquant), partages web/mobile."],
                ["Fin fabrication et stock", "Statuts metier (constants.py) + regles serveur conditionnant l'emplacement Stock."],
                ["Logistique", "bundles / bundle_items + endpoints bundle/ship + QR de colis J8165."],
                ["Publier sans exposer", "MirrorSyncService (liste blanche) + base apsys_qr_mirror + app.public_main (lecture seule, port 8081)."],
                ["Administrer et tracer", "Modules intranet + RolePolicy + logs_produits + error_logs + journal des bugs."],
            ],
            [8.0 * cm, 17.0 * cm],
        )
    )
    story.append(Spacer(1, 0.3 * cm))
    story.append(
        info_grid(
            [
                ("Forces fonctionnelles", "Parcours unique et guide, regles qualite non contournables, tracabilite complete, fiche publique maitrisee.", GREEN),
                ("Forces organiques", "Couches separees, code metier partage web/mobile, isolation stricte du public, deploiement conteneurise supervise.", BLUE),
                ("Evolutivite", "Ajout de produits, champs de fiche, regles QC et medias publics sans refonte : tout est parametre en base.", GOLD),
                ("Points de vigilance", "Le rebuild d'image est obligatoire a chaque mise a jour ; la session mobile/web doit rester l'unique source de verite.", ORANGE),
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
        title="Analyse fonctionnelle et organique - Innled QR",
        author="Innled / APSYS",
    )
    doc.build(build_story(), onFirstPage=page_bg, onLaterPages=page_bg)
    print(OUTPUT)


if __name__ == "__main__":
    build_pdf()
