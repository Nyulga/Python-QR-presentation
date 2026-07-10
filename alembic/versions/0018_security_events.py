"""Journal des bugs — Lot 5 observabilité : événements sécurité (v2.71.0).

Objectif :
  Créer la table ``security_events``, distincte de ``error_logs`` : trace les
  tentatives refusées (CSRF invalide, rôle insuffisant, rate-limit login/SAV,
  réseau non autorisé) plutôt que les vraies exceptions applicatives. Alimentée
  en best-effort par ``app.core.logging.record_security_event``.

Tables ou données concernées :
  Création de ``security_events`` (id, event_type, severity, source, method,
  path, username, user_id FK, client_ip, user_agent, message,
  metadata_json_redacted, resolved, created_at).

Impact fonctionnel :
  Aucun sur l'existant : nouvelle table isolée, purement additive.

Compatibilité avec l'existant :
  Additive (nouvelle table) → non bloquant.

Sauvegarde nécessaire :
  Oui (toute migration de schéma) — dumps quotidiens apsys-backup + archive.

Procédure de retour arrière :
  ``downgrade`` supprime la table (réversible).

Revision ID: 0018_security_events
Revises: 0017_error_log_occurrences
Create Date: 2026-07-09
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0018_security_events"
down_revision: str | None = "0017_error_log_occurrences"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "security_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False, server_default="warning"),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("method", sa.String(length=10), nullable=True),
        sa.Column("path", sa.String(length=255), nullable=True),
        sa.Column("username", sa.String(length=150), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("client_ip", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("metadata_json_redacted", sa.Text(), nullable=True),
        sa.Column("resolved", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_security_events_event_type"), "security_events", ["event_type"], unique=False
    )
    op.create_index(
        op.f("ix_security_events_severity"), "security_events", ["severity"], unique=False
    )
    op.create_index(
        op.f("ix_security_events_created_at"), "security_events", ["created_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_security_events_created_at"), table_name="security_events")
    op.drop_index(op.f("ix_security_events_severity"), table_name="security_events")
    op.drop_index(op.f("ix_security_events_event_type"), table_name="security_events")
    op.drop_table("security_events")
