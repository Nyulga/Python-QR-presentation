"""Parsing CSV des imports produit (normalisation, lignes -> dicts)."""

from __future__ import annotations

import csv
import io

from app.domain.constants import (
    FINISHED_MANUFACTURING_STATUS,
)


class CsvParser:
    """Parseur CSV tolerant virgule/point-virgule avec entetes normalisees."""

    HEADER_ALIASES = {
        "serial": ("serial", "numero", "numero_serie"),
        "produit": ("produit", "product"),
        "statut": ("statut", "status"),
        "client": ("client",),
        "date_fab": ("date_fab", "date"),
        "commentaire": ("commentaire", "comment"),
    }

    def parse(self, csv_text: str, default_product: str = "") -> list[dict[str, str]]:
        csv_text = csv_text.lstrip("\ufeff")
        sample = csv_text[:4096]
        dialect = csv.excel
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;")
        except csv.Error:
            dialect.delimiter = "," if sample.count(",") >= sample.count(";") else ";"

        reader = csv.reader(io.StringIO(csv_text), dialect)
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
            items.append(
                {
                    "serial": self._first(data, self.HEADER_ALIASES["serial"]),
                    "produit": self._first(data, self.HEADER_ALIASES["produit"]) or default_product,
                    "statut": self._first(data, self.HEADER_ALIASES["statut"]) or FINISHED_MANUFACTURING_STATUS,
                    "client": self._first(data, self.HEADER_ALIASES["client"]),
                    "date_fab": self._first(data, self.HEADER_ALIASES["date_fab"]),
                    "commentaire": self._first(data, self.HEADER_ALIASES["commentaire"]),
                }
            )

        return items

    @staticmethod
    def _normalize_header(header: str) -> str:
        return header.lstrip("\ufeff").strip().lower().replace(" ", "_").replace("-", "_").replace(".", "_")

    @staticmethod
    def _first(data: dict[str, str], keys: tuple[str, ...]) -> str:
        for key in keys:
            value = data.get(key, "")
            if value:
                return value
        return ""
