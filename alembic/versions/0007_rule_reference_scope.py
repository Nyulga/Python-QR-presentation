"""Portée référence des règles qualité (quality_control_rules.reference_id).

Objectif :
  Permettre de scoper une règle de contrôle qualité à une RÉFÉRENCE précise (et
  plus seulement à un sous-ensemble / une famille). Ajoute ``reference_id`` à
  ``quality_control_rules``.

Tables ou données concernées :
  ``quality_control_rules`` — ajout colonne ``reference_id`` (FK CASCADE vers
  ``product_references``, NULLABLE).

Impact fonctionnel :
  Additif. Toutes les règles existantes ont ``reference_id = NULL`` (règle de
  famille/sous-ensemble/produit) → comportement historique inchangé. Une règle
  scopée référence porte AUSSI son ``sous_ensemble_id`` parent ; le résolveur
  exclut ces règles du niveau sous-ensemble pour éviter les doublons.

Compatibilité avec l'existant :
  Colonne NULLABLE → ajout non bloquant, rétrocompatible.

Sauvegarde nécessaire :
  Oui (toute migration de schéma) — dumps quotidiens + archive.

Procédure de test :
  ``migrate upgrade`` sur MariaDB (testcontainers, cf. test_alembic_no_drift)
  + tests repository SQLite (test_quality_rule_reference_scope).

Procédure de retour arrière :
  ``downgrade`` supprime la FK puis la colonne (réversible ; les règles scopées
  référence redeviendraient de simples règles de sous-ensemble).

Risques restants :
  Aucun (additif). La suppression d'une référence CASCADE ses règles scopées, mais
  ReferenceRepository.delete_unused bloque déjà la suppression d'une référence qui
  porte de la configuration (champs ou règles) — pas de perte silencieuse.

Revision ID: 0007_rule_reference_scope
Revises: 0006_field_reference_scope
Create Date: 2026-07-01
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007_rule_reference_scope"
down_revision: str | None = "0006_field_reference_scope"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "quality_control_rules", sa.Column("reference_id", sa.Integer(), nullable=True)
    )
    op.create_foreign_key(
        "fk_quality_control_rules_reference_id",
        "quality_control_rules",
        "product_references",
        ["reference_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_quality_control_rules_reference_id", "quality_control_rules", type_="foreignkey"
    )
    op.drop_column("quality_control_rules", "reference_id")
