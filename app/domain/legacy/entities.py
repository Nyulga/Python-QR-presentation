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
    ``data`` porte la ligne complète de la feuille, toutes colonnes telles quelles.

    ⚠️ Depuis le lot « corriger une ligne Legacy », ``data`` et les colonnes
    indexées portent la valeur **courante** — corrigée le cas échéant. La valeur
    d'origine du classeur n'est pas perdue : elle vit dans
    ``LegacyRowCorrection.original_value`` (choix d'architecture §3.1 du brief —
    sans quoi corriger un n° de série rendrait la ligne introuvable par ce n°).

    ``original_fingerprint`` = empreinte du contenu du classeur au moment de
    l'insertion (``app.domain.legacy.corrections.row_fingerprint``), figée : elle
    ne suit PAS les corrections appliquées ensuite. C'est le seul moyen de
    retrouver une ligne **sans numéro de série** après une réimportation.
    ``None`` pour les lignes insérées avant ce lot et jamais corrigées.
    """

    id: int
    import_id: int
    sheet: str | None
    serial: str | None
    reference: str | None
    designation: str | None
    client: str | None
    data: dict[str, Any] = field(default_factory=dict)
    original_fingerprint: str | None = None


@dataclass(frozen=True, slots=True)
class LegacyStagedUpload:
    """Fichier uploadé en attente de validation (``legacy_upload_staging``)."""

    token: str
    name: str
    filename: str
    content: bytes
    uploaded_by_username: str | None = None
    uploaded_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class LegacyErrorReport:
    """Un signalement d'erreur sur une ligne Legacy (``legacy_error_reports``).

    Déposé par n'importe quel lecteur (``legacy.consulter``) : c'est la demande du
    PO — le simple opérateur doit pouvoir signaler. Traité par un rôle portant
    ``legacy.corriger``.

    ⚠️ ``row_id`` est **purement indicatif** (lien de confort vers la ligne au
    moment du signalement) : il n'est JAMAIS une clé de rattachement, puisque
    ``legacy_rows.id`` ne survit pas à une réimportation. Le contexte durable
    (``import_id`` / ``sheet`` / ``serial``) est relu en base au dépôt, jamais pris
    dans le formulaire.
    """

    id: int
    import_id: int
    sheet: str | None
    serial: str | None
    row_id: int | None
    description: str
    status: str
    reported_by_username: str | None = None
    reported_at: datetime | None = None
    treated_by_username: str | None = None
    treated_at: datetime | None = None
    resolution_note: str | None = None


@dataclass(frozen=True, slots=True)
class LegacyRowCorrection:
    """Une correction apportée à UNE colonne d'UNE ligne (``legacy_row_corrections``).

    La valeur corrigée est écrite dans ``legacy_rows`` ; c'est ici que la valeur
    d'ORIGINE du classeur est conservée (décision D5 : jamais perdue). Vocabulaire
    de ``status`` / ``orphan_reason`` : ``app.domain.legacy.corrections``.

    ``original_value`` est TOUJOURS la valeur du classeur, même quand on corrige
    une correction : la nouvelle entrée l'hérite de celle qu'elle remplace, de
    sorte que la réapplication après réimportation se compare bien au classeur.
    """

    id: int
    import_id: int
    sheet: str | None
    match_serial: str | None
    row_fingerprint: str
    column_name: str
    original_value: str
    corrected_value: str
    status: str
    orphan_reason: str | None = None
    corrected_by_username: str | None = None
    corrected_at: datetime | None = None
    report_id: int | None = None


@dataclass(frozen=True, slots=True)
class LegacyReapplyReport:
    """Bilan de la réapplication des corrections après une réimportation.

    Renvoyé par ``replace_import`` pour que l'écran d'administration puisse dire
    « N corrections n'ont pas pu être réappliquées » — une réimportation qui perd
    des corrections en silence est le défaut que ce lot doit rendre impossible.
    """

    reapplied: int = 0
    orphaned: int = 0
    resorbed: int = 0
