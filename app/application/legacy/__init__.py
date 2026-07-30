"""Cas d'usage de la base LEGACY (mission « import/export », Lot 4B).

Couche : application. Orchestration des imports Legacy multi-feuilles (jeux de
données par classeur Excel) : analyse des feuilles, extraction des champs
indexés (n° de série normalisé / référence / désignation / client), persistance
de la ligne complète en JSON, gestion par fichier (remplacement, suppression).
Écrit UNIQUEMENT dans la base ``apsys_qr_legacy``.
"""

from app.application.legacy.corrections import (
    correct_row_value,
    corrections_by_column,
    pending_reports_count,
    report_row_error,
    row_corrections,
    treat_error_report,
    unreapplied_corrections_count,
)
from app.application.legacy.imports import (
    SheetAnalysis,
    analyze_workbook,
    delete_legacy_dataset,
    import_selected_sheets,
    replace_selected_sheets,
)

__all__ = [
    "SheetAnalysis",
    "analyze_workbook",
    "correct_row_value",
    "corrections_by_column",
    "delete_legacy_dataset",
    "import_selected_sheets",
    "pending_reports_count",
    "replace_selected_sheets",
    "report_row_error",
    "row_corrections",
    "treat_error_report",
    "unreapplied_corrections_count",
]
