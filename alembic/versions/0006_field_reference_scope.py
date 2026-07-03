"""Portée référence des champs personnalisés (product_custom_fields.reference_id).

Objectif :
  Permettre de scoper un champ personnalisé à une RÉFÉRENCE précise (et plus
  seulement à un sous-ensemble). Ajoute la colonne ``reference_id`` à
  ``product_custom_fields``.

Tables ou données concernées :
  ``product_custom_fields`` — ajout colonne ``reference_id`` (FK CASCADE vers
  ``product_references``, NULLABLE) + index.

Impact fonctionnel :
  Additif. Tous les champs existants ont ``reference_id = NULL`` (champ global ou
  de sous-ensemble) → comportement historique inchangé. Un champ scopé référence
  porte AUSSI son ``category_id`` parent (invariant : les vues globales restent
  propres).

Compatibilité avec l'existant :
  Colonne NULLABLE → ajout non bloquant, rétrocompatible.

Sauvegarde nécessaire :
  Oui (toute migration de schéma) — dumps quotidiens + archive.

Procédure de test :
  ``migrate upgrade`` sur MariaDB (testcontainers, cf. test_alembic_no_drift)
  + tests repository SQLite (test_product_field_reference_scope).

Procédure de retour arrière :
  ``downgrade`` supprime la FK, l'index puis la colonne (réversible ; les champs
  scopés référence redeviendraient de simples champs de sous-ensemble).

Risques restants :
  Aucun (additif). La suppression d'une référence CASCADE ses champs scopés, mais
  ReferenceRepository.delete_unused bloque déjà la suppression d'une référence qui
  porte des champs (aucune perte silencieuse).

Revision ID: 0006_field_reference_scope
Revises: 0005_add_product_references
Create Date: 2026-07-01
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006_field_reference_scope"
down_revision: str | None = "0005_add_product_references"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "product_custom_fields", sa.Column("reference_id", sa.Integer(), nullable=True)
    )
    op.create_index(
        op.f("ix_product_custom_fields_reference_id"),
        "product_custom_fields",
        ["reference_id"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_product_custom_fields_reference_id",
        "product_custom_fields",
        "product_references",
        ["reference_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_product_custom_fields_reference_id", "product_custom_fields", type_="foreignkey"
    )
    op.drop_index(
        op.f("ix_product_custom_fields_reference_id"), table_name="product_custom_fields"
    )
    op.drop_column("product_custom_fields", "reference_id")
