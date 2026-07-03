"""Ajout du référentiel des références (3e niveau catalogue).

Objectif :
  Introduire les « références » (versions) d'un sous-ensemble : un code court +
  une désignation claire. Nouvelle table ``product_references`` + colonne
  ``Serial_Number.reference_id`` (le n° de série pointera vers sa référence).

Tables ou données concernées :
  - ``product_references`` (NOUVELLE) : id, sous_ensemble_id (FK CASCADE),
    family_id (FK SET NULL), code (UNIQUE global), designation, is_active,
    sort_order, created_at, updated_at.
  - ``Serial_Number`` : ajout colonne ``reference_id`` (FK SET NULL, NULLABLE).

Impact fonctionnel :
  Additif. Aucun produit existant n'a de référence (colonne NULLABLE) ; la
  saisie obligatoire d'une référence à l'affectation est portée par l'UI/API
  (lots suivants). Aucune donnée existante modifiée.

Compatibilité avec l'existant :
  Table + colonne NULLABLE → ajout non bloquant, rétrocompatible.

Sauvegarde nécessaire :
  Oui (toute migration de schéma) — dumps quotidiens apsys-backup + archive.

Procédure de test :
  ``migrate upgrade`` sur MariaDB 11.4 (testcontainers, cf.
  tests/test_alembic_no_drift.py) + tests repository SQLite.

Procédure de retour arrière :
  ``downgrade`` supprime la colonne ``reference_id`` puis la table
  ``product_references`` (réversible, aucune perte de donnée métier existante).

Risques restants :
  Aucun (additif). Le backfill d'une référence par défaut par sous-ensemble
  (nécessaire pour descendre la portée QC/perso au niveau référence) interviendra
  dans un lot ultérieur, avec sa propre migration de données.

Revision ID: 0005_add_product_references
Revises: 0003_add_bundle_public_token
Create Date: 2026-07-01
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_add_product_references"
down_revision: str | None = "0003_add_bundle_public_token"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "product_references",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("sous_ensemble_id", sa.Integer(), nullable=False),
        sa.Column("family_id", sa.Integer(), nullable=True),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("designation", sa.String(length=255), server_default=sa.text("''"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["family_id"], ["product_families.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["sous_ensemble_id"], ["sous_ensemble_produit.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index(
        op.f("ix_product_references_sous_ensemble_id"),
        "product_references",
        ["sous_ensemble_id"],
        unique=False,
    )
    op.add_column("Serial_Number", sa.Column("reference_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_serial_number_reference_id",
        "Serial_Number",
        "product_references",
        ["reference_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_serial_number_reference_id", "Serial_Number", type_="foreignkey")
    op.drop_column("Serial_Number", "reference_id")
    op.drop_index(op.f("ix_product_references_sous_ensemble_id"), table_name="product_references")
    op.drop_table("product_references")
