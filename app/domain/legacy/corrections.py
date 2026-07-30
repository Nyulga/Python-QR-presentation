"""Corrections Legacy — vocabulaire d'états, empreinte de ligne, règle de réapplication.

Couche : domaine pur (stdlib uniquement, aucune dépendance framework/ORM/SQL).
Ce module porte les trois briques *décisionnelles* du lot « signaler et corriger
une ligne Legacy », celles qu'il faut pouvoir lire et tester sans base :

1. le **vocabulaire d'états** d'une correction et d'un signalement ;
2. la **fonction d'empreinte** ``row_fingerprint`` — le seul moyen de retrouver
   une ligne sans numéro de série après une réimportation ;
3. la **règle de réapplication** ``decide_reapplication`` — ce que devient une
   correction quand le classeur est réimporté.

Pourquoi une empreinte, et pas ``legacy_rows.id``
-------------------------------------------------
``replace_import`` fait ``DELETE FROM legacy_rows WHERE import_id = :id`` puis
réinsère : ``legacy_imports.id`` survit, ``legacy_rows.id`` **non**. Une
correction attachée à un ``row_id`` disparaîtrait donc en silence à la première
réimportation. Les clés de rattachement retenues sont, DANS CET ORDRE :

- ``(import_id, sheet, match_serial, column_name)`` quand la ligne porte un
  numéro de série. C'est la clé lisible par un humain, et surtout la plus
  ROBUSTE : elle survit à la modification d'une colonne sans rapport ;
- ``row_fingerprint`` (ce module) pour les lignes **sans** numéro de série.

⚠️ ``match_serial`` est toujours le numéro de série **du classeur d'origine**
(normalisé), jamais une valeur corrigée : après réimportation, la ligne fraîche
porte la valeur du classeur, c'est donc à elle qu'il faut se comparer.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from typing import Any

# --------------------------------------------------------------- états

# Une correction (``legacy_row_corrections.status``).
CORRECTION_APPLIED = "applied"
"""La valeur corrigée est actuellement posée sur la ligne ``legacy_rows``."""
CORRECTION_SUPERSEDED = "superseded"
"""Remplacée par une correction plus récente sur la même ligne + colonne.

On corrige une correction en créant une NOUVELLE entrée (§3.3 du brief) : la
précédente passe ici et n'est jamais effacée. La nouvelle entrée HÉRITE de
``original_value`` (la valeur du classeur), si bien que la valeur intermédiaire
reste lisible dans ``corrected_value`` de l'entrée remplacée — rien n'est perdu.
"""
CORRECTION_ORPHANED = "orphaned"
"""N'a pas pu être réappliquée après une réimportation. Motif dans ``orphan_reason``.

JAMAIS supprimée : elle reste affichée dans l'écran des corrections avec son
motif, et un compteur l'annonce à l'issue de la réimportation.
"""
CORRECTION_RESORBED = "resorbed"
"""Devenue inutile : le classeur porte désormais lui-même la valeur corrigée.

Elle n'est PAS appliquée une seconde fois ; elle reste visible pour dire que la
divergence a été résorbée à la source.
"""

CORRECTION_STATUSES: frozenset[str] = frozenset(
    {CORRECTION_APPLIED, CORRECTION_SUPERSEDED, CORRECTION_ORPHANED, CORRECTION_RESORBED}
)

CORRECTION_STATUS_LABELS: dict[str, str] = {
    CORRECTION_APPLIED: "Appliquée",
    CORRECTION_SUPERSEDED: "Remplacée par une correction plus récente",
    CORRECTION_ORPHANED: "Non réappliquée",
    CORRECTION_RESORBED: "Résorbée (le classeur porte la valeur corrigée)",
}

# Motifs d'orphelinage (``legacy_row_corrections.orphan_reason``).
ORPHAN_ROW_MISSING = "row_missing"
ORPHAN_AMBIGUOUS_MATCH = "ambiguous_match"
ORPHAN_COLUMN_MISSING = "column_missing"
ORPHAN_SOURCE_VALUE_CHANGED = "source_value_changed"

ORPHAN_REASON_LABELS: dict[str, str] = {
    ORPHAN_ROW_MISSING: "La ligne n'existe plus dans le classeur réimporté.",
    ORPHAN_AMBIGUOUS_MATCH: (
        "Plusieurs lignes du classeur correspondent à la clé de rattachement : "
        "impossible de désigner celle à corriger sans risque d'erreur."
    ),
    ORPHAN_COLUMN_MISSING: "La colonne corrigée n'existe plus dans le classeur réimporté.",
    ORPHAN_SOURCE_VALUE_CHANGED: (
        "La valeur d'origine du classeur a changé : la correction ne porte plus sur "
        "la même donnée et doit être réexaminée."
    ),
}

# Un signalement (``legacy_error_reports.status``).
REPORT_PENDING = "pending"
REPORT_TREATED = "treated"
REPORT_REJECTED = "rejected"

REPORT_STATUSES: frozenset[str] = frozenset({REPORT_PENDING, REPORT_TREATED, REPORT_REJECTED})

REPORT_STATUS_LABELS: dict[str, str] = {
    REPORT_PENDING: "À traiter",
    REPORT_TREATED: "Traité",
    REPORT_REJECTED: "Rejeté",
}


# --------------------------------------------------------------- empreinte

_FINGERPRINT_VERSION = "v1"


def _cell(value: Any) -> str:
    """Représentation texte d'une cellule, ``None`` valant la chaîne vide.

    Les valeurs de ``legacy_rows.data`` sont déjà du texte (le parseur Excel
    convertit tout en chaîne lisible) ; cette fonction ne fait que garantir un
    type stable, sans jamais *nettoyer* la valeur : deux cellules qui diffèrent
    d'une espace sont deux cellules différentes (fidélité au classeur).
    """
    return "" if value is None else str(value)


def row_fingerprint(sheet: str | None, data: Mapping[str, Any]) -> str:
    """Empreinte SHA-256 du contenu ORIGINAL d'une ligne, dans sa feuille.

    Ce qu'elle prend en compte, exactement :

    - le **nom de la feuille** (deux lignes identiques dans deux feuilles
      différentes ne sont pas la même ligne) ;
    - **toutes** les colonnes de ``data`` — entêtes ET valeurs, y compris les
      cellules vides — donc les colonnes libres autant que les 4 colonnes
      indexées (décision D2 : tout le classeur est corrigeable) ;
    - **pas** l'ordre des colonnes : les paires sont triées par entête, si bien
      qu'un simple réordonnancement des colonnes du classeur ne casse pas le
      rattachement.

    Ce qu'elle NE prend PAS en compte : ``legacy_rows.id`` (instable, cf.
    l'en-tête du module) et les colonnes indexées dérivées
    (``serial``/``reference``/…), qui sont des copies de cellules de ``data``.

    Encodage **préfixé par longueur** (``<len>:<texte>`` joint par ``|``) et non
    par simple séparateur : une valeur de cellule contenant le séparateur ne peut
    donc pas fabriquer la même empreinte qu'une autre ligne. Le préfixe de
    version permettra, si la formule doit changer un jour, de reconnaître les
    empreintes de l'ancienne génération au lieu de les confondre.

    ⚠️ Limite assumée : deux lignes au contenu ORIGINAL rigoureusement identique
    dans la même feuille ont la même empreinte. Elles sont indiscernables par le
    contenu — c'est pourquoi une réapplication qui trouve plusieurs lignes
    candidates ne devine pas : elle marque la correction ``orphaned`` avec le
    motif ``ambiguous_match`` (cf. ``decide_reapplication``).
    """
    parts: list[str] = [_FINGERPRINT_VERSION, _cell(sheet)]
    for header in sorted(data):
        parts.append(_cell(header))
        parts.append(_cell(data[header]))
    canonical = "|".join(f"{len(part)}:{part}" for part in parts)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


# --------------------------------------------------------------- réapplication


def decide_reapplication(
    *,
    column_name: str,
    original_value: str,
    corrected_value: str,
    candidates: list[Mapping[str, Any]],
) -> tuple[str, str | None]:
    """Ce que devient une correction face aux lignes fraîchement réimportées.

    ``candidates`` = le contenu (``data``) des lignes du classeur réimporté qui
    répondent à la clé de rattachement de la correction (numéro de série
    d'origine, ou empreinte pour une ligne sans numéro).

    Renvoie ``(statut, motif_d_orphelinage)`` — le motif est ``None`` sauf pour
    ``orphaned``. Les QUATRE cas de réimportation du brief, plus deux cas de
    robustesse :

    - **ligne identique** → ``applied`` : le classeur porte encore la valeur
      d'origine, la correction est reposée dessus ;
    - **ligne disparue** → ``orphaned`` / ``row_missing`` ;
    - **le classeur porte déjà la valeur corrigée** → ``resorbed`` : la
      correction est devenue inutile, on ne l'applique PAS une seconde fois ;
    - **ligne sans numéro de série** → traitée exactement comme les autres ici :
      c'est l'appelant qui a choisi la clé (empreinte) pour bâtir ``candidates`` ;
    - **la valeur d'origine a changé sans que la ligne disparaisse** →
      ``orphaned`` / ``source_value_changed``. C'est le cas que le brief nomme
      « valeur d'origine changée entre-temps » (§3.2) : aucun état nouveau n'est
      inventé, seul le MOTIF distingue ce cas de la ligne disparue. Décision
      délibérée : réappliquer par-dessus une donnée source qui a bougé
      écraserait une correction faite dans le classeur, en silence ;
    - **plusieurs lignes candidates, ou colonne disparue** → ``orphaned`` avec
      le motif correspondant. On ne devine jamais.
    """
    if not candidates:
        return CORRECTION_ORPHANED, ORPHAN_ROW_MISSING
    if len(candidates) > 1:
        return CORRECTION_ORPHANED, ORPHAN_AMBIGUOUS_MATCH
    data = candidates[0]
    if column_name not in data:
        return CORRECTION_ORPHANED, ORPHAN_COLUMN_MISSING
    current = _cell(data[column_name])
    if current == corrected_value:
        return CORRECTION_RESORBED, None
    if current == original_value:
        return CORRECTION_APPLIED, None
    return CORRECTION_ORPHANED, ORPHAN_SOURCE_VALUE_CHANGED
