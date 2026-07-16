"""Export / impression de la vue produits filtrée (Lot 3 mission import/export).

Couche : application. Orchestration **lecture seule** entre la page Produits et
l'export XLS / la vue imprimable : résolution des colonnes visibles de
l'utilisateur, itération filtrée en flux (déléguée au domaine), enrichissement
Réf/Désignation + valeurs personnalisées **par lot** (mémoire bornée), et mise en
forme de chaque ligne en cellules texte.

Une seule source de vérité pour l'ordre et le contenu des colonnes, partagée par
l'export XLS (streaming) et la vue imprimable (matérialisée) : ce qu'on voit à
l'écran est exactement ce qu'on exporte ou imprime.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from sqlalchemy.orm import Session

from app.core.dates import format_local_datetime
from app.domain.repositories import (
    AppSettingRepository,
    ProductFieldRepository,
    ProductRepository,
    ReferenceRepository,
    TableColumnLayoutRepository,
)

# Libellés texte de la colonne « Facturé » (le tableau affiche une pastille ; en
# export/impression on veut une valeur lisible et neutre).
_FACTURE_YES = "Facturé"
_FACTURE_NO = "Non facturé"

# Lot d'enrichissement : nombre de lignes tamponnées à la fois avant résolution
# groupée des références + valeurs personnalisées. Borne la mémoire (audit A02).
_ENRICH_BATCH = 500


def resolve_visible_product_columns(db: Session, user_id: int) -> list[dict[str, Any]]:
    """Colonnes **visibles** du tableau Produits pour cet utilisateur.

    Reprend exactement la même résolution que la page ``/products`` (libellés +
    champs personnalisés + préférences utilisateur) afin que l'export et
    l'impression suivent la configuration d'affichage à l'écran.
    """
    settings_repo = AppSettingRepository(db)
    field_repo = ProductFieldRepository(db)
    product_labels = settings_repo.product_field_labels()
    custom_fields = field_repo.table_fields()
    default_columns = TableColumnLayoutRepository.product_columns(
        product_labels,
        custom_fields,
        settings_repo.ui_texts(),
    )
    return TableColumnLayoutRepository(db).get_columns(
        user_id,
        TableColumnLayoutRepository.TABLE_PRODUCTS,
        default_columns,
    )


def data_columns(columns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Colonnes porteuses de données = colonnes visibles hors « Action » (UI seule).

    La colonne « Action » (boutons Modifier / Corbeille) n'a aucune valeur à
    exporter ni à imprimer : on la retire des deux sorties.
    """
    return [column for column in columns if column.get("kind") != "action"]


def column_headers(columns: list[dict[str, Any]]) -> list[str]:
    """Libellés d'entête des colonnes de données (dans l'ordre d'affichage)."""
    return [str(column.get("label") or "") for column in columns]


def _cell_value(
    column: dict[str, Any],
    row: dict[str, Any],
    custom_values: dict[int, str],
) -> str:
    """Valeur texte d'une cellule pour une colonne donnée (miroir du tableau)."""
    kind = column.get("kind")
    if kind == "custom":
        return str(custom_values.get(int(column.get("field_id") or 0), "") or "")
    if kind == "facture":
        return _FACTURE_YES if row.get("facture") else _FACTURE_NO
    if kind == "updated_at":
        return format_local_datetime(row.get("updated_at")) or ""
    # Les autres colonnes correspondent directement à une clé de la ligne :
    # serial, product_family, produit, reference_code, reference_designation,
    # statut, emplacement, client, date_fab, ordre_fabrication, order_number,
    # updated_by.
    return str(row.get(str(kind), "") or "")


def _row_cells(
    columns: list[dict[str, Any]],
    row: dict[str, Any],
    custom_values: dict[int, str],
) -> list[str]:
    return [_cell_value(column, row, custom_values) for column in columns]


def iter_product_export_cells(
    db: Session,
    search: str,
    product_type: int,
    product_family_id: int,
    reference_id: int,
    columns: list[dict[str, Any]],
) -> Iterator[list[str]]:
    """Itère les lignes filtrées **en flux**, mises en forme en cellules texte.

    Consomme l'itérateur filtré du domaine (lecture base par lots), tamponne un
    lot, résout en une requête groupée les références + valeurs personnalisées du
    lot, puis cède chaque ligne prête. Un seul lot est en mémoire à la fois :
    l'export d'une base volumineuse ne matérialise jamais la liste complète.
    """
    cols = data_columns(columns)
    has_custom = any(column.get("kind") == "custom" for column in cols)
    ref_repo = ReferenceRepository(db)
    field_repo = ProductFieldRepository(db)
    rows_iter = ProductRepository(db).export_active_filtered_iter(
        search, product_type, product_family_id, reference_id
    )

    batch: list[dict[str, Any]] = []

    def _flush(buffered: list[dict[str, Any]]) -> Iterator[list[str]]:
        if not buffered:
            return
        ref_map = ref_repo.codes_by_ids([r.get("reference_id") for r in buffered])
        values = (
            field_repo.values_for_products([int(r["id"]) for r in buffered])
            if has_custom
            else {}
        )
        for r in buffered:
            info = ref_map.get(r.get("reference_id")) or {}
            r["reference_code"] = info.get("code", "")
            r["reference_designation"] = info.get("designation", "")
            yield _row_cells(cols, r, values.get(int(r["id"]), {}))

    for payload in rows_iter:
        batch.append(payload)
        if len(batch) >= _ENRICH_BATCH:
            yield from _flush(batch)
            batch = []
    yield from _flush(batch)


def collect_product_print_rows(
    db: Session,
    search: str,
    product_type: int,
    product_family_id: int,
    reference_id: int,
    columns: list[dict[str, Any]],
    max_rows: int,
) -> tuple[list[list[str]], bool]:
    """Matérialise les lignes filtrées pour la vue imprimable (bornée à ``max_rows``).

    L'impression est une action humaine sur une vue filtrée : on borne le nombre
    de lignes rendues pour protéger la mémoire (imprimer des dizaines de milliers
    de lignes n'a pas de sens). Renvoie ``(lignes, tronqué)`` — ``tronqué`` vrai
    si la sélection dépasse ``max_rows`` (l'écran invite alors à affiner ou à
    utiliser l'export XLS, qui n'est pas borné).
    """
    rows: list[list[str]] = []
    truncated = False
    for cells in iter_product_export_cells(
        db, search, product_type, product_family_id, reference_id, columns
    ):
        if len(rows) >= max_rows:
            truncated = True
            break
        rows.append(cells)
    return rows, truncated
