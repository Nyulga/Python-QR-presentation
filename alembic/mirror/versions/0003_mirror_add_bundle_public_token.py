"""Jeton opaque public des bundles dans le miroir (audit LOT 4b).

Ajoute ``public_token`` à ``mirror_public_bundles`` : clé de résolution publique
des bundles à la place du numéro BDL. La table miroir est réécrite à chaque
synchronisation (DELETE+INSERT par ``MirrorSyncService``) ; cette colonne est
alimentée par la sync et interrogée par ``read_public_bundle_by_token``.

``IF NOT EXISTS`` : idempotent sur une base miroir déjà alimentée.

Revision ID: 0003_mirror_add_bundle_public_token
Revises: 0002_mirror_add_public_token
Create Date: 2026-06-30
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003_mirror_add_bundle_public_token"
down_revision: str | None = "0002_mirror_add_public_token"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE mirror_public_bundles
          ADD COLUMN IF NOT EXISTS public_token VARCHAR(32) NULL
        """
    )
    op.execute(
        """
        ALTER TABLE mirror_public_bundles
          ADD UNIQUE KEY IF NOT EXISTS uq_mirror_public_bundles_public_token (public_token)
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE mirror_public_bundles
          DROP INDEX IF EXISTS uq_mirror_public_bundles_public_token
        """
    )
    op.execute(
        "ALTER TABLE mirror_public_bundles DROP COLUMN IF EXISTS public_token"
    )
