"""Signaler et corriger une ligne Legacy — cas d'usage.

Couche : application. Orchestre les deux gestes métier du lot, et rien d'autre :

- **signaler** : n'importe quel lecteur (``legacy.consulter``) dépose un
  signalement sur une ligne. Le contexte durable (jeu de données, feuille, n° de
  série) est RELU EN BASE depuis ``row_id``, jamais pris dans le formulaire ;
- **corriger / traiter** : un rôle portant ``legacy.corriger`` pose une valeur
  corrigée sur une ligne, ou solde un signalement.

Écrit UNIQUEMENT dans la base ``apsys_qr_legacy``. Rien de ce module n'alimente
le miroir public ni le portail client : l'historique Legacy est strictement
interne, corrigé ou non.

Conséquence assumée (décision PO) : à partir de ce lot, une ligne corrigée
DIVERGE volontairement de son classeur Excel d'origine. L'écran doit le dire —
c'est la raison d'être de ``corrections_by_column``.
"""

from __future__ import annotations

import logging

from app.domain.legacy.corrections import (
    CORRECTION_APPLIED,
    CORRECTION_ORPHANED,
    CORRECTION_RESORBED,
    REPORT_PENDING,
    REPORT_REJECTED,
    REPORT_STATUSES,
)
from app.domain.legacy.entities import LegacyRow, LegacyRowCorrection
from app.domain.legacy_repositories.legacy_corrections import (
    CORRECTION_OK,
    SqlLegacyCorrectionRepository,
)
from app.domain.legacy_repositories.legacy_imports import SqlLegacyImportRepository

_logger = logging.getLogger(__name__)


def report_row_error(
    imports_repo: SqlLegacyImportRepository,
    corrections_repo: SqlLegacyCorrectionRepository,
    *,
    row_id: int,
    description: str,
    reported_by_username: str | None,
) -> int | None:
    """Dépose un signalement sur une ligne Legacy. ``None`` si la ligne est inconnue.

    Le contexte enregistré (``import_id`` / ``sheet`` / ``serial``) vient de la
    RELECTURE de la ligne en base : un formulaire ne peut pas forger un contexte
    mensonger. ``row_id`` n'est conservé que comme lien de confort — il ne survit
    pas à une réimportation et ne sert jamais de clé.
    """
    row = imports_repo.get_row(row_id)
    if row is None:
        return None
    report_id = corrections_repo.create_report(
        import_id=row.import_id,
        sheet=row.sheet,
        serial=row.serial,
        row_id=row.id,
        description=description,
        reported_by_username=reported_by_username,
    )
    _logger.info(
        "legacy_error_reported id=%s import_id=%s sheet=%r serial=%r by=%s",
        report_id, row.import_id, row.sheet, row.serial, reported_by_username,
    )
    return report_id


def correct_row_value(
    corrections_repo: SqlLegacyCorrectionRepository,
    *,
    row_id: int,
    column_name: str,
    new_value: str,
    acting_username: str | None,
    report_id: int | None = None,
) -> tuple[str, int | None]:
    """Applique une correction sur une colonne d'une ligne. Renvoie ``(code, id)``.

    Codes possibles : ``ok`` / ``row_not_found`` / ``unknown_column`` /
    ``unchanged`` (cf. le repository). La valeur d'origine du classeur n'est jamais
    perdue : elle part dans ``legacy_row_corrections``.
    """
    code, correction_id = corrections_repo.apply_correction(
        row_id=row_id,
        column_name=column_name,
        new_value=new_value,
        corrected_by_username=acting_username,
        report_id=report_id,
    )
    if code == CORRECTION_OK:
        _logger.info(
            "legacy_row_corrected correction_id=%s row_id=%s column=%r report_id=%s by=%s",
            correction_id, row_id, column_name, report_id, acting_username,
        )
    return code, correction_id


def treat_error_report(
    corrections_repo: SqlLegacyCorrectionRepository,
    report_id: int,
    *,
    status: str,
    resolution_note: str,
    acting_username: str | None,
) -> tuple[bool, str]:
    """Solde un signalement. Renvoie ``(succès, code d'erreur)``.

    Un REJET exige un motif : un signalement rejeté sans explication ne vaut rien
    pour celui qui l'a déposé. Codes d'erreur : ``bad_status`` / ``note_required``
    / ``not_found``.
    """
    clean_status = str(status or "").strip()
    if clean_status not in (REPORT_STATUSES - {REPORT_PENDING}):
        return False, "bad_status"
    note = str(resolution_note or "").strip()
    if clean_status == REPORT_REJECTED and not note:
        return False, "note_required"
    treated = corrections_repo.treat_report(
        report_id,
        status=clean_status,
        resolution_note=note,
        treated_by_username=acting_username,
    )
    if not treated:
        return False, "not_found"
    _logger.info(
        "legacy_error_report_treated id=%s status=%s by=%s",
        report_id, clean_status, acting_username,
    )
    return True, ""


def corrections_by_column(
    corrections: list[LegacyRowCorrection],
) -> dict[str, LegacyRowCorrection]:
    """Corrections ACTUELLEMENT appliquées, indexées par colonne (affichage fiche).

    Seul l'état ``applied`` marque une colonne comme « corrigée » à l'écran : une
    correction remplacée, résorbée ou orpheline appartient à l'historique, pas à la
    valeur courante. L'historique complet reste affiché à côté (D5 : la trace n'est
    jamais effacée).
    """
    return {
        correction.column_name: correction
        for correction in corrections
        if correction.status == CORRECTION_APPLIED
    }


def row_corrections(
    corrections_repo: SqlLegacyCorrectionRepository, row: LegacyRow
) -> list[LegacyRowCorrection]:
    """Toutes les corrections attachées à une ligne (tous états, récentes d'abord)."""
    return corrections_repo.corrections_for_row(
        import_id=row.import_id, sheet=row.sheet, fingerprint=row.original_fingerprint
    )


def pending_reports_count(corrections_repo: SqlLegacyCorrectionRepository) -> int:
    """Nombre de signalements à traiter (badge de menu, motif ``bug_unresolved_count``)."""
    return corrections_repo.count_reports(REPORT_PENDING)


def unreapplied_corrections_count(corrections_repo: SqlLegacyCorrectionRepository) -> int:
    """Corrections qui demandent une décision humaine (orphelines + résorbées).

    Elles ne sont jamais supprimées : ce compteur est ce qui garantit qu'une
    réimportation ne les fait pas disparaître de la vue de tout le monde.
    """
    return corrections_repo.count_corrections(
        statuses=(CORRECTION_ORPHANED, CORRECTION_RESORBED)
    )
