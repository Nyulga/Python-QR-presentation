"""Distributeurs SAV + correspondance client → distributeur (v2.60.0).

Objectif :
  Router le bouton SAV de la fiche publique vers le distributeur du client chez
  qui le produit a été expédié (email pré-rempli). On introduit un référentiel
  de distributeurs et une correspondance légère « nom de client → distributeur »
  (le champ ``client`` du produit reste un texte libre).

Tables ou données concernées :
  Création de ``distributeurs`` (nom, email_sav, telephone, site_url, actif) et
  ``client_distributeurs`` (client unique → distributeur_id).

Impact fonctionnel :
  Aucun sur l'existant tant qu'aucune correspondance n'est saisie : le bouton
  SAV public conserve son comportement actuel (asset par famille). Additive.

Compatibilité avec l'existant :
  Additive (nouvelles tables isolées) → non bloquant.

Sauvegarde nécessaire :
  Oui (toute migration de schéma) — dumps quotidiens apsys-backup + archive.

Procédure de retour arrière :
  ``downgrade`` supprime les deux tables (réversible).

Revision ID: 0010_add_distributeurs
Revises: 0009_add_delivery_notes
Create Date: 2026-07-08
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0010_add_distributeurs"
down_revision: str | None = "0009_add_delivery_notes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "distributeurs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("nom", sa.String(length=150), nullable=False),
        sa.Column("email_sav", sa.String(length=190), nullable=False),
        sa.Column("telephone", sa.String(length=50), nullable=True),
        sa.Column("site_url", sa.String(length=255), nullable=True),
        sa.Column("actif", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "client_distributeurs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("client", sa.String(length=150), nullable=False),
        sa.Column("distributeur_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["distributeur_id"], ["distributeurs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("client"),
    )


def downgrade() -> None:
    op.drop_table("client_distributeurs")
    op.drop_table("distributeurs")
