"""Procédure de contrôle qualité : texte d'aide + PDF par point de contrôle (v2.61.0).

Objectif :
  Permettre à l'admin d'attacher, à chaque règle/point de contrôle qualité, un
  texte d'aide (info-bulle opérateur) et un PDF de procédure uploadé. L'opérateur
  voit un bouton (i) + peut ouvrir la procédure pendant le contrôle (web + mobile).

Tables ou données concernées :
  Ajout de 4 colonnes à ``quality_control_rules`` : ``help_text`` (Text),
  ``procedure_pdf`` (LONGBLOB), ``procedure_pdf_filename``, ``procedure_pdf_content_type``.

Impact fonctionnel :
  Aucun sur l'existant (colonnes NULL par défaut). Additive.

Compatibilité avec l'existant :
  Additive (colonnes nullables) → non bloquant.

Sauvegarde nécessaire :
  Oui (toute migration de schéma) — dumps quotidiens apsys-backup + archive.

Procédure de retour arrière :
  ``downgrade`` supprime les 4 colonnes (réversible ; les PDF stockés sont perdus).

Revision ID: 0011_qc_rule_procedure
Revises: 0010_add_distributeurs
Create Date: 2026-07-08
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011_qc_rule_procedure"
down_revision: str | None = "0010_add_distributeurs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("quality_control_rules", sa.Column("help_text", sa.Text(), nullable=True))
    op.add_column("quality_control_rules", sa.Column("procedure_pdf", sa.LargeBinary(), nullable=True))
    op.add_column(
        "quality_control_rules",
        sa.Column("procedure_pdf_filename", sa.String(length=200), nullable=True),
    )
    op.add_column(
        "quality_control_rules",
        sa.Column("procedure_pdf_content_type", sa.String(length=100), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("quality_control_rules", "procedure_pdf_content_type")
    op.drop_column("quality_control_rules", "procedure_pdf_filename")
    op.drop_column("quality_control_rules", "procedure_pdf")
    op.drop_column("quality_control_rules", "help_text")
