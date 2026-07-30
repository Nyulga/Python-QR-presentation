"""``docs/SAV_RMA.md`` ne doit jamais mentir sur le code (lot G / S7).

Pourquoi ce fichier existe
--------------------------
La documentation du module SAV porte trois tableaux de référence : la matrice des
transitions, les résolutions de clôture et la carte des permissions. Un tableau
recopié à la main devient faux à la première évolution du code, et **personne ne
le sait** — alors que quelqu'un s'y fie. Une matrice de transitions fausse est
plus nuisible qu'une matrice absente.

Ce test lit le Markdown, reconstruit chaque tableau et le compare à la source de
vérité du code, **DANS LES DEUX SENS** : aucune ligne oubliée, aucune valeur
inventée.

Sources de vérité
-----------------
- transitions : ``ALLOWED_TRANSITIONS`` (``app/domain/rma/state_machine.py``) —
  la vue publique UNIQUE, où l'annulation et la réouverture sont déjà fusionnées.
  ⚠️ **Jamais ``_NOMINAL_TRANSITIONS``** : lire la table nominale ferait rater
  exactement ce que la fusion ajoute (les dix flèches vers ``CANCELLED`` et la
  réouverture ``CLOSED → UNDER_DIAGNOSIS``).
- nature terminal/actif : ``is_terminal`` (même module) ;
- libellés et résolutions : ``app/domain/rma/constants.py`` ;
- permissions et défauts par rôle : ``app/domain/permissions.py``.

Format attendu dans le Markdown
-------------------------------
Chaque tableau est encadré par deux commentaires HTML ``<!-- CLÉ:BEGIN`` /
``<!-- CLÉ:END -->``. Le format a été choisi **en fonction de ce test**, pas
l'inverse : les bornes sont explicites (aucune recherche floue « le tableau après
tel titre »), une ligne par entrée, et toute valeur technique est entre accents
graves — donc extractible sans ambiguïté. L'absence d'une borne est un ÉCHEC, pas
un tableau vide : sans cela, renommer une ancre rendrait ce test vert en ne
regardant plus rien.

Ce que ce test NE couvre PAS
---------------------------
- la colonne « permission par transition » de la section 3 : la machine à états
  ne connaît aucune permission, il n'existe donc aucune source de vérité à
  comparer. Elle est écrite en PROSE (quatre règles), délibérément pas en
  tableau ;
- ``PUBLIC_MIRROR_STATUSES`` : ce sont des statuts PRODUIT (chaînes françaises)
  qui gouvernent la publication des fiches produit. La consultation client SAV
  n'applique **aucun** filtre de statut. En faire un tableau du module SAV
  serait précisément la documentation fausse que ce fichier existe pour empêcher.
  Le document se contente d'énoncer la distinction, qui est vérifiée nulle part
  ailleurs que par la lecture du code ;
- la justesse du texte : aucun test ne prouve qu'une phrase est compréhensible.
"""

from __future__ import annotations

import pathlib
import re

import pytest

from app.domain.permissions import PERMISSIONS_BY_DOMAIN, SYSTEM_ROLE_DEFAULT_PERMISSIONS
from app.domain.rma.constants import (
    RESOLUTION_LABELS,
    RESOLUTIONS,
    STATUS_LABELS,
    STATUSES,
)
from app.domain.rma.state_machine import ALLOWED_TRANSITIONS, is_terminal

DOC_PATH = pathlib.Path(__file__).resolve().parents[1] / "docs" / "SAV_RMA.md"

# Libellé du domaine SAV dans le registre des permissions (titre de section UI).
RMA_DOMAIN = "SAV / RMA"

# Cellule signifiant « aucune cible » — un tableau ne doit pas porter de case vide
# ambiguë (« oubli de saisie » et « aucune cible » doivent se distinguer).
NO_TARGET_CELL = "*(aucune)*"

# Vocabulaire des colonnes booléennes / de nature : figé pour qu'une faute de
# frappe (« Oui », « terminale ») échoue au lieu d'être interprétée.
NATURE_TERMINAL = "terminal"
NATURE_ACTIVE = "actif"
YES, NO = "oui", "non"

_BACKTICKED = re.compile(r"`([^`]+)`")


# --- Lecture et découpage du Markdown ---------------------------------------


def _document() -> str:
    assert DOC_PATH.is_file(), (
        f"{DOC_PATH} est introuvable. La documentation du module SAV est un "
        "livrable : si elle a été déplacée, corrigez DOC_PATH ici."
    )
    return DOC_PATH.read_text(encoding="utf-8")


def _section(key: str) -> str:
    """Contenu strictement encadré par ``<!-- key:BEGIN`` et ``<!-- key:END -->``."""

    text = _document()
    begin = f"<!-- {key}:BEGIN"
    end = f"<!-- {key}:END -->"
    start = text.find(begin)
    stop = text.find(end)
    assert start != -1, (
        f"Borne {begin!r} absente de docs/SAV_RMA.md : le tableau {key} n'est plus "
        "délimité, ce test ne peut plus rien vérifier. Reposez la borne."
    )
    assert stop > start, (
        f"Borne {end!r} absente (ou placée avant {begin!r}) dans docs/SAV_RMA.md."
    )
    # On saute la fin de la ligne d'ouverture (le commentaire porte une consigne).
    body_start = text.find("\n", start)
    return text[body_start:stop]


def _rows(key: str, expected_columns: int) -> list[list[str]]:
    """Lignes de données d'un tableau Markdown (en-tête et séparateur exclus)."""

    rows: list[list[str]] = []
    for line in _section(key).splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        # Ligne de séparation ``|---|---|`` : uniquement tirets et deux-points.
        if all(set(cell) <= set("-: ") and cell for cell in cells):
            continue
        rows.append(cells)

    assert rows, f"Aucune ligne de tableau trouvée entre les bornes {key}."
    header, data = rows[0], rows[1:]
    assert len(header) == expected_columns, (
        f"Tableau {key} : {len(header)} colonnes d'en-tête au lieu de "
        f"{expected_columns} attendues ({header}). Le test et le document doivent "
        "décrire le même tableau."
    )
    for index, row in enumerate(data, start=1):
        assert len(row) == expected_columns, (
            f"Tableau {key}, ligne de données n°{index} : {len(row)} cellules au "
            f"lieu de {expected_columns} — ligne = {row}."
        )
    assert data, f"Tableau {key} : en-tête présent mais aucune ligne de données."
    return data


def _single_token(cell: str, key: str, column: str) -> str:
    """Valeur technique unique attendue entre accents graves dans ``cell``."""

    tokens = _BACKTICKED.findall(cell)
    assert len(tokens) == 1, (
        f"Tableau {key}, colonne « {column} » : la cellule {cell!r} doit contenir "
        f"EXACTEMENT une valeur entre accents graves, {len(tokens)} trouvée(s). "
        "Sans cela, la valeur documentée est ambiguë."
    )
    return tokens[0]


def _boolean(cell: str, key: str, column: str) -> bool:
    assert cell in (YES, NO), (
        f"Tableau {key}, colonne « {column} » : {cell!r} n'est ni {YES!r} ni "
        f"{NO!r}. Le vocabulaire est figé pour qu'une faute de frappe échoue."
    )
    return cell == YES


def _compare_sets(documented: set[str], coded: set[str], *, subject: str) -> None:
    """Échoue en NOMMANT ce qui manque et ce qui est inventé (jamais un assert nu)."""

    inventees = sorted(documented - coded)
    oubliees = sorted(coded - documented)
    problems: list[str] = []
    if inventees:
        problems.append(
            f"  • INVENTÉ dans la documentation, absent du code : {', '.join(inventees)}"
        )
    if oubliees:
        problems.append(
            f"  • PRÉSENT dans le code, absent de la documentation : {', '.join(oubliees)}"
        )
    if problems:
        pytest.fail(
            f"{subject} : la documentation et le code divergent.\n"
            + "\n".join(problems)
            + "\n\nCorrigez docs/SAV_RMA.md (source de vérité = le code)."
        )


# --- 1) La matrice des transitions ------------------------------------------

MATRIX_KEY = "RMA-MATRIX"


def _documented_matrix() -> dict[str, tuple[str, str, frozenset[str]]]:
    """statut → (libellé, nature, cibles) tel que le document l'affirme."""

    parsed: dict[str, tuple[str, str, frozenset[str]]] = {}
    for row in _rows(MATRIX_KEY, 4):
        status = _single_token(row[0], MATRIX_KEY, "Statut")
        label, nature, targets_cell = row[1], row[2], row[3]
        assert nature in (NATURE_ACTIVE, NATURE_TERMINAL), (
            f"Matrice, statut {status} : nature {nature!r} inconnue "
            f"(attendu {NATURE_ACTIVE!r} ou {NATURE_TERMINAL!r})."
        )
        if targets_cell == NO_TARGET_CELL:
            targets: frozenset[str] = frozenset()
        else:
            found = _BACKTICKED.findall(targets_cell)
            assert found, (
                f"Matrice, statut {status} : cellule des cibles = {targets_cell!r}. "
                f"Attendu des valeurs entre accents graves, ou le littéral "
                f"{NO_TARGET_CELL!r} pour « aucune cible »."
            )
            targets = frozenset(found)
            assert len(found) == len(targets), (
                f"Matrice, statut {status} : cible répétée dans {targets_cell!r}."
            )
        assert status not in parsed, f"Matrice : le statut {status} est documenté deux fois."
        parsed[status] = (label, nature, targets)
    return parsed


def test_matrix_documents_every_status_and_invents_none():
    """Aucun statut oublié, aucun statut inventé (comparaison dans les deux sens)."""

    documented = _documented_matrix()
    _compare_sets(
        set(documented),
        set(ALLOWED_TRANSITIONS),
        subject="Matrice des transitions — liste des statuts",
    )
    # Ordre : le tableau doit suivre le cycle de vie, comme ``STATUSES``. Un
    # tableau dans un ordre arbitraire se relit mal et masque les oublis.
    assert list(documented) == [status for status in STATUSES], (
        "Matrice des transitions : l'ordre des lignes doit être celui du cycle de "
        f"vie (``STATUSES``).\n  documenté : {list(documented)}\n  attendu   : {list(STATUSES)}"
    )


@pytest.mark.parametrize("status", STATUSES)
def test_matrix_targets_match_allowed_transitions(status):
    """Pour chaque statut : cibles documentées == cibles du code, exactement."""

    documented = _documented_matrix()
    if status not in documented:
        pytest.fail(
            f"Le statut {status} n'est pas documenté dans la matrice de "
            "docs/SAV_RMA.md (couvert aussi par le test de liste)."
        )
    _label, _nature, targets = documented[status]
    coded = set(ALLOWED_TRANSITIONS[status])

    inventees = sorted(targets - coded)
    oubliees = sorted(coded - targets)
    problems: list[str] = []
    for cible in inventees:
        problems.append(
            f"  • le statut {status} documente la cible {cible}, ABSENTE du code"
        )
    for cible in oubliees:
        problems.append(
            f"  • le code autorise {status} → {cible}, ABSENT de la documentation"
        )
    if problems:
        pytest.fail(
            f"Matrice des transitions, statut {status} : divergence avec "
            "``ALLOWED_TRANSITIONS``.\n"
            + "\n".join(problems)
            + f"\n\n  documenté : {sorted(targets) or '(aucune)'}"
            + f"\n  code      : {sorted(coded) or '(aucune)'}"
        )


@pytest.mark.parametrize("status", STATUSES)
def test_matrix_nature_and_label_match_the_code(status):
    """La colonne « Nature » suit ``is_terminal``, la colonne « Libellé » suit
    ``STATUS_LABELS`` — deux colonnes qu'on croit anodines et qui vieillissent."""

    documented = _documented_matrix()
    label, nature, _targets = documented[status]

    attendu = NATURE_TERMINAL if is_terminal(status) else NATURE_ACTIVE
    assert nature == attendu, (
        f"Matrice, statut {status} : documenté « {nature} », le code dit "
        f"« {attendu} » (``is_terminal({status}) is {is_terminal(status)}``)."
    )
    assert label == STATUS_LABELS[status], (
        f"Matrice, statut {status} : libellé documenté {label!r}, libellé du code "
        f"{STATUS_LABELS[status]!r}."
    )


def test_matrix_covers_the_merged_view_not_the_nominal_table():
    """Contre-épreuve du piège du lot : la matrice doit porter ce que la FUSION
    ajoute (annulation depuis tout statut actif, réouverture d'un dossier
    clôturé). Un rédacteur qui aurait recopié ``_NOMINAL_TRANSITIONS`` produirait
    un tableau cohérent en apparence — ce test le refuse nommément."""

    documented = _documented_matrix()

    manquants = [
        status
        for status in STATUSES
        if not is_terminal(status) and "CANCELLED" not in documented[status][2]
    ]
    assert not manquants, (
        "Matrice : « CANCELLED » doit figurer parmi les cibles de TOUT statut "
        f"actif (règle transverse d'annulation). Manque pour : {', '.join(manquants)}. "
        "Symptôme classique d'une matrice recopiée depuis ``_NOMINAL_TRANSITIONS``."
    )
    assert documented["CLOSED"][2] == frozenset({"UNDER_DIAGNOSIS"}), (
        "Matrice : la seule sortie de « CLOSED » est la réouverture vers "
        f"« UNDER_DIAGNOSIS ». Documenté : {sorted(documented['CLOSED'][2])}."
    )
    assert documented["CANCELLED"][2] == frozenset(), (
        "Matrice : « CANCELLED » est un cul-de-sac définitif, il ne doit porter "
        f"aucune cible. Documenté : {sorted(documented['CANCELLED'][2])}."
    )


# --- 2) Les sept résolutions de clôture -------------------------------------

RESOLUTIONS_KEY = "RMA-RESOLUTIONS"


def _documented_resolutions() -> dict[str, str]:
    parsed: dict[str, str] = {}
    for row in _rows(RESOLUTIONS_KEY, 2):
        key = _single_token(row[0], RESOLUTIONS_KEY, "Résolution")
        assert key not in parsed, f"Résolutions : {key} est documentée deux fois."
        parsed[key] = row[1]
    return parsed


def test_resolutions_match_the_code_both_ways():
    """Les 7 résolutions documentées == ``RESOLUTIONS``, libellés compris."""

    documented = _documented_resolutions()
    _compare_sets(
        set(documented),
        set(RESOLUTIONS),
        subject="Résolutions de clôture",
    )
    assert list(documented) == list(RESOLUTIONS), (
        "Résolutions : l'ordre doit suivre ``RESOLUTIONS``.\n"
        f"  documenté : {list(documented)}\n  attendu   : {list(RESOLUTIONS)}"
    )
    for key, label in documented.items():
        assert label == RESOLUTION_LABELS[key], (
            f"Résolution {key} : libellé documenté {label!r}, libellé du code "
            f"{RESOLUTION_LABELS[key]!r}."
        )


# --- 3) La carte des permissions ``rma.*`` ----------------------------------

PERMISSIONS_KEY = "RMA-PERMISSIONS"


def _documented_permissions() -> dict[str, tuple[bool, bool]]:
    """permission → (accordée à l'opérateur, accordée à l'admin) par défaut."""

    parsed: dict[str, tuple[bool, bool]] = {}
    for row in _rows(PERMISSIONS_KEY, 4):
        key = _single_token(row[0], PERMISSIONS_KEY, "Permission")
        assert key not in parsed, f"Permissions : {key} est documentée deux fois."
        parsed[key] = (
            _boolean(row[2], PERMISSIONS_KEY, "opérateur"),
            _boolean(row[3], PERMISSIONS_KEY, "admin"),
        )
    return parsed


def _coded_rma_permissions() -> tuple[str, ...]:
    assert RMA_DOMAIN in PERMISSIONS_BY_DOMAIN, (
        f"Le domaine {RMA_DOMAIN!r} a disparu de ``PERMISSIONS_BY_DOMAIN`` : la "
        "carte des permissions de docs/SAV_RMA.md n'a plus de source de vérité."
    )
    return tuple(perm.key for perm in PERMISSIONS_BY_DOMAIN[RMA_DOMAIN])


def test_permission_map_lists_every_rma_permission():
    """Les 15 permissions du domaine, ni une de moins ni une inventée."""

    documented = _documented_permissions()
    coded = _coded_rma_permissions()
    _compare_sets(set(documented), set(coded), subject="Carte des permissions rma.*")
    assert list(documented) == list(coded), (
        "Carte des permissions : l'ordre doit suivre celui du registre "
        f"(ordre d'affichage de l'UI).\n  documenté : {list(documented)}\n"
        f"  attendu   : {list(coded)}"
    )


@pytest.mark.parametrize("permission", _coded_rma_permissions())
def test_permission_defaults_per_system_role_match_the_registry(permission):
    """Les colonnes « opérateur » / « admin » suivent
    ``SYSTEM_ROLE_DEFAULT_PERMISSIONS``.

    ⚠️ Ce test décrit les **défauts du registre**, pas l'état d'une installation
    en service : les permissions sont des DONNÉES semées par migration, qu'un
    changement de défaut ne modifie pas rétroactivement (cf. section 5 du
    document). Il verrouille donc la documentation contre une dérive du code,
    pas contre une base réelle.
    """

    documented = _documented_permissions()
    if permission not in documented:
        pytest.fail(
            f"La permission {permission} n'est pas documentée dans docs/SAV_RMA.md "
            "(couvert aussi par le test de liste)."
        )
    doc_operateur, doc_admin = documented[permission]
    for role, documente in (("operateur", doc_operateur), ("admin", doc_admin)):
        accorde = permission in SYSTEM_ROLE_DEFAULT_PERMISSIONS[role]
        assert documente == accorde, (
            f"Permission {permission}, colonne « {role} » : la documentation dit "
            f"« {YES if documente else NO} », le registre dit "
            f"« {YES if accorde else NO} ».\n"
            "Si le registre a changé volontairement, mettez à jour "
            "docs/SAV_RMA.md ; la source de vérité est le code."
        )


def test_superadmin_is_absent_from_the_documented_map():
    """Le super-administrateur détient tout par construction et ne figure dans
    aucune table de permissions : le tableau ne doit pas lui donner de colonne,
    qui serait « oui » partout et ferait croire à une donnée en base."""

    header_line = next(
        line
        for line in _section(PERMISSIONS_KEY).splitlines()
        if line.strip().startswith("|")
    )
    assert "superadmin" not in header_line.lower(), (
        "La carte des permissions ne doit pas porter de colonne superadmin : "
        "l'invariant est qu'il n'a AUCUNE ligne en base (le résolveur le "
        f"court-circuite). En-tête trouvé : {header_line.strip()!r}"
    )
    assert SYSTEM_ROLE_DEFAULT_PERMISSIONS["superadmin"] == frozenset(), (
        "Invariant rompu : ``SYSTEM_ROLE_DEFAULT_PERMISSIONS['superadmin']`` "
        "n'est plus vide. La note de la section 5 du document doit être revue."
    )


# --- 4) Le document lui-même reste à sa place et complet --------------------


def test_documentation_is_tracked_outside_docs_ai():
    """``docs/ai/`` est ignoré par git : une documentation qui y atterrirait ne
    serait jamais livrée. Ce test fige l'emplacement du livrable."""

    assert DOC_PATH.parent.name == "docs", (
        f"docs/SAV_RMA.md doit vivre directement dans docs/ (trouvé : {DOC_PATH})."
    )
    assert "ai" not in DOC_PATH.parts[-2:-1], "Le livrable ne doit pas être sous docs/ai/."


def test_replaceable_section_is_delimited_for_the_s8_merge():
    """La section « Comment une demande arrive dans la boîte "Demandes SAV" » est
    remplacée au merge du lot S8. Ses bornes doivent rester repérables, sinon le
    coordinateur ne saura pas quoi remplacer sans relire tout le document."""

    text = _document()
    titre = '## 8. Comment une demande arrive dans la boîte « Demandes SAV »'
    assert titre in text, (
        f"Titre exact de la section remplaçable introuvable : {titre!r}. "
        "Il est cité dans la note de livraison du lot G — le changer casse le "
        "repère du coordinateur pour le merge de S8."
    )
    debut = text.find("SECTION REMPLAÇABLE")
    fin = text.find("FIN DE LA SECTION REMPLAÇABLE")
    assert debut != -1 and fin > debut, (
        "Les deux commentaires HTML qui encadrent la section remplaçable doivent "
        "être présents et dans l'ordre."
    )
    assert debut < text.find(titre) < fin, (
        "Le titre de la section 8 doit se trouver ENTRE les deux bornes de la "
        "zone remplaçable."
    )
