"""Jeton opaque public dans le miroir (audit LOT 4 — anti-énumération).

Ajoute ``public_token`` à ``mirror_public_product_sheets`` : clé de résolution
publique des fiches QR à la place du numéro de série. La table miroir est
réécrite à chaque synchronisation (DELETE+INSERT par ``MirrorSyncService``) ;
cette colonne est alimentée par la sync et interrogée par
``read_public_product_by_token`` (app/domain/public_mirror.py).

``IF NOT EXISTS`` : idempotent sur une base miroir déjà alimentée.

Revision ID: 0002_mirror_add_public_token
Revises: 0001_mirror_baseline
Create Date: 2026-06-30
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002_mirror_add_public_token"
down_revision: str | None = "0001_mirror_baseline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Colonne + index unique (chaque produit a un jeton distinct ; la sync
    # remplace toutes les lignes, l'unicité est donc garantie par construction).
    op.execute(
        """
        ALTER TABLE mirror_public_product_sheets
          ADD COLUMN IF NOT EXISTS public_token VARCHAR(32) NULL
        """
    )
    op.execute(
        """
        ALTER TABLE mirror_public_product_sheets
          ADD UNIQUE KEY IF NOT EXISTS uq_mirror_public_product_sheets_public_token (public_token)
        """
    )


def downgrade() -> None:
    # Réversible : la colonne est dérivée (re-remplie par une simple resync).
    op.execute(
        """
        ALTER TABLE mirror_public_product_sheets
          DROP INDEX IF EXISTS uq_mirror_public_product_sheets_public_token
        """
    )
    op.execute(
        "ALTER TABLE mirror_public_product_sheets DROP COLUMN IF EXISTS public_token"
    )
