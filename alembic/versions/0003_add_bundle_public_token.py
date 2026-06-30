"""Ajout du jeton opaque public sur bundles (audit LOT 4b — anti-énumération).

Objectif :
  Ajouter la colonne ``public_token`` aux bundles (clé d'accès des liens QR
  publics, à la place du numéro BDL énumérable) + backfiller les bundles existants.

Tables ou données concernées :
  ``bundles`` — ajout colonne ``public_token VARCHAR(32) NULL UNIQUE`` + backfill.

Impact fonctionnel :
  Aucun pour l'intranet. Côté public, les liens QR bundle passent aux jetons
  (cf. MirrorSyncService + app/public_main.py route ``/b/{token}``).

Compatibilité avec l'existant :
  Colonne NULLABLE → ajout non bloquant. Backfill de tous les bundles actuels ;
  les futures créations posent le jeton (cf. BundleRepository.create_bundle).

Sauvegarde nécessaire :
  Oui (toute migration de schéma) — dumps quotidiens apsys-backup + archive.

Procédure de retour arrière :
  ``downgrade`` supprime la contrainte UNIQUE puis la colonne (réversible).

Revision ID: 0003_add_bundle_public_token
Revises: 0002_add_public_token
Create Date: 2026-06-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.domain.services.public_token import generate_public_token

revision: str = "0003_add_bundle_public_token"
down_revision: str | None = "0002_add_public_token"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "bundles",
        sa.Column("public_token", sa.String(length=32), nullable=True),
    )

    # Backfill : un jeton opaque par bundle existant (aléatoire → boucle Python).
    connection = op.get_bind()
    ids = [row[0] for row in connection.execute(sa.text("SELECT id FROM bundles"))]
    for bundle_id in ids:
        connection.execute(
            sa.text("UPDATE bundles SET public_token = :token WHERE id = :id"),
            {"token": generate_public_token(), "id": bundle_id},
        )

    op.create_unique_constraint("uq_bundles_public_token", "bundles", ["public_token"])


def downgrade() -> None:
    op.drop_constraint("uq_bundles_public_token", "bundles", type_="unique")
    op.drop_column("bundles", "public_token")
