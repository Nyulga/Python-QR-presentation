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

from openpyxl import load_workbook

# Valeurs par défaut si l'appelant ne fournit pas de bornes (protège tout appel
# direct). Les vraies bornes viennent de la config (settings.legacy_*).
_DEFAULT_MAX_ROWS = 200_000
_DEFAULT_EMPTY_RUN = 100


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
        workbook = load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
        try:
            sheet = workbook.worksheets[0]
            rows_iter = sheet.iter_rows(values_only=True)
            try:
                header_row = next(rows_iter)
            except StopIteration:
                return []
            columns = [self._normalize_header(cell) for cell in header_row]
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
    ) -> tuple[list[str], list[dict[str, str]]]:
        """Lit UNE feuille en conservant ses entêtes ORIGINALES (aplaties).

        Renvoie ``(entêtes ordonnées, lignes {entête_originale: valeur})``.
        Détection de l'entête = 1re ligne non vide. Arrêt de lecture après
        ``empty_row_run`` lignes vides consécutives (lignes fantômes) ou une fois
        ``max_rows`` lignes de données atteintes. Feuille absente -> ``([], [])``.
        Reste **générique** (aucune logique métier).
        """
        workbook = load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
        try:
            if sheet_name not in workbook.sheetnames:
                return [], []
            sheet = workbook[sheet_name]
            headers, indexed, rows_iter = self._read_headers(sheet)
            if not headers:
                return [], []
            items: list[dict[str, str]] = []
            empty_run = 0
            for row in rows_iter:
                if self._is_blank(row):
                    empty_run += 1
                    if empty_run >= max(1, empty_row_run):
                        break
                    continue
                empty_run = 0
                items.append(
                    {
                        name: self._cell_text(row[index]) if index < len(row) else ""
                        for index, name in indexed
                    }
                )
                if len(items) >= max(1, max_rows):
                    break
            return headers, items
        finally:
            workbook.close()

    # ------------------------------------------------------------------ helpers

    def _read_headers(self, sheet):  # type: ignore[no-untyped-def]
        """Positionne le lecteur sur la 1re ligne NON vide = entêtes.

        Renvoie ``(entêtes_aplaties, [(index, entête)], rows_iter)`` où
        ``rows_iter`` est prêt à céder les lignes de données. Les colonnes sans
        entête sont ignorées.
        """
        rows_iter = sheet.iter_rows(values_only=True)
        for row in rows_iter:
            if self._is_blank(row):
                continue  # lignes vides de tête (ligne 1 vide chez INNLED)
            flat = [self._flatten_header(cell) for cell in row]
            indexed = [(index, name) for index, name in enumerate(flat) if name]
            headers = [name for _, name in indexed]
            return headers, indexed, rows_iter
        return [], [], rows_iter

    @staticmethod
    def _is_blank(row: object) -> bool:
        if row is None:
            return True
        return all(cell is None or str(cell).strip() == "" for cell in row)

    @staticmethod
    def _cell_text(value: object) -> str:
        if value is None:
            return ""
        return str(value).strip()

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
