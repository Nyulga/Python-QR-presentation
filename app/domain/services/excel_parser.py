"""Parsing Excel (.xlsx/.xlsm) générique des fichiers d'import.

Couche : domaine (service pur, testable sans framework web). Frère de
``CsvParser`` : lit un classeur Excel et produit des lignes génériques,
**sans aucune logique métier** (ni catalogue, ni produit, ni « colonne n° de
série ») — la résolution des colonnes attendues appartient à l'appelant (couche
application). Réutilisé par l'import catalogue (Lot 4A, ``parse``) et par
l'import Legacy multi-feuilles (Lot 4B, ``sheet_names``/``read_sheet``).

Comportements robustes (cf. ANNEXE_FICHIERS_LEGACY_REELS.md — fichiers réels) :
- ``.xlsx`` ET ``.xlsm`` (openpyxl lit les deux ; ``read_only``/``data_only`` :
  macros jamais exécutées, mémoire bornée) ;
- entêtes = **1re ligne non vide** (ligne 1 chez Muza, ligne 2 chez INNLED) ;
- entêtes **aplaties** : retours à la ligne et espaces multiples réduits à un
  seul espace (``Serial\nNumber`` -> ``Serial Number``) ;
- **lignes fantômes** (plage utilisée Excel gonflée à ~1M) bornées : arrêt après
  N lignes vides consécutives + plafond dur de lignes par feuille.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

from openpyxl import load_workbook

from app.domain.services.excel_guard import (
    MAX_COLUMNS,
    assert_safe_xlsx_archive,
    clip_cell,
)

# Valeurs par défaut si l'appelant ne fournit pas de bornes (protège tout appel
# direct). Les vraies bornes viennent de la config (settings.legacy_*).
_DEFAULT_MAX_ROWS = 200_000
_DEFAULT_EMPTY_RUN = 100
# Nombre de premières lignes non vides examinées pour trouver la ligne d'entêtes
# (la plus dense l'emporte). Couvre les feuilles réelles à décor/parasites en
# tête (ex. `T4` en ligne 1 des TP470*/TP472*) sans jamais parcourir la feuille.
_HEADER_SCAN = 10


@dataclass(frozen=True, slots=True)
class SheetReadResult:
    """Lecture fidèle d'une feuille (garantie « zéro perte »).

    ``header_row`` = n° de la ligne physique retenue comme entêtes (les lignes de
    décor au-dessus sont ainsi visibles). ``truncated`` = vrai si le plafond dur
    ``max_rows`` a coupé des données (``truncated_at`` = n° de ligne physique) —
    à AFFICHER, jamais silencieux. L'arrêt anti-lignes-fantômes n'est PAS une
    troncature (fin de données normale).
    """

    headers: list[str]
    rows: list[dict[str, str]] = field(default_factory=list)
    header_row: int = 0
    truncated: bool = False
    truncated_at: int = 0


class ExcelParser:
    """Parseur ``.xlsx``/``.xlsm`` générique, lecture seule."""

    def parse(self, file_bytes: bytes) -> list[dict[str, str]]:
        """Lit la 1re feuille (entêtes NORMALISÉES) — import catalogue (Lot 4A).

        Renvoie une ligne par ligne de données (hors entête), sous forme de
        ``dict {entête_normalisée: valeur_texte}``. 1re ligne = entêtes (le
        catalogue produit des CSV/XLSX simples, entêtes en ligne 1). Les cellules
        vides deviennent une chaîne vide ; les lignes entièrement vides sont
        ignorées. ``read_only=True`` : mémoire bornée.
        """
        assert_safe_xlsx_archive(file_bytes)  # C2 : anti zip-bomb + archive corrompue
        workbook = load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
        try:
            sheet = workbook.worksheets[0]
            rows_iter = sheet.iter_rows(values_only=True)
            try:
                header_row = next(rows_iter)
            except StopIteration:
                return []
            # C2 : borne le nombre de colonnes lues (défense anti-entête forgée).
            columns = [self._normalize_header(cell) for cell in header_row[:MAX_COLUMNS]]
            items: list[dict[str, str]] = []
            for row in rows_iter:
                if self._is_blank(row):
                    continue
                data = {
                    column: self._cell_text(row[index]) if index < len(row) else ""
                    for index, column in enumerate(columns)
                    if column
                }
                items.append(data)
            return items
        finally:
            workbook.close()

    def sheet_names(self, file_bytes: bytes) -> list[str]:
        """Noms des feuilles du classeur, dans l'ordre (analyse Legacy, Lot 4B)."""
        assert_safe_xlsx_archive(file_bytes)  # C2 : anti zip-bomb + archive corrompue
        workbook = load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
        try:
            return list(workbook.sheetnames)
        finally:
            workbook.close()

    def read_sheet(
        self,
        file_bytes: bytes,
        sheet_name: str,
        *,
        max_rows: int = _DEFAULT_MAX_ROWS,
        empty_row_run: int = _DEFAULT_EMPTY_RUN,
    ) -> SheetReadResult:
        """Lit UNE feuille FIDÈLEMENT (garantie « zéro perte », annexe Legacy).

        - Détection de l'entête = **ligne la plus dense parmi les ~10 premières
          lignes non vides** (à égalité : la première). « 1re ligne non vide » ne
          suffit PAS : certaines feuilles réelles (TP470*/TP472*) portent des
          cellules parasites (`T4`) en ligne 1 → la ligne d'entêtes réelle est la
          plus remplie. Le n° de la ligne retenue est renvoyé (décor visible).
        - **Aucune cellule perdue** : une colonne sans entête MAIS porteuse de
          données reçoit une entête **synthétique** (``colonne_<n>``) au lieu d'être
          ignorée ; ``data`` de chaque ligne contient toutes les colonnes retenues.
        - **Lignes fantômes** (plage Excel gonflée à ~1M) bornées : arrêt après
          ``empty_row_run`` lignes vides consécutives (fin de données normale, pas
          une perte) ou au plafond dur ``max_rows`` — ce **plafond** est signalé
          (``truncated``/``truncated_at``) pour être affiché, jamais silencieux.

        Feuille absente / sans entête -> résultat vide. Reste **générique**.
        """
        assert_safe_xlsx_archive(file_bytes)  # C2 : anti zip-bomb + archive corrompue
        workbook = load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
        try:
            if sheet_name not in workbook.sheetnames:
                return SheetReadResult([], [], 0, False, 0)
            sheet = workbook[sheet_name]
            rows_iter = sheet.iter_rows(values_only=True)
            cap = max(1, max_rows)
            run_limit = max(1, empty_row_run)

            # Phase A — cherche la ligne d'entêtes parmi les premières lignes non
            # vides (bornée par _HEADER_SCAN ET par l'arrêt anti-lignes-fantômes,
            # pour ne jamais parcourir la plage gonflée si peu de lignes).
            candidates: list[tuple[int, tuple]] = []
            physical = 0
            empty_run = 0
            reached_end = False
            for row in rows_iter:
                physical += 1
                if self._is_blank(row):
                    empty_run += 1
                    if empty_run >= run_limit:
                        reached_end = True
                        break
                    continue
                empty_run = 0
                candidates.append((physical, row))
                if len(candidates) >= _HEADER_SCAN:
                    break
            if not candidates:
                return SheetReadResult([], [], 0, False, 0)

            # Entête = candidat le plus dense ; à égalité, le premier (indice min).
            header_pos = max(
                range(len(candidates)),
                key=lambda i: (self._count_nonblank(candidates[i][1]), -i),
            )
            header_row, header_cells = candidates[header_pos]

            # Lignes de données : les candidats APRÈS l'entête (les lignes non vides
            # AVANT l'entête sont du décor, ignorées) puis la suite du flux.
            raw_rows: list[tuple] = []
            truncated = False
            truncated_at = 0

            def _append(row_physical: int, row: tuple) -> bool:
                nonlocal truncated, truncated_at
                if len(raw_rows) >= cap:
                    truncated = True  # plafond dur atteint alors qu'il reste des données
                    truncated_at = row_physical
                    return False
                raw_rows.append(row)
                return True

            stopped = False
            for cand_physical, cand_row in candidates[header_pos + 1 :]:
                if not _append(cand_physical, cand_row):
                    stopped = True
                    break

            if not stopped and not reached_end:
                empty_run = 0
                for row in rows_iter:
                    physical += 1
                    if self._is_blank(row):
                        empty_run += 1
                        if empty_run >= run_limit:
                            break  # fin de données (lignes fantômes) — pas une perte
                        continue
                    empty_run = 0
                    if not _append(physical, row):
                        break

            headers, indexed = self._resolve_columns(header_cells, raw_rows)
            if not headers:
                return SheetReadResult([], [], header_row, truncated, truncated_at)
            # ``data`` doit être FIDÈLE au fichier (garantie zéro perte) : on
            # NE strip PAS les valeurs — un espace final significatif (« KAISER »)
            # est conservé. Les colonnes indexées (serial/réf/désignation/client)
            # sont normalisées plus tard côté application, pas ici.
            items = [
                {
                    name: self._cell_value(row[index]) if index < len(row) else ""
                    for index, name in indexed
                }
                for row in raw_rows
            ]
            return SheetReadResult(headers, items, header_row, truncated, truncated_at)
        finally:
            workbook.close()

    # ------------------------------------------------------------------ helpers

    def _resolve_columns(
        self, header_cells: tuple, raw_rows: list[tuple]
    ) -> tuple[list[str], list[tuple[int, str]]]:
        """Détermine les colonnes à conserver + leurs entêtes (garantie zéro perte).

        Une colonne est conservée si elle a une entête OU si au moins une ligne de
        données y porte une valeur. Les colonnes à données mais sans entête
        reçoivent une entête **synthétique** ``colonne_<n>`` (n = numéro de colonne,
        1-based). Les colonnes entièrement vides ET sans entête (colonnes fantômes
        de droite) sont ignorées — elles ne portent aucune donnée.
        """
        flat = [self._flatten_header(cell) for cell in header_cells]
        width = len(flat)
        cols_with_data: set[int] = set()
        for row in raw_rows:
            width = max(width, len(row))
            for index, cell in enumerate(row):
                if cell is not None and str(cell).strip() != "":
                    cols_with_data.add(index)
        # C2 : borne le nombre de colonnes retenues (défense anti-feuille forgée à
        # centaines de milliers de colonnes). Excel autorise 16384 colonnes ; un
        # import métier réel en a quelques dizaines — MAX_COLUMNS laisse une marge
        # large sans jamais matérialiser une plage aberrante.
        width = min(width, MAX_COLUMNS)

        indexed: list[tuple[int, str]] = []
        for index in range(width):
            name = flat[index] if index < len(flat) else ""
            if name:
                indexed.append((index, name))
            elif index in cols_with_data:
                # Colonne sans entête mais avec des données -> entête synthétique.
                indexed.append((index, f"colonne_{index + 1}"))
        # Dé-doublonnage défensif des entêtes identiques (2 colonnes « Client ») :
        # suffixe l'occurrence suivante pour ne perdre aucune colonne.
        seen: dict[str, int] = {}
        final: list[tuple[int, str]] = []
        for index, name in indexed:
            if name in seen:
                seen[name] += 1
                name = f"{name} ({seen[name]})"
            else:
                seen[name] = 1
            final.append((index, name))
        return [name for _, name in final], final

    @staticmethod
    def _is_blank(row: object) -> bool:
        if row is None:
            return True
        return all(cell is None or str(cell).strip() == "" for cell in row)

    @staticmethod
    def _count_nonblank(row: object) -> int:
        """Nombre de cellules non vides d'une ligne (densité, choix de l'entête)."""
        if row is None:
            return 0
        return sum(1 for cell in row if cell is not None and str(cell).strip() != "")

    @staticmethod
    def _cell_text(value: object) -> str:
        """Valeur strippée — pour l'import catalogue (Lot 4A, ``parse``)."""
        if value is None:
            return ""
        # C2 : borne la taille de cellule (défense anti-cellule forgée). Excel
        # plafonne déjà à 32767 caractères, donc aucune donnée réelle n'est tronquée.
        return clip_cell(str(value).strip())

    @staticmethod
    def _cell_value(value: object) -> str:
        """Valeur VERBATIM (non strippée) — fidélité ``data`` Legacy (zéro perte)."""
        if value is None:
            return ""
        # C2 : borne la taille de cellule (cf. ``_cell_text``) — sans effet sur un
        # classeur réel (< 32767 caractères par cellule, limite propre à Excel).
        return clip_cell(str(value))

    @staticmethod
    def _flatten_header(value: object) -> str:
        """Aplati une entête : retours à la ligne + espaces multiples -> 1 espace.

        Conserve casse et accents (entête d'affichage) ; ``Serial\\nNumber`` ->
        ``Serial Number``. La normalisation pour rapprochement d'alias (repli
        d'accents) est faite plus loin par l'appelant.
        """
        return re.sub(r"\s+", " ", str(value or "")).strip()

    @staticmethod
    def _normalize_header(header: object) -> str:
        text = str(header or "").strip().lower()
        return re.sub(r"\s+", "_", text).replace("-", "_").replace(".", "_")
