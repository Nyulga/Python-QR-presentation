"""Garde-fous de sécurité pour les classeurs Excel importés (durcissement C2).

Rôle du fichier : service pur (domaine, sans framework) qui protège l'import
Excel contre deux classes d'abus, EN AMONT du parsing openpyxl :

1. **Bombe de décompression (zip-bomb)** : un ``.xlsx``/``.xlsm`` est une archive
   ZIP. Un petit fichier peut se décompresser en plusieurs Go et saturer la
   mémoire. On inspecte le *répertoire central* de l'archive (tailles déclarées,
   sans décompresser) et on refuse un volume décompressé démesuré OU un taux de
   compression anormal.
2. **Archive corrompue / faux fichier** : un contenu qui n'est pas un ZIP valide
   (faux ``.xlsx``) est rejeté proprement ici plutôt que de faire remonter une
   exception openpyxl brute.

Les bornes de **colonnes** et de **taille de cellule** (constantes ci-dessous)
sont appliquées par ``ExcelParser`` pendant la lecture. Les bornes de **lignes**
restent gérées par l'appelant via la configuration (``legacy_max_rows_per_sheet``).

Valeurs volontairement LARGES : elles ne doivent jamais gêner un classeur réel
(recette : ~37 500 lignes, quelques dizaines de colonnes) mais couper net une
bombe (taux > 200, ou > 1 Go décompressé). Cf. ``ANNEXE_FICHIERS_LEGACY_REELS.md``.
"""

from __future__ import annotations

import io
import zipfile

# Plafond du volume total décompressé (somme des entrées de l'archive).
_MAX_UNCOMPRESSED_BYTES = 1024 * 1024 * 1024  # 1 Go
# Taux de compression maximal toléré (décompressé / compressé). Un XLSX légitime
# tourne autour de 10-30 ; une bombe dépasse allègrement 1000.
_MAX_COMPRESSION_RATIO = 200
# Nombre maximal de colonnes lues par ligne (Excel en autorise 16384 ; un import
# métier réel en a quelques dizaines — plafond défensif large).
MAX_COLUMNS = 1024
# Longueur maximale d'une valeur de cellule (Excel plafonne lui-même à 32767
# caractères ; au-delà = cellule forgée → tronquée, sans perte pour un vrai fichier).
MAX_CELL_CHARS = 32767


class ExcelValidationError(ValueError):
    """Classeur Excel refusé (bombe de décompression ou archive corrompue).

    Sous-classe de ``ValueError`` : les routes d'import l'attrapent déjà via leur
    ``except`` générique et rendent un message propre (jamais de 500).
    """


def assert_safe_xlsx_archive(file_bytes: bytes) -> None:
    """Refuse une archive XLSX dangereuse AVANT tout parsing openpyxl.

    Lève ``ExcelValidationError`` si le contenu n'est pas un ZIP valide, si le
    volume décompressé dépasse ``_MAX_UNCOMPRESSED_BYTES`` ou si le taux de
    compression dépasse ``_MAX_COMPRESSION_RATIO``. Ne décompresse rien : lit
    seulement les tailles déclarées dans le répertoire central de l'archive.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as archive:
            total_uncompressed = 0
            total_compressed = 0
            for info in archive.infolist():
                total_uncompressed += int(info.file_size)
                total_compressed += int(info.compress_size)
    except zipfile.BadZipFile as exc:
        raise ExcelValidationError("Fichier Excel illisible ou corrompu.") from exc

    if total_uncompressed > _MAX_UNCOMPRESSED_BYTES:
        raise ExcelValidationError(
            "Fichier Excel refusé : volume décompressé trop important."
        )
    if total_compressed > 0:
        ratio = total_uncompressed / total_compressed
        if ratio > _MAX_COMPRESSION_RATIO:
            raise ExcelValidationError(
                "Fichier Excel refusé : taux de compression anormal (fichier suspect)."
            )


def clip_cell(value: str) -> str:
    """Tronque une valeur de cellule à ``MAX_CELL_CHARS`` (défense anti-cellule forgée)."""
    if len(value) > MAX_CELL_CHARS:
        return value[:MAX_CELL_CHARS]
    return value
