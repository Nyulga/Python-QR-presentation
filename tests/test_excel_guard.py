"""Durcissement C2 — garde-fous Excel (zip-bomb, corruption, colonnes, cellules).

Tests purs (sans framework web ni base) du service ``excel_guard`` et de son
intégration dans ``ExcelParser`` :
- une bombe de décompression est refusée AVANT expansion ;
- un faux ``.xlsx`` (non-ZIP) est rejeté proprement (pas d'exception brute) ;
- un classeur réel passe sans encombre ;
- le nombre de colonnes et la taille de cellule sont bornés.
"""

from __future__ import annotations

import io
import zipfile

import pytest
from openpyxl import Workbook

from app.domain.services.excel_guard import (
    MAX_CELL_CHARS,
    ExcelValidationError,
    assert_safe_xlsx_archive,
    clip_cell,
)
from app.domain.services.excel_parser import ExcelParser


def _real_xlsx(rows: list[list[str]]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_real_xlsx_passes_guard_and_parses():
    data = _real_xlsx([["code", "designation"], ["TP1", "LED"], ["TP2", "CCT"]])
    assert_safe_xlsx_archive(data)  # ne lève pas
    rows = ExcelParser().parse(data)
    assert rows == [
        {"code": "TP1", "designation": "LED"},
        {"code": "TP2", "designation": "CCT"},
    ]


def test_zip_bomb_rejected_before_expansion():
    """Petite archive au contenu massivement redondant (taux de compression
    délirant) → refusée sans être décompressée."""
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as archive:
        # 60 Mo de zéros → quelques dizaines de Ko compressés (ratio ~1000).
        archive.writestr("[Content_Types].xml", b"0" * (60 * 1024 * 1024))
    with pytest.raises(ExcelValidationError):
        assert_safe_xlsx_archive(bomb.getvalue())


def test_corrupt_or_fake_xlsx_rejected_cleanly():
    with pytest.raises(ExcelValidationError):
        assert_safe_xlsx_archive(b"this is definitely not a zip archive")


def test_excel_parser_propagates_guard_on_bomb():
    """``ExcelParser.parse`` refuse la bombe (le guard s'exécute AVANT openpyxl)."""
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("xl/worksheets/sheet1.xml", b"0" * (60 * 1024 * 1024))
    with pytest.raises(ExcelValidationError):
        ExcelParser().parse(bomb.getvalue())


def test_column_bound_applied(monkeypatch):
    """Au-delà de MAX_COLUMNS, les colonnes excédentaires ne sont pas lues.

    On abaisse MAX_COLUMNS à 3 le temps du test pour ne pas fabriquer un classeur
    à 1024 colonnes ; on vérifie que ``read_sheet`` ne retient que les 3 premières.
    """
    import app.domain.services.excel_parser as parser_module

    monkeypatch.setattr(parser_module, "MAX_COLUMNS", 3)
    data = _real_xlsx([["c1", "c2", "c3", "c4", "c5"], ["a", "b", "c", "d", "e"]])
    result = ExcelParser().read_sheet(data, "Sheet")
    assert len(result.headers) <= 3


def test_cell_truncation():
    long_value = "x" * (MAX_CELL_CHARS + 100)
    clipped = clip_cell(long_value)
    assert len(clipped) == MAX_CELL_CHARS
    # Une valeur sous la limite n'est jamais modifiée (aucune perte pour un vrai fichier).
    assert clip_cell("valeur normale") == "valeur normale"
