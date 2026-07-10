"""Journal des bugs — Lot 6 observabilité : signalements utilisateurs (v2.72.0).

Objectif :
  Créer la table ``user_bug_reports`` : permet à n'importe quel utilisateur
  connecté (pas seulement superadmin) de signaler un problème non technique
  (ce qu'il faisait / attendait / a obtenu), avec la page concernée et le
  ``request_id`` courant. Consultable par les superadmins, liaison manuelle
  possible vers une entrée ``error_logs``.

Tables ou données concernées :
  Création de ``user_bug_reports`` (id, user_id FK, username, page,
  request_id, what_was_doing, what_was_expected, what_was_obtained, status,
  linked_error_log_id FK, created_at).

Impact fonctionnel :
  Aucun sur l'existant : nouvelle table isolée, purement additive.

Compatibilité avec l'existant :
  Additive (nouvelle table) → non bloquant.

Sauvegarde nécessaire :
  Oui (toute migration de schéma) — dumps quotidiens apsys-backup + archive.

Procédure de retour arrière :
  ``downgrade`` supprime la table (réversible).

Revision ID: 0019_user_bug_reports
Revises: 0018_security_events
Create Date: 2026-07-09
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0019_user_bug_reports"
down_revision: str | None = "0018_security_events"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_bug_reports",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("username", sa.String(length=150), nullable=True),
        sa.Column("page", sa.String(length=255), nullable=True),
        sa.Column("request_id", sa.String(length=20), nullable=True),
        sa.Column("what_was_doing", sa.Text(), nullable=True),
        sa.Column("what_was_expected", sa.Text(), nullable=True),
        sa.Column("what_was_obtained", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="open"),
        sa.Column("linked_error_log_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["linked_error_log_id"], ["error_logs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_user_bug_reports_status"), "user_bug_reports", ["status"], unique=False
    )
    op.create_index(
        op.f("ix_user_bug_reports_created_at"), "user_bug_reports", ["created_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_user_bug_reports_created_at"), table_name="user_bug_reports")
    op.drop_index(op.f("ix_user_bug_reports_status"), table_name="user_bug_reports")
    op.drop_table("user_bug_reports")
