"""Correspondance entêtes de classeur ↔ colonnes INDEXÉES de ``legacy_rows``.

Couche : domaine pur (stdlib uniquement). Extrait de
``app/application/legacy/imports.py`` (lot « corriger une ligne Legacy ») parce
que DEUX couches en ont besoin, et qu'aucune ne peut dépendre de l'autre :

- l'**import** (application) remplit ``serial``/``reference``/``designation``/
  ``client`` à partir des entêtes du classeur ;
- la **réapplication des corrections** (infrastructure, dans la transaction de
  ``replace_import``) doit savoir si la colonne corrigée est l'une de ces quatre
  colonnes indexées — sans quoi corriger un numéro de série ne le rendrait pas
  cherchable, ce qui viderait de sens tout le choix d'architecture du lot.

Le comportement est celui d'avant, à l'identique : ces alias ne servent QU'À
remplir les colonnes indexées, jamais à filtrer ou transformer les données. Les
valeurs originales de toutes les colonnes restent dans ``data``.
"""

from __future__ import annotations

import re
import unicodedata

# Alias d'entêtes reconnus pour les champs INDEXÉS. Comparaison sur l'entête
# normalisée (repli accents + symboles, cf. ``normalize_header``). `SN/Base` ->
# `sn_base`, `Serial Number` -> `serial_number`. Les n° secondaires (`SN/Cell1..3`
# -> `sn_cell1`…) ne sont PAS des alias : ils restent dans ``data`` (annexe #5).
SERIAL_ALIASES: tuple[str, ...] = (
    "serial", "serial_number", "sn", "sn_base", "sn_plate",
    "numero", "numero_serie", "numero_de_serie", "n_serie", "no_serie",
)
REFERENCE_ALIASES: tuple[str, ...] = ("reference", "ref", "code")
DESIGNATION_ALIASES: tuple[str, ...] = ("designation", "libelle", "description")
# Amendement 2026-07-16 (préparation Mission E) : client extrait + indexé.
CLIENT_ALIASES: tuple[str, ...] = ("client", "customer", "entreprise", "societe", "raison_sociale")

_ALIASES_BY_FIELD: dict[str, tuple[str, ...]] = {
    "serial": SERIAL_ALIASES,
    "reference": REFERENCE_ALIASES,
    "designation": DESIGNATION_ALIASES,
    "client": CLIENT_ALIASES,
}

# Longueurs des colonnes indexées (cf. DDL ``alembic/legacy`` révision 0001) :
# une valeur corrigée est tronquée aux mêmes bornes qu'une valeur importée, sinon
# la correction ferait échouer l'écriture au lieu de corriger la ligne.
INDEXED_FIELD_MAX: dict[str, int] = {
    "serial": 190,
    "reference": 190,
    "designation": 255,
    "client": 190,
}
SHEET_MAX = 190


def normalize_header(header: str) -> str:
    """Normalise une entête pour le RAPPROCHEMENT d'alias (repli accents/symboles).

    Replie les accents et écrase toute suite de caractères non alphanumériques en
    « _ », pour reconnaître « N° Série », « SN/Base », « Référence n° », etc. Ne
    sert QU'au remplissage des colonnes indexées.
    """
    folded = (
        unicodedata.normalize("NFKD", str(header or ""))
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    return re.sub(r"[^a-z0-9]+", "_", folded.strip().lower()).strip("_")


def resolve_field_keys(headers: list[str]) -> dict[str, str | None]:
    """Associe serial/reference/designation/client à l'entête ORIGINALE (1re gagne)."""
    resolved: dict[str, str | None] = {
        "serial": None, "reference": None, "designation": None, "client": None,
    }
    for header in headers:
        norm = normalize_header(header)
        for field_name, field_aliases in _ALIASES_BY_FIELD.items():
            if resolved[field_name] is None and norm in field_aliases:
                resolved[field_name] = header
    return resolved


def indexed_field_for_column(headers: list[str], column: str) -> str | None:
    """Colonne indexée alimentée par l'entête ``column``, ou ``None``.

    Respecte la règle « la première entête gagne » de ``resolve_field_keys`` : si
    un classeur porte deux colonnes candidates au même champ, seule celle qui
    alimente réellement la colonne indexée est reconnue ici. Corriger la seconde
    ne touche donc que ``data`` — exactement comme l'import ne l'avait pas
    indexée.
    """
    resolved = resolve_field_keys(headers)
    for field_name, header in resolved.items():
        if header is not None and header == column:
            return field_name
    return None


def clamp_indexed_value(field_name: str, value: str) -> str | None:
    """Tronque une valeur à la longueur de sa colonne indexée ; vide -> ``None``.

    Reproduit exactement le comportement de l'import (``_prepare_sheet_rows``) :
    une chaîne vide devient ``NULL`` en base, jamais ``''``.
    """
    limit = INDEXED_FIELD_MAX.get(field_name, 190)
    clamped = str(value or "").strip()[:limit]
    return clamped or None
