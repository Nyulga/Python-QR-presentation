"""Cas d'usage de la base LEGACY (mission « import/export », Lot 4B).

Couche : application. Orchestration des imports Legacy multi-feuilles (jeux de
données par classeur Excel) : analyse des feuilles, extraction des champs
indexés (n° de série normalisé / référence / désignation / client), persistance
de la ligne complète en JSON, gestion par fichier (remplacement, suppression).
Écrit UNIQUEMENT dans la base ``apsys_qr_legacy``.
"""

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
    "delete_legacy_dataset",
    "import_selected_sheets",
    "replace_selected_sheets",
]
