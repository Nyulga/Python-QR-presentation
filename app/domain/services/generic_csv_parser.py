"""Parsing CSV générique des fichiers d'import (lignes -> dicts), sans logique métier.

Couche : domaine (service pur). Frère de ``CsvParser`` (parseur produit
existant, aux colonnes fixes serial/produit/statut/...) : celui-ci lit
n'importe quel CSV et produit une ligne par ``dict {entête_normalisée: valeur}``,
sans aucune règle métier — la résolution des colonnes attendues appartient à
l'appelant. Même interface générique qu'``ExcelParser`` (le pendant ``.xlsx``) :
utilisé par l'import catalogue (Lot 4A) pour accepter CSV **et** Excel.
"""

from __future__ import annotations

import csv
import io


class GenericCsvParser:
    """Parseur CSV générique, tolérant virgule/point-virgule, entêtes normalisées."""

    def parse(self, csv_text: str) -> list[dict[str, str]]:
        text = csv_text.lstrip("﻿")
        sample = text[:4096]
        dialect = csv.excel
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;")
        except csv.Error:
            dialect.delimiter = "," if sample.count(",") >= sample.count(";") else ";"

        reader = csv.reader(io.StringIO(text), dialect)
        try:
            header = next(reader)
        except StopIteration:
            return []

        columns = [self._normalize_header(column) for column in header]
        items: list[dict[str, str]] = []
        for row in reader:
            if not row or not "".join(row).strip():
                continue
            data = {
                column: str(row[index]).strip() if index < len(row) else ""
                for index, column in enumerate(columns)
                if column
            }
            items.append(data)
        return items

    @staticmethod
    def _normalize_header(header: str) -> str:
        return (
            header.lstrip("﻿")
            .strip()
            .lower()
            .replace(" ", "_")
            .replace("-", "_")
            .replace(".", "_")
        )
