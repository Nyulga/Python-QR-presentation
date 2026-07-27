"""Garde-fou anti-rechute : AUCUN contrôle de nom de rôle dans une condition d'accès.

Pourquoi ce fichier existe
--------------------------
Le PO a coché « Générer des numéros de série » (``series.generer``) sur le rôle
``operateur``, s'est connecté… et la fonction n'est pas apparue. Cause :
``app/templates/base.html`` testait ``user.role in ["superadmin", "admin"]``. La
ROUTE était bien gardée par la permission ; c'est le LIEN qui n'existait pas. Un
rôle sur mesure ne l'aurait jamais vu, quoi qu'on y coche.

C'est un défaut de **promesse** : toute la gouvernance RBAC repose sur « une
permission cochée produit la fonction ». Chaque contrôle en dur qui subsiste est
un endroit où cette promesse est fausse — et le PO ne peut pas le savoir sans
essayer. Ce test échoue AVANT que le PO ne s'en aperçoive.

La règle
--------
Un contrôle sur ``superadmin`` est une **garde d'autorité** (racine d'autorité,
pas une permission : dernier superadmin, auto-enfermement, attribution du rôle).
Un contrôle sur ``admin`` ou ``operateur`` est un **bug**.

Formes syntaxiques couvertes (le point critique)
------------------------------------------------
Une recherche sur la seule forme ``role ==`` est passée à côté de
``user.role in [...]`` lors du cadrage — d'où le bug du PO. Ce test balaye
DÉLIBÉRÉMENT plusieurs formes :

Python (``app/web/**``, ``app/api/**``) :
  1. ``role == "admin"`` / ``role != "admin"`` (et ``.role``, ``user.role``…)
  2. ``role in ("admin", ...)`` / ``role in ["admin", ...]`` / ``role in {...}``
  3. ``role not in (...)``
  4. ``"admin" == ...role`` (comparaison inversée)
  5. tout usage de ``ADMIN_ROLES`` / ``SCAN_ROLES``

Jinja (``app/templates/**``) : les mêmes formes à l'intérieur d'un ``{% if %}``
/ ``{% elif %}``, guillemets simples ou doubles.

Le message d'échec dit quoi faire : remplacer par ``user_can("<permission>")``
(gabarit) ou ``require_web_user(..., permission="<permission>")`` /
``user_has_permission(...)`` (route).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

APP_ROOT = Path(__file__).resolve().parents[1] / "app"

# Noms de rôles NON-superadmin dont la présence dans une condition est un défaut.
# ``superadmin`` est volontairement absent : c'est une garde d'autorité légitime.
FORBIDDEN_ROLE_NAMES: tuple[str, ...] = ("admin", "operateur")

# Les tuples historiques : leur simple usage dans une route ou un gabarit ramène
# le défaut, quelle que soit la syntaxe de comparaison employée ensuite.
FORBIDDEN_ROLE_TUPLES: tuple[str, ...] = ("ADMIN_ROLES", "SCAN_ROLES")

# ``\b(?<!super)admin\b`` : ``admin`` mais jamais ``superadmin``. Le lookbehind est
# indispensable — sans lui, chaque garde superadmin légitime déclencherait le test
# et l'allowlist deviendrait si longue qu'elle ne protégerait plus rien.
_ROLE_ALTERNATION = "|".join(f"(?<!super){name}" for name in FORBIDDEN_ROLE_NAMES)
_QUOTED_ROLE = rf"""['"](?:{_ROLE_ALTERNATION})['"]"""

# --- Formes syntaxiques recherchées ------------------------------------------
# Chaque motif porte un libellé : il apparaît dans le message d'échec pour dire
# à la personne QUELLE forme a été détectée.
SYNTAX_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "comparaison directe (role == \"admin\" / role != \"admin\")",
        re.compile(rf"""\brole\s*[!=]=\s*{_QUOTED_ROLE}"""),
    ),
    (
        "comparaison inversée (\"admin\" == ....role)",
        re.compile(rf"""{_QUOTED_ROLE}\s*[!=]=\s*\w*\.?\brole\b"""),
    ),
    (
        "appartenance (role in [...] / (...) / {{...}})",
        # Le littéral peut s'étendre sur plusieurs lignes : on borne à la
        # fermeture du conteneur, sans traverser un autre littéral de rôle.
        re.compile(rf"""\brole\s+(?:not\s+)?in\s*[\[({{][^\])}}]*{_QUOTED_ROLE}"""),
    ),
    (
        "tuple de rôles historique (ADMIN_ROLES / SCAN_ROLES)",
        re.compile(rf"""\b(?:{"|".join(FORBIDDEN_ROLE_TUPLES)})\b"""),
    ),
)

# --- Périmètre balayé ---------------------------------------------------------
SCANNED_TREES: tuple[tuple[Path, str], ...] = (
    (APP_ROOT / "templates", "*.html"),
    (APP_ROOT / "web", "*.py"),
    (APP_ROOT / "api", "*.py"),
)

# --- ALLOWLIST -----------------------------------------------------------------
# Une entrée = (chemin relatif à ``app/``, fragment de ligne, RAISON).
# Chaque exception porte la raison de son existence : une allowlist sans motif
# redevient un trou. Ajouter une entrée est une DÉCISION, pas une formalité —
# si la raison n'est pas « c'est une garde d'autorité superadmin » ou « ce n'est
# pas une condition d'accès », c'est probablement un bug qu'il faut corriger.
ALLOWLIST: tuple[tuple[str, str, str], ...] = (
    (
        "templates/users/index.html",
        "{% elif row.role == 'admin' %}pg-chip-warn",
        # COSMÉTIQUE : couleur de la pastille de rôle dans la liste des comptes.
        # Aucune décision d'accès — la pastille est déjà rendue, on ne fait que
        # choisir sa classe CSS. Rien n'est montré ni caché par ce test.
        "Couleur de pastille (CSS), pas une condition d'accès.",
    ),
)


def _iter_scanned_files() -> list[Path]:
    files: list[Path] = []
    for root, glob in SCANNED_TREES:
        files.extend(sorted(path for path in root.rglob(glob) if path.is_file()))
    return files


def _is_allowlisted(relative_path: str, line: str) -> bool:
    return any(
        entry_path == relative_path and fragment in line
        for entry_path, fragment, _reason in ALLOWLIST
    )


def _jinja_condition_lines(text: str) -> set[int]:
    """Numéros (1-indexés) des lignes portant un ``{% if %}`` / ``{% elif %}``.

    Dans un gabarit, seul ce qui est DANS une condition décide de l'affichage ;
    un nom de rôle affiché comme donnée (``{{ user.role }}``) est légitime.
    """

    condition_lines: set[int] = set()
    for match in re.finditer(r"\{%-?\s*(?:el)?if\b.*?%\}", text, flags=re.DOTALL):
        start = text.count("\n", 0, match.start()) + 1
        end = text.count("\n", 0, match.end()) + 1
        condition_lines.update(range(start, end + 1))
    return condition_lines


def _violations() -> list[tuple[str, int, str, str]]:
    """(chemin relatif, n° de ligne, libellé de forme, ligne) pour chaque défaut."""

    found: list[tuple[str, int, str, str]] = []
    for path in _iter_scanned_files():
        relative_path = path.relative_to(APP_ROOT).as_posix()
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        jinja_conditions = _jinja_condition_lines(text) if path.suffix == ".html" else None

        for number, line in enumerate(lines, start=1):
            if jinja_conditions is not None and number not in jinja_conditions:
                continue  # gabarit : hors condition = affichage, pas un accès
            stripped = line.strip()
            # Un commentaire ne garde rien. Les commentaires de ce lot CITENT
            # justement ``ADMIN_ROLES`` pour expliquer ce qui a été remplacé.
            if stripped.startswith("#") or stripped.startswith("{#"):
                continue
            if _is_allowlisted(relative_path, line):
                continue
            for label, pattern in SYNTAX_PATTERNS:
                if pattern.search(line):
                    found.append((relative_path, number, label, stripped))
                    break
    return found


def test_no_role_name_in_access_conditions():
    """Aucun nom de rôle non-superadmin ne décide d'un accès (routes + gabarits)."""

    violations = _violations()
    if violations:
        details = "\n".join(
            f"  - app/{path}:{number} [{label}]\n      {line}"
            for path, number, label, line in violations
        )
        pytest.fail(
            "Contrôle de NOM DE RÔLE détecté dans une condition d'accès :\n"
            f"{details}\n\n"
            "Un nom de rôle ne décide de rien : une permission cochée doit produire "
            "la fonction, sinon un rôle sur mesure ne la verra jamais.\n"
            "  • gabarit : remplacez par  {% if user_can(\"<permission>\") %}\n"
            "  • route web : require_web_user(request, db, permission=\"<permission>\")\n"
            "  • route API : require_api_user(request, db, permission=\"<permission>\")\n"
            "               ou user_has_permission(request, db, user, \"<permission>\")\n"
            "Les permissions déclarées sont dans app/domain/permissions.py.\n"
            "Une garde d'AUTORITÉ superadmin (dernier superadmin, auto-enfermement, "
            "attribution du rôle superadmin) reste légitime et n'est pas concernée ; "
            "si votre cas n'en est pas une, corrigez plutôt que d'allonger l'ALLOWLIST."
        )


# --- Le test doit VRAIMENT détecter : preuve par les formes syntaxiques -------
# Sans ces cas, un motif cassé donnerait une suite verte et une fausse assurance
# — exactement ce qui s'est produit lors du cadrage (recherche sur ``role ==``
# seule, qui a laissé passer ``user.role in [...]``).

DETECTED_SAMPLES: tuple[tuple[str, str], ...] = (
    ("comparaison directe", 'if user.role == "admin":'),
    ("comparaison directe, guillemets simples", "if role == 'operateur':"),
    ("différence", 'if user.role != "admin":'),
    ("comparaison inversée", 'if "admin" == user.role:'),
    ("appartenance, liste", '{% if user.role in ["superadmin", "admin"] %}'),
    ("appartenance, tuple", 'if user.role in ("superadmin", "admin"):'),
    ("appartenance, ensemble", 'if role in {"admin", "operateur"}:'),
    ("non-appartenance", "if role not in ['admin', 'operateur']:"),
    ("tuple historique ADMIN_ROLES", "if user.role in ADMIN_ROLES:"),
    ("tuple historique SCAN_ROLES", "if role not in SCAN_ROLES:"),
    ("opérateur seul", '{% if user.role == "operateur" %}'),
)

IGNORED_SAMPLES: tuple[tuple[str, str], ...] = (
    ("garde d'autorité superadmin", 'if user.role != SUPERADMIN_ROLE:'),
    ("garde d'autorité superadmin, littéral", 'if target.role == "superadmin":'),
    ("garde d'autorité superadmin, Jinja", "{% if row.role != \"superadmin\" %}"),
    ("appel par permission", 'if user_can("series.generer"):'),
    ("affichage du rôle", "{{ user.role }}"),
    ("nom de route contenant admin", '@router.get("/admin", name="admin")'),
    ("clé de page nommée admin", 'page_name = str(page or "admin").strip()'),
    ("valeur par défaut de formulaire", 'role = str(form.get("role", "operateur"))'),
)


@pytest.mark.parametrize(
    "label,sample", DETECTED_SAMPLES, ids=[case[0] for case in DETECTED_SAMPLES]
)
def test_guard_detects_every_syntactic_form(label, sample):
    assert any(pattern.search(sample) for _label, pattern in SYNTAX_PATTERNS), (
        f"Forme NON détectée ({label}) : {sample!r}. Le garde-fou donnerait une "
        "fausse assurance — complétez SYNTAX_PATTERNS."
    )


@pytest.mark.parametrize(
    "label,sample", IGNORED_SAMPLES, ids=[case[0] for case in IGNORED_SAMPLES]
)
def test_guard_ignores_legitimate_code(label, sample):
    assert not any(pattern.search(sample) for _label, pattern in SYNTAX_PATTERNS), (
        f"Faux positif ({label}) : {sample!r}. Un garde-fou qui crie à tort finit "
        "par être désactivé — resserrez SYNTAX_PATTERNS."
    )


# --- L'allowlist elle-même doit rester honnête -------------------------------


def test_allowlist_entries_still_match_something():
    """Une entrée d'allowlist qui ne correspond plus à rien est une exception
    fantôme : elle survit aux refactos et couvre un jour une VRAIE violation."""

    for entry_path, fragment, reason in ALLOWLIST:
        path = APP_ROOT / entry_path
        assert path.is_file(), f"Allowlist : {entry_path} n'existe plus (entrée à retirer)."
        assert fragment in path.read_text(encoding="utf-8"), (
            f"Allowlist : le fragment {fragment!r} est introuvable dans {entry_path} "
            f"(raison enregistrée : {reason}). Retirez l'entrée devenue inutile."
        )


def test_allowlist_stays_short_and_documented():
    """Chaque exception porte une raison écrite, et l'allowlist reste courte :
    au-delà, ce n'est plus une exception mais une pratique."""

    for entry_path, fragment, reason in ALLOWLIST:
        assert entry_path and fragment, "Entrée d'allowlist incomplète."
        assert len(reason) > 20, f"Raison trop vague pour {entry_path} : {reason!r}."
    assert len(ALLOWLIST) <= 5, (
        "L'allowlist du garde-fou RBAC dépasse 5 entrées : ce n'est plus une "
        "exception mais une pratique. Corrigez le code plutôt que la liste."
    )


# --- Le périmètre balayé doit rester réel ------------------------------------


def test_scanned_trees_are_not_empty():
    """Un chemin renommé viderait le balayage sans faire échouer le test — le
    garde-fou passerait alors au vert en ne regardant plus rien."""

    for root, glob in SCANNED_TREES:
        assert root.is_dir(), f"Arbre balayé introuvable : {root}"
        assert any(root.rglob(glob)), f"Aucun fichier {glob} sous {root}"
    assert len(_iter_scanned_files()) > 50, "Balayage anormalement pauvre."


def test_menu_entries_of_the_po_defect_are_permission_driven():
    """Le défaut d'origine, vérifié nommément : les entrées « Générer » et
    « Facturation » de la barre de navigation suivent une PERMISSION."""

    base_html = (APP_ROOT / "templates" / "base.html").read_text(encoding="utf-8")
    for href, permission in (
        ("/serials/generate", "series.generer"),
        ("/facturation", "facturation.gerer"),
        ("/serials/manage", "produits.corbeille"),
    ):
        anchor = base_html.index(f'href="{href}"')
        # La condition qui gouverne le lien est le dernier ``{% if %}`` avant lui.
        preceding = base_html[:anchor]
        last_if = preceding.rindex("{% if ")
        condition = preceding[last_if:]
        assert f'user_can("{permission}")' in condition, (
            f"L'entrée de menu {href} n'est pas gouvernée par {permission!r} : "
            f"condition trouvée = {condition.strip()!r}"
        )
