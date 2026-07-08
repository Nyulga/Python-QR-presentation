"""Fiche Client : registre unique des clients (v2.63.0).

Objectif :
  Reconception : « Distributeurs SAV » devient un registre de **Clients**. Chaque
  client porte son propre contact SAV. Le champ ``client`` des fiches produit
  référencera ce registre (menu déroulant). On abandonne la correspondance
  séparée client → distributeur.

Tables ou données concernées :
  - suppression de ``client_distributeurs`` ;
  - renommage ``distributeurs`` → ``clients`` + colonne ``adresse``,
    ``email_sav`` rendu NULLABLE, ``nom`` rendu UNIQUE.

Impact fonctionnel :
  Le routage SAV public passe désormais par l'email de la fiche client (résolu
  par nom) au lieu de la correspondance. Registre repart de zéro (les tables
  d'origine n'ont jamais été peuplées en production).

Compatibilité avec l'existant :
  Renommage + colonnes additives ; ``nom`` UNIQUE suppose l'absence de doublons
  (tables vides en prod → non bloquant).

Sauvegarde nécessaire :
  Oui (toute migration de schéma) — dumps quotidiens apsys-backup + archive.

Procédure de retour arrière :
  ``downgrade`` restaure ``distributeurs`` + ``client_distributeurs``.

Revision ID: 0012_clients_registry
Revises: 0011_qc_rule_procedure
Create Date: 2026-07-08
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012_clients_registry"
down_revision: str | None = "0011_qc_rule_procedure"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_table("client_distributeurs")
    op.rename_table("distributeurs", "clients")
    op.add_column("clients", sa.Column("adresse", sa.String(length=255), nullable=True))
    op.alter_column(
        "clients", "email_sav", existing_type=sa.String(length=190), nullable=True
    )
    op.create_unique_constraint("uq_clients_nom", "clients", ["nom"])


def downgrade() -> None:
    op.drop_constraint("uq_clients_nom", "clients", type_="unique")
    op.alter_column(
        "clients", "email_sav", existing_type=sa.String(length=190), nullable=False
    )
    op.drop_column("clients", "adresse")
    op.rename_table("clients", "distributeurs")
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
