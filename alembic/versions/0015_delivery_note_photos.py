"""Photos d'emballage des bons de livraison (#9).

Objectif :
  Permettre d'attacher des PHOTOS D'EMBALLAGE (prises à l'expédition, app mobile)
  à un bon de livraison, pour la traçabilité INTERNE. Contenu binaire stocké en
  base (comme le PDF de procédure QC) — aucun volume disque requis.

Tables ou données concernées :
  Nouvelle table ``delivery_note_photos`` (id, delivery_note_id FK CASCADE, image
  LONGBLOB, content_type, filename, uploaded_by_*, created_at).

Impact fonctionnel :
  Aucun tant qu'aucune photo n'est envoyée (table vide).

Compatibilité avec l'existant :
  Table neuve, aucune colonne existante touchée → ajout non bloquant.

Sauvegarde nécessaire :
  Oui (toute migration de schéma).

Procédure de retour arrière :
  ``downgrade`` supprime la table (réversible).

Revision ID: 0015_delivery_note_photos
Revises: 0014_reference_nameplate_specs
Create Date: 2026-07-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision: str = "0015_delivery_note_photos"
down_revision: str | None = "0014_reference_nameplate_specs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "delivery_note_photos",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("delivery_note_id", sa.Integer(), nullable=False),
        sa.Column(
            "image",
            sa.LargeBinary().with_variant(mysql.LONGBLOB(), "mysql"),
            nullable=False,
        ),
        sa.Column("content_type", sa.String(length=100), nullable=True),
        sa.Column("filename", sa.String(length=200), nullable=True),
        sa.Column("uploaded_by_user_id", sa.Integer(), nullable=True),
        sa.Column("uploaded_by_username", sa.String(length=100), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.ForeignKeyConstraint(["delivery_note_id"], ["delivery_notes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["uploaded_by_user_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index(
        "ix_delivery_note_photos_delivery_note_id",
        "delivery_note_photos",
        ["delivery_note_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_delivery_note_photos_delivery_note_id", table_name="delivery_note_photos"
    )
    op.drop_table("delivery_note_photos")
