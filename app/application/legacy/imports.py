"""Import Legacy multi-feuilles : classeurs Excel historiques (Lot 4B).

Couche : application. Flux en 2 temps (cf. ANNEXE_FICHIERS_LEGACY_REELS.md) :
- **analyse** : lit chaque feuille d'un classeur ``.xlsx``/``.xlsm`` (via
  ``ExcelParser``), détecte ses entêtes et sa colonne « n° de série » et compte
  ses lignes réelles → l'écran de sélection coche les feuilles pertinentes ;
- **import** : pour les feuilles retenues, extrait ``serial`` (NORMALISÉ) /
  ``reference`` / ``designation`` / ``client`` (recherche indexée) tout en
  conservant la ligne complète en JSON (``data``, valeurs originales), et
  persiste via le repository Legacy (base ``apsys_qr_legacy`` uniquement).

Les entêtes/valeurs restent celles du fichier ; ces alias ne servent qu'à remplir
les colonnes indexées, pas à filtrer les données. Aucune logique métier n'est
dans le parseur (générique) : elle vit ici.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from app.core.security import normalize_serial
from app.domain.legacy.entities import LegacyImport
from app.domain.legacy_repositories.legacy_imports import SqlLegacyImportRepository
from app.domain.services import ExcelParser

_logger = logging.getLogger(__name__)

# Alias d'entêtes reconnus pour les champs INDEXÉS. Comparaison sur l'entête
# normalisée (repli accents + symboles, cf. _normalize). `SN/Base` -> `sn_base`,
# `Serial Number` -> `serial_number`. Les n° secondaires (`SN/Cell1..3` ->
# `sn_cell1`…) ne sont PAS des alias : ils restent dans ``data`` (annexe #5).
_SERIAL_ALIASES = (
    "serial", "serial_number", "sn", "sn_base", "sn_plate",
    "numero", "numero_serie", "numero_de_serie", "n_serie", "no_serie",
)
_REFERENCE_ALIASES = ("reference", "ref", "code")
_DESIGNATION_ALIASES = ("designation", "libelle", "description")
# Amendement 2026-07-16 (préparation Mission E) : client extrait + indexé.
_CLIENT_ALIASES = ("client", "customer", "entreprise", "societe", "raison_sociale")

_SERIAL_MAX = 190
_REFERENCE_MAX = 190
_DESIGNATION_MAX = 255
_CLIENT_MAX = 190
_SHEET_MAX = 190


@dataclass(frozen=True, slots=True)
class SheetAnalysis:
    """Résultat d'analyse d'UNE feuille (écran de sélection du flux 2 temps)."""

    name: str
    headers: list[str]
    row_count: int
    serial_column: str | None  # entête d'origine détectée comme n° de série
    serial_detected: bool = field(default=False)
    header_row: int = 0        # n° de la ligne d'entêtes retenue (décor au-dessus visible)
    truncated: bool = False    # plafond dur atteint -> lecture coupée (à AFFICHER)
    truncated_at: int = 0      # n° de ligne physique où la coupure a eu lieu


def _normalize(header: str) -> str:
    """Normalise une entête pour le RAPPROCHEMENT d'alias (repli accents/symboles).

    Replie les accents et écrase toute suite de caractères non alphanumériques en
    « _ », pour reconnaître « N° Série », « SN/Base », « Référence n° », etc. Ne
    sert QU'au remplissage des colonnes indexées."""
    folded = unicodedata.normalize("NFKD", str(header or "")).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "_", folded.strip().lower()).strip("_")


def _resolve_field_keys(headers: list[str]) -> dict[str, str | None]:
    """Associe serial/reference/designation/client à l'entête ORIGINALE (1re gagne)."""
    resolved: dict[str, str | None] = {
        "serial": None, "reference": None, "designation": None, "client": None,
    }
    aliases = {
        "serial": _SERIAL_ALIASES,
        "reference": _REFERENCE_ALIASES,
        "designation": _DESIGNATION_ALIASES,
        "client": _CLIENT_ALIASES,
    }
    for header in headers:
        norm = _normalize(header)
        for field_name, field_aliases in aliases.items():
            if resolved[field_name] is None and norm in field_aliases:
                resolved[field_name] = header
    return resolved


def _prepare_sheet_rows(
    sheet: str, headers: list[str], rows: list[dict[str, str]]
) -> list[dict[str, Any]]:
    """Prépare les lignes d'UNE feuille : champs indexés + ``data`` complet.

    Le n° de série indexé est NORMALISÉ (``normalize_serial``) ; la valeur
    ORIGINALE (et les n° secondaires) restent dans ``data``.
    """
    keys = _resolve_field_keys(headers)
    serial_key, reference_key, designation_key, client_key = (
        keys["serial"], keys["reference"], keys["designation"], keys["client"],
    )
    prepared: list[dict[str, Any]] = []
    for row in rows:
        raw_serial = str(row.get(serial_key, "") or "").strip() if serial_key else ""
        serial = normalize_serial(raw_serial)
        reference = str(row.get(reference_key, "") or "").strip() if reference_key else ""
        designation = str(row.get(designation_key, "") or "").strip() if designation_key else ""
        client = str(row.get(client_key, "") or "").strip() if client_key else ""
        prepared.append(
            {
                "sheet": sheet[:_SHEET_MAX] or None,
                "serial": serial[:_SERIAL_MAX] or None,
                "reference": reference[:_REFERENCE_MAX] or None,
                "designation": designation[:_DESIGNATION_MAX] or None,
                "client": client[:_CLIENT_MAX] or None,
                "data": dict(row),
            }
        )
    return prepared


def analyze_workbook(
    file_bytes: bytes, *, max_rows: int, empty_row_run: int
) -> list[SheetAnalysis]:
    """Analyse chaque feuille : entêtes, nb de lignes réelles, colonne n° de série.

    Sert à l'écran de sélection (flux 2 temps) : les feuilles où un n° de série
    est détecté sont pré-cochées ; les feuilles utilitaires (INDEX/Listes/…) sans
    n° de série ne le sont pas. Les lignes fantômes sont bornées par le parseur.
    """
    parser = ExcelParser()
    analyses: list[SheetAnalysis] = []
    for name in parser.sheet_names(file_bytes):
        result = parser.read_sheet(
            file_bytes, name, max_rows=max_rows, empty_row_run=empty_row_run
        )
        serial_column = _resolve_field_keys(result.headers)["serial"] if result.headers else None
        analyses.append(
            SheetAnalysis(
                name=name,
                headers=result.headers,
                row_count=len(result.rows),
                serial_column=serial_column,
                serial_detected=serial_column is not None,
                header_row=result.header_row,
                truncated=result.truncated,
                truncated_at=result.truncated_at,
            )
        )
    return analyses


def _build_payload(
    file_bytes: bytes, selected_sheets: list[str], *, max_rows: int, empty_row_run: int
) -> tuple[dict[str, list[str]], list[dict[str, Any]]]:
    """Construit (entêtes par feuille, lignes préparées) pour les feuilles retenues."""
    parser = ExcelParser()
    available = set(parser.sheet_names(file_bytes))
    headers_by_sheet: dict[str, list[str]] = {}
    prepared: list[dict[str, Any]] = []
    for name in selected_sheets:
        if name not in available:
            continue  # feuille inconnue (payload forgé) — ignorée
        result = parser.read_sheet(
            file_bytes, name, max_rows=max_rows, empty_row_run=empty_row_run
        )
        if not result.headers:
            continue
        headers_by_sheet[name] = result.headers
        prepared.extend(_prepare_sheet_rows(name, result.headers, result.rows))
    return headers_by_sheet, prepared


def import_selected_sheets(
    repo: SqlLegacyImportRepository,
    *,
    name: str,
    filename: str,
    imported_by_username: str | None,
    file_bytes: bytes,
    selected_sheets: list[str],
    max_rows: int,
    empty_row_run: int,
) -> LegacyImport:
    """Crée un jeu de données à partir des feuilles retenues (atomique)."""
    headers_by_sheet, rows = _build_payload(
        file_bytes, selected_sheets, max_rows=max_rows, empty_row_run=empty_row_run
    )
    created = repo.create_import(
        name=name,
        filename=filename,
        imported_by_username=imported_by_username,
        headers=headers_by_sheet,
        rows=rows,
    )
    _logger.info(
        "legacy_import_created id=%s name=%r filename=%r sheets=%s rows=%s by=%s",
        created.id, name, filename, list(headers_by_sheet), created.row_count,
        imported_by_username,
    )
    return created


def replace_selected_sheets(
    repo: SqlLegacyImportRepository,
    import_id: int,
    *,
    filename: str,
    imported_by_username: str | None,
    file_bytes: bytes,
    selected_sheets: list[str],
    max_rows: int,
    empty_row_run: int,
) -> bool:
    """Remplace le contenu d'UN jeu de données par les feuilles retenues (P2)."""
    headers_by_sheet, rows = _build_payload(
        file_bytes, selected_sheets, max_rows=max_rows, empty_row_run=empty_row_run
    )
    replaced = repo.replace_import(
        import_id,
        filename=filename,
        imported_by_username=imported_by_username,
        headers=headers_by_sheet,
        rows=rows,
    )
    if replaced:
        _logger.info(
            "legacy_import_replaced id=%s filename=%r sheets=%s rows=%s by=%s",
            import_id, filename, list(headers_by_sheet), len(rows), imported_by_username,
        )
    return replaced


def delete_legacy_dataset(
    repo: SqlLegacyImportRepository, import_id: int, *, acting_username: str | None = None
) -> bool:
    """Supprime un jeu de données (lignes en cascade). False si l'id est inconnu."""
    deleted = repo.delete_import(import_id)
    if deleted:
        _logger.info("legacy_import_deleted id=%s by=%s", import_id, acting_username)
    return deleted
