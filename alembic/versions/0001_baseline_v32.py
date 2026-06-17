"""Baseline : schema MySQL v32 + scripts upgrade_*.sql historiques.

Cette revision ne cree ni ne modifie aucune table : elle marque l'etat actuel
de la base (database/schema_mysql_v32.sql et les scripts upgrade_*.sql deja
appliques) comme point de depart d'Alembic. Sur une base de production deja a
jour, executer ``alembic stamp head`` une seule fois.

Revision ID: baseline_v32
Revises:
Create Date: 2026-06-10

"""
from collections.abc import Sequence

revision: str = "baseline_v32"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Etat initial : rien a faire, le schema existe deja (scripts SQL manuels).
    pass


def downgrade() -> None:
    # Pas de retour en arriere avant la baseline.
    pass
