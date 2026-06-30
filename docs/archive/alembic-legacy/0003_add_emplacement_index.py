"""Index sur Serial_Number.emplacement (audit A18).

L'index manquait alors que ``emplacement`` est filtre en egalite dans les
chemins stock (``stock_list`` / ``count_stock`` : ``emplacement == "Stock"``).
Cree de maniere idempotente : sur une base ou l'index existe deja (cree a la
main ou par un futur ``ensure_*``), la migration ne fait rien.

``updated_by`` n'est volontairement PAS indexe : il n'est utilise qu'en
``LIKE '%...%'`` (joker en tete), qu'un index B-tree ne peut pas exploiter.

Revision ID: 0003_add_emplacement_index
Revises: 0002_current_schema
Create Date: 2026-06-27
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "0003_add_emplacement_index"
down_revision: str | None = "0002_current_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "Serial_Number"
_INDEX = "idx_serial_number_emplacement"


def _index_exists(bind) -> bool:
    return bool(
        bind.execute(
            text(
                """
                SELECT COUNT(*)
                FROM information_schema.statistics
                WHERE table_schema = DATABASE()
                  AND table_name = :table_name
                  AND index_name = :index_name
                """
            ),
            {"table_name": _TABLE, "index_name": _INDEX},
        ).scalar()
        or 0
    )


def upgrade() -> None:
    bind = op.get_bind()
    if not _index_exists(bind):
        op.create_index(_INDEX, _TABLE, ["emplacement"])


def downgrade() -> None:
    bind = op.get_bind()
    if _index_exists(bind):
        op.drop_index(_INDEX, table_name=_TABLE)
