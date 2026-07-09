"""Journal des bugs — Lot 1 observabilité : gravité/catégorie/statut + socle (v2.67.0).

Objectif :
  Étendre ``error_logs`` avec les colonnes cibles de la campagne « journal de
  bugs → mini-Sentry » : sévérité/catégorie/statut enrichis, préparation du
  regroupement par empreinte (Lot 2), du contexte enrichi (Lot 3) et du
  workflow de résolution complet (Lot 4). Migration purement additive.

Tables ou données concernées :
  ``error_logs`` (colonnes ajoutées, aucune supprimée) + FK vers ``users``
  (auteur de la requête, résolveur) et auto-référence (doublon).

Impact fonctionnel :
  Aucun sur le comportement existant : ``resolved`` reste alimenté et lu tel
  quel ; les nouvelles colonnes sont nullables ou dotées d'une valeur par
  défaut sûre. ``status`` est rétro-calculé depuis ``resolved`` pour les
  lignes historiques.

Compatibilité avec l'existant :
  Additive uniquement (ADD COLUMN / ADD CONSTRAINT / CREATE INDEX). Aucune
  colonne existante modifiée ou supprimée.

Sauvegarde nécessaire :
  Oui (toute migration de schéma) — dumps quotidiens apsys-backup + archive.

Procédure de retour arrière :
  ``downgrade`` retire les contraintes, index puis colonnes ajoutées.

Revision ID: 0015_error_logs_observability
Revises: 0014_reference_nameplate_specs
Create Date: 2026-07-09
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0015_error_logs_observability"
down_revision: str | None = "0014_reference_nameplate_specs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # --- Classement (rétro-compatible : "resolved" reste alimenté en parallèle) ---
    op.add_column(
        "error_logs",
        sa.Column("severity", sa.String(length=20), nullable=False, server_default="error"),
    )
    op.add_column(
        "error_logs",
        sa.Column("category", sa.String(length=30), nullable=False, server_default="unknown"),
    )
    op.add_column(
        "error_logs",
        sa.Column("status", sa.String(length=20), nullable=False, server_default="open"),
    )

    # --- Regroupement (socle Lot 2 : rempli plus tard, colonnes posées maintenant) ---
    op.add_column("error_logs", sa.Column("fingerprint", sa.String(length=64), nullable=True))
    op.add_column(
        "error_logs",
        sa.Column("occurrence_count", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column("error_logs", sa.Column("first_seen_at", sa.DateTime(), nullable=True))
    op.add_column("error_logs", sa.Column("last_seen_at", sa.DateTime(), nullable=True))

    # --- Contexte enrichi (socle Lot 3) ---
    op.add_column("error_logs", sa.Column("environment", sa.String(length=30), nullable=True))
    op.add_column("error_logs", sa.Column("app_version", sa.String(length=30), nullable=True))
    op.add_column("error_logs", sa.Column("commit_sha", sa.String(length=64), nullable=True))
    op.add_column("error_logs", sa.Column("route_name", sa.String(length=150), nullable=True))
    op.add_column("error_logs", sa.Column("query_string_redacted", sa.Text(), nullable=True))
    op.add_column("error_logs", sa.Column("request_body_redacted", sa.Text(), nullable=True))
    op.add_column("error_logs", sa.Column("user_id", sa.Integer(), nullable=True))
    op.add_column("error_logs", sa.Column("user_role", sa.String(length=20), nullable=True))
    op.add_column("error_logs", sa.Column("user_agent", sa.String(length=255), nullable=True))
    op.add_column("error_logs", sa.Column("referer", sa.String(length=255), nullable=True))

    # --- Workflow de résolution (socle Lot 4) ---
    op.add_column("error_logs", sa.Column("resolved_by_user_id", sa.Integer(), nullable=True))
    op.add_column(
        "error_logs", sa.Column("resolved_by_username", sa.String(length=150), nullable=True)
    )
    op.add_column("error_logs", sa.Column("resolved_at", sa.DateTime(), nullable=True))
    op.add_column("error_logs", sa.Column("resolution_comment", sa.Text(), nullable=True))
    op.add_column("error_logs", sa.Column("fixed_in_version", sa.String(length=30), nullable=True))
    op.add_column(
        "error_logs", sa.Column("linked_github_issue", sa.String(length=255), nullable=True)
    )
    op.add_column(
        "error_logs", sa.Column("linked_github_pr", sa.String(length=255), nullable=True)
    )
    op.add_column(
        "error_logs", sa.Column("linked_commit_sha", sa.String(length=64), nullable=True)
    )
    op.add_column("error_logs", sa.Column("ignored_reason", sa.Text(), nullable=True))
    op.add_column("error_logs", sa.Column("duplicate_of_error_id", sa.Integer(), nullable=True))

    op.create_foreign_key(
        "fk_error_logs_user_id", "error_logs", "users", ["user_id"], ["id"], ondelete="SET NULL"
    )
    op.create_foreign_key(
        "fk_error_logs_resolved_by_user_id",
        "error_logs",
        "users",
        ["resolved_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_error_logs_duplicate_of_error_id",
        "error_logs",
        "error_logs",
        ["duplicate_of_error_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_index("ix_error_logs_status", "error_logs", ["status"])
    op.create_index("ix_error_logs_severity", "error_logs", ["severity"])
    op.create_index("ix_error_logs_category", "error_logs", ["category"])

    # --- Backfill des lignes historiques (spec §13.4) ---
    op.execute("UPDATE error_logs SET status = 'resolved' WHERE resolved = 1")
    op.execute("UPDATE error_logs SET first_seen_at = created_at, last_seen_at = created_at")


def downgrade() -> None:
    op.drop_index("ix_error_logs_category", table_name="error_logs")
    op.drop_index("ix_error_logs_severity", table_name="error_logs")
    op.drop_index("ix_error_logs_status", table_name="error_logs")

    op.drop_constraint(
        "fk_error_logs_duplicate_of_error_id", "error_logs", type_="foreignkey"
    )
    op.drop_constraint(
        "fk_error_logs_resolved_by_user_id", "error_logs", type_="foreignkey"
    )
    op.drop_constraint("fk_error_logs_user_id", "error_logs", type_="foreignkey")

    for column in (
        "duplicate_of_error_id",
        "ignored_reason",
        "linked_commit_sha",
        "linked_github_pr",
        "linked_github_issue",
        "fixed_in_version",
        "resolution_comment",
        "resolved_at",
        "resolved_by_username",
        "resolved_by_user_id",
        "referer",
        "user_agent",
        "user_role",
        "user_id",
        "request_body_redacted",
        "query_string_redacted",
        "route_name",
        "commit_sha",
        "app_version",
        "environment",
        "last_seen_at",
        "first_seen_at",
        "occurrence_count",
        "fingerprint",
        "status",
        "category",
        "severity",
    ):
        op.drop_column("error_logs", column)
