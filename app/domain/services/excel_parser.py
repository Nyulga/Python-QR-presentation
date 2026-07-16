"""Parsing Excel (.xlsx) générique des fichiers d'import (lignes -> dicts).

Couche : domaine (service pur, testable sans framework web). Frère de
``CsvParser`` : lit un classeur Excel et produit des lignes génériques
(entête normalisée -> valeur texte), **sans aucune logique métier** (ni
catalogue, ni produit) — la résolution des colonnes attendues et leur
validation appartiennent à l'appelant (couche application). Réutilisé par
l'import catalogue (Lot 4A) et par l'import Legacy (Lot 4B) : le garder
générique permet ce partage sans dupliquer la lecture du classeur.
"""

from __future__ import annotations

import io

from openpyxl import load_workbook


class ExcelParser:
    """Parseur ``.xlsx`` générique : 1re feuille, 1re ligne = entêtes, lecture seule."""

    def parse(self, file_bytes: bytes) -> list[dict[str, str]]:
        """Lit la 1re feuille d'un classeur ``.xlsx`` depuis un buffer mémoire.

        Renvoie une ligne par ligne de données (hors entête), sous forme de
        ``dict {entête_normalisée: valeur_texte}``. Les cellules vides deviennent
        une chaîne vide ; les nombres/dates sont convertis en texte brut. Les
        lignes entièrement vides sont ignorées. ``read_only=True`` : le classeur
        n'est jamais chargé entièrement en objets cellule modifiables (mémoire
        bornée sur un gros fichier).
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
                if row is None or all(cell is None or str(cell).strip() == "" for cell in row):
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

    @staticmethod
    def _cell_text(value: object) -> str:
        if value is None:
            return ""
        return str(value).strip()

    @staticmethod
    def _normalize_header(header: object) -> str:
        text = str(header or "").strip().lower()
        return text.replace(" ", "_").replace("-", "_").replace(".", "_")
