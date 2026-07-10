"""Journal des bugs — Lot 2 observabilité : table d'occurrences + index empreinte (v2.68.0).

Objectif :
  Introduire le regroupement des bugs identiques. ``error_logs`` devient le bug
  *groupé* (une ligne par empreinte active, ``occurrence_count`` cumulé) et la
  nouvelle table ``error_log_occurrences`` conserve chaque apparition réelle.
  Ajoute aussi l'index sur ``error_logs.fingerprint`` (recherche du groupe actif
  à chaque exception).

Tables ou données concernées :
  - création de ``error_log_occurrences`` (FK ``error_log_id`` → ``error_logs``
    CASCADE, FK ``user_id`` → ``users`` SET NULL) ;
  - index ``ix_error_logs_fingerprint`` sur ``error_logs``.

Impact fonctionnel :
  Additive uniquement. Les bugs déjà stockés restent lisibles (ils n'ont pas
  d'occurrences détaillées rétroactives ; leur ``occurrence_count`` reste à la
  valeur backfillée au Lot 1). Le regroupement s'applique aux nouvelles erreurs.

Compatibilité avec l'existant :
  Aucune colonne modifiée/supprimée. La nouvelle table doit être ajoutée à
  ``REQUIRED_MAIN_TABLES`` (validation de schéma au boot).

Sauvegarde nécessaire :
  Oui (toute migration de schéma) — dumps quotidiens apsys-backup + archive.

Procédure de retour arrière :
  ``downgrade`` supprime l'index d'empreinte puis la table d'occurrences.

Revision ID: 0017_error_log_occurrences
Revises: 0016_error_logs_observability
Create Date: 2026-07-09
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0017_error_log_occurrences"
down_revision: str | None = "0016_error_logs_observability"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "error_log_occurrences",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("error_log_id", sa.Integer(), nullable=False),
        sa.Column("request_id", sa.String(length=20), nullable=True),
        sa.Column("method", sa.String(length=10), nullable=True),
        sa.Column("path", sa.String(length=255), nullable=True),
        sa.Column("status_code", sa.Integer(), nullable=True),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("traceback", sa.Text(), nullable=True),
        sa.Column("username", sa.String(length=150), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("user_role", sa.String(length=20), nullable=True),
        sa.Column("client_ip", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column("referer", sa.String(length=255), nullable=True),
        sa.Column("query_string_redacted", sa.Text(), nullable=True),
        sa.Column("request_body_redacted", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["error_log_id"], ["error_logs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_error_log_occurrences_error_log_id"),
        "error_log_occurrences",
        ["error_log_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_error_log_occurrences_created_at"),
        "error_log_occurrences",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_error_logs_fingerprint"),
        "error_logs",
        ["fingerprint"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_error_logs_fingerprint"), table_name="error_logs")
    op.drop_index(
        op.f("ix_error_log_occurrences_created_at"), table_name="error_log_occurrences"
    )
    op.drop_index(
        op.f("ix_error_log_occurrences_error_log_id"), table_name="error_log_occurrences"
    )
    op.drop_table("error_log_occurrences")
