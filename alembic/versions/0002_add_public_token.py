"""Ajout du jeton opaque public sur Serial_Number (audit LOT 4 — anti-énumération).

Objectif :
  Ajouter la colonne ``public_token`` (clé d'accès des liens QR publics, à la
  place du numéro de série énumérable) + backfiller les lignes existantes.

Tables ou données concernées :
  ``Serial_Number`` — ajout colonne ``public_token VARCHAR(32) NULL UNIQUE``,
  puis attribution d'un jeton à chaque produit déjà présent.

Impact fonctionnel :
  Aucun pour l'app intranet. Côté public, les liens QR passeront aux jetons
  (cf. MirrorSyncService + app/public_main.py). Le numéro de série reste affiché.

Compatibilité avec l'existant :
  Colonne NULLABLE → l'ajout n'échoue pas sur des lignes existantes. Le backfill
  remplit tous les produits actuels ; les futures créations posent le jeton à
  l'INSERT (cf. ProductWriteMixin).

Sauvegarde nécessaire :
  Oui (toute migration de schéma) — dumps quotidiens apsys-backup + archive.

Procédure de retour arrière :
  ``downgrade`` supprime la contrainte UNIQUE puis la colonne (réversible).

Risques restants :
  Backfill ligne à ligne (volume modeste attendu) ; collision de jeton sur
  80 bits négligeable, la contrainte UNIQUE la rejetterait le cas échéant.

Revision ID: 0002_add_public_token
Revises: 0001_initial_production_schema
Create Date: 2026-06-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.domain.services.public_token import generate_public_token

revision: str = "0002_add_public_token"
down_revision: str | None = "0001_initial_production_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Colonne nullable (ajout non bloquant sur lignes existantes).
    op.add_column(
        "Serial_Number",
        sa.Column("public_token", sa.String(length=32), nullable=True),
    )

    # 2. Backfill : un jeton opaque par produit existant. Boucle Python car le
    #    jeton est aléatoire (pas exprimable en SQL pur portable). Volume modeste.
    connection = op.get_bind()
    ids = [row[0] for row in connection.execute(sa.text("SELECT id FROM Serial_Number"))]
    for product_id in ids:
        connection.execute(
            sa.text("UPDATE Serial_Number SET public_token = :token WHERE id = :id"),
            {"token": generate_public_token(), "id": product_id},
        )

    # 3. Contrainte UNIQUE (les NULL restants ne s'entrechoquent pas en MariaDB,
    #    mais après backfill toutes les lignes ont un jeton distinct).
    op.create_unique_constraint(
        "uq_serial_number_public_token", "Serial_Number", ["public_token"]
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_serial_number_public_token", "Serial_Number", type_="unique"
    )
    op.drop_column("Serial_Number", "public_token")
