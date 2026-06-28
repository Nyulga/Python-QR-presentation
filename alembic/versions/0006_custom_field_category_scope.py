"""Champs perso scopés sous-ensemble : product_custom_fields.category_id.

Ajoute une portée aux champs personnalisés de fiche : ``category_id`` NULL =
champ global (commun à tous les sous-ensembles), sinon = champ spécifique à ce
sous-ensemble (``sous_ensemble_produit.id``). FK ``ON DELETE CASCADE`` : la
suppression d'un sous-ensemble supprime ses champs spécifiques.

Idempotent (vérifie l'existence colonne / FK / index). Étape de déploiement
explicite (cf. docs/DEPLOY_MIGRATIONS.md) — jamais lancée au démarrage de l'app.

Revision ID: 0006_custom_field_category_scope
Revises: 0005_drop_cms_tables
Create Date: 2026-06-27
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "0006_custom_field_category_scope"
down_revision: str | None = "0005_drop_cms_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "product_custom_fields"
_COLUMN = "category_id"
_INDEX = "idx_product_custom_fields_category_id"
_FK = "fk_product_custom_fields_category_id"


def _column_exists(bind, column: str) -> bool:
    return bool(
        bind.execute(
            text(
                """
                SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = DATABASE()
                  AND table_name = :t AND column_name = :c
                """
            ),
            {"t": _TABLE, "c": column},
        ).scalar()
        or 0
    )


def _constraint_exists(bind, name: str) -> bool:
    return bool(
        bind.execute(
            text(
                """
                SELECT COUNT(*) FROM information_schema.table_constraints
                WHERE table_schema = DATABASE()
                  AND table_name = :t AND constraint_name = :n
                """
            ),
            {"t": _TABLE, "n": name},
        ).scalar()
        or 0
    )


def _index_exists(bind, name: str) -> bool:
    return bool(
        bind.execute(
            text(
                """
                SELECT COUNT(*) FROM information_schema.statistics
                WHERE table_schema = DATABASE()
                  AND table_name = :t AND index_name = :n
                """
            ),
            {"t": _TABLE, "n": name},
        ).scalar()
        or 0
    )


def upgrade() -> None:
    bind = op.get_bind()
    if not _column_exists(bind, _COLUMN):
        op.execute(
            f"ALTER TABLE {_TABLE} ADD COLUMN {_COLUMN} INT UNSIGNED NULL DEFAULT NULL AFTER sort_order"
        )
    if not _index_exists(bind, _INDEX):
        op.create_index(_INDEX, _TABLE, [_COLUMN])
    if not _constraint_exists(bind, _FK):
        op.execute(
            f"ALTER TABLE {_TABLE} ADD CONSTRAINT {_FK} "
            f"FOREIGN KEY ({_COLUMN}) REFERENCES sous_ensemble_produit(id) ON DELETE CASCADE"
        )


def downgrade() -> None:
    bind = op.get_bind()
    if _constraint_exists(bind, _FK):
        op.execute(f"ALTER TABLE {_TABLE} DROP FOREIGN KEY {_FK}")
    if _index_exists(bind, _INDEX):
        op.drop_index(_INDEX, table_name=_TABLE)
    if _column_exists(bind, _COLUMN):
        op.execute(f"ALTER TABLE {_TABLE} DROP COLUMN {_COLUMN}")
