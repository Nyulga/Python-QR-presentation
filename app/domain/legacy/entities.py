"""Entités du domaine Legacy (mission « import/export », Lot 4B).

Couche : domaine pur (stdlib uniquement — dataclasses gelées, aucune dépendance
framework/ORM). Les entités reflètent les tables de la base ``apsys_qr_legacy``
(chaîne ``alembic/legacy``) mais n'en dépendent pas : ce sont les repositories
(infrastructure) qui font la correspondance ligne SQL ↔ entité.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True, slots=True)
class LegacyImport:
    """Un jeu de données importé = un classeur Excel historique (``legacy_imports``).

    ``headers`` = entêtes ordonnées PAR FEUILLE (``{feuille: [entêtes]}``) : les
    colonnes varient d'une feuille (modèle produit) à l'autre. ``row_count`` =
    nombre TOTAL de lignes importées, toutes feuilles retenues confondues.
    """

    id: int
    name: str
    filename: str
    row_count: int
    headers: dict[str, list[str]] = field(default_factory=dict)
    imported_by_username: str | None = None
    imported_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class LegacyRow:
    """Une ligne d'une feuille importée (``legacy_rows``).

    ``sheet`` (feuille d'origine) / ``serial`` (normalisé) / ``reference`` /
    ``designation`` / ``client`` sont extraits pour la recherche indexée ;
    ``data`` porte la ligne complète de la feuille, toutes colonnes telles quelles
    (valeurs originales, dont d'éventuels n° de série secondaires).
    """

    id: int
    import_id: int
    sheet: str | None
    serial: str | None
    reference: str | None
    designation: str | None
    client: str | None
    data: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class LegacyStagedUpload:
    """Fichier uploadé en attente de validation (``legacy_upload_staging``)."""

    token: str
    name: str
    filename: str
    content: bytes
    uploaded_by_username: str | None = None
    uploaded_at: datetime | None = None
