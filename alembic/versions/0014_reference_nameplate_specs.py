"""Plaque signalétique publique (#6) : lignes « Conformité » par référence.

Objectif :
  Permettre à chaque référence de porter ses propres lignes de plaque
  signalétique (section Conformité : Alimentation, Puissance, Classe élec., IP…),
  affichées sur la fiche publique. L'identité fabricant reste un réglage GLOBAL
  (``app_settings``, pas de schéma) ; l'identification vient du produit.

Tables ou données concernées :
  Nouvelle table ``reference_nameplate_specs`` (id, reference_id FK CASCADE,
  label, value, sort_order, created_at).

Impact fonctionnel :
  Aucun tant qu'aucune ligne n'est saisie (table vide = pas de section Conformité).

Compatibilité avec l'existant :
  Table neuve, aucune colonne existante touchée → ajout non bloquant.

Sauvegarde nécessaire :
  Oui (toute migration de schéma) — dumps quotidiens apsys-backup + archive.

Procédure de retour arrière :
  ``downgrade`` supprime la table (réversible).

Revision ID: 0014_reference_nameplate_specs
Revises: 0013_product_invoicing
Create Date: 2026-07-09
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0014_reference_nameplate_specs"
down_revision: str | None = "0013_product_invoicing"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "reference_nameplate_specs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("reference_id", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=80), nullable=False),
        sa.Column("value", sa.String(length=255), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.ForeignKeyConstraint(
            ["reference_id"], ["product_references.id"], ondelete="CASCADE"
        ),
    )
    op.create_index(
        "ix_reference_nameplate_specs_reference_id",
        "reference_nameplate_specs",
        ["reference_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_reference_nameplate_specs_reference_id", table_name="reference_nameplate_specs"
    )
    op.drop_table("reference_nameplate_specs")
