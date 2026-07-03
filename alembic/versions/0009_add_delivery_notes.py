"""Bon de livraison persisté (table ``delivery_notes``).

Objectif :
  Support de la nouvelle expédition logistique par « bon de livraison » (v2.52.0).
  À l'expédition depuis la Logistique, on fige un instantané JSON de l'expédition
  (produits + bundles entiers, champs « logistique ») régénérable en PDF. Même
  principe que ``manufacturing_sheets``. Document interne : pas de page publique,
  donc AUCUNE migration miroir.

Tables ou données concernées :
  Création de la table ``delivery_notes`` (id, serial ``BLxxxxxx`` unique,
  order_number, product_count, bundle_count, rows_json, auteur, date).

Impact fonctionnel :
  Aucun sur l'existant : nouvelle table isolée. La création de bundle en
  logistique est remplacée par le bon de livraison (côté application).

Compatibilité avec l'existant :
  Additive (nouvelle table) → non bloquant.

Sauvegarde nécessaire :
  Oui (toute migration de schéma) — dumps quotidiens apsys-backup + archive.

Procédure de retour arrière :
  ``downgrade`` supprime la table (réversible).

Revision ID: 0009_add_delivery_notes
Revises: 0008_field_manufacturing_sheet
Create Date: 2026-07-03
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009_add_delivery_notes"
down_revision: str | None = "0008_field_manufacturing_sheet"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "delivery_notes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("serial", sa.String(length=100), nullable=False),
        sa.Column("order_number", sa.String(length=255), nullable=True),
        sa.Column("product_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("bundle_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("rows_json", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_by_username", sa.String(length=100), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("serial"),
    )


def downgrade() -> None:
    op.drop_table("delivery_notes")
