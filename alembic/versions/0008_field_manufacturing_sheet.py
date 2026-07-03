"""Drapeau d'affichage des champs spécifiques dans le PDF de fin de fabrication.

Objectif :
  Permettre d'afficher (ou non) chaque champ personnalisé SPÉCIFIQUE sur le
  document PDF « Fiche de fin de fabrication ». Opt-in : masqué par défaut ; on
  active au cas par cas via un toggle dans la config des champs. Les champs
  GLOBAUX restent toujours sur la fiche (inchangé).

Historique : préparé initialement en ``0004`` sur la branche
``feat/batch-specific-sheet-fields`` (jamais fusionnée). Récupéré ici et
re-chaîné APRÈS la campagne références (``0007``) pour garder la chaîne Alembic
linéaire à une seule tête.

Tables ou données concernées :
  ``product_custom_fields`` — ajout colonne ``show_in_manufacturing_sheet``
  (BOOLEAN NOT NULL DEFAULT 0).

Impact fonctionnel :
  Aucun tant qu'aucun champ n'est activé (server_default 0 = masqué).

Compatibilité avec l'existant :
  Colonne NOT NULL avec ``server_default`` 0 → ajout non bloquant ; les lignes
  existantes prennent « masqué ».

Sauvegarde nécessaire :
  Oui (toute migration de schéma) — dumps quotidiens apsys-backup + archive.

Procédure de retour arrière :
  ``downgrade`` supprime la colonne (réversible).

Revision ID: 0008_field_manufacturing_sheet
Revises: 0007_rule_reference_scope
Create Date: 2026-07-03
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0008_field_manufacturing_sheet"
down_revision: str | None = "0007_rule_reference_scope"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "product_custom_fields",
        sa.Column(
            "show_in_manufacturing_sheet",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )


def downgrade() -> None:
    op.drop_column("product_custom_fields", "show_in_manufacturing_sheet")
