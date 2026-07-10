"""PDF de procédure QC : colonne BLOB → LONGBLOB (recette prod BUG-4).

Objectif :
  ``quality_control_rules.procedure_pdf`` était un ``LargeBinary`` seul, rendu en
  ``BLOB`` MySQL (64 Ko max). Tout PDF de procédure réel (> 64 Ko) échouait à
  l'upload avec ``1406 Data too long for column 'procedure_pdf'``. On passe la
  colonne en ``LONGBLOB`` (comme les photos d'emballage / assets publics).

Tables ou données concernées :
  ``quality_control_rules.procedure_pdf`` (type de colonne uniquement, données
  existantes préservées : BLOB ⊂ LONGBLOB).

Impact fonctionnel :
  Débloque l'upload de PDF de procédure > 64 Ko. Aucun autre changement.

Compatibilité avec l'existant :
  ``MODIFY`` de type élargissant → non destructif à l'upgrade.

Sauvegarde nécessaire :
  Oui (toute migration de schéma).

Procédure de retour arrière :
  ``downgrade`` repasse en BLOB (peut tronquer un PDF > 64 Ko déjà stocké).

Revision ID: 0016_qc_procedure_pdf_longblob
Revises: 0015_delivery_note_photos
Create Date: 2026-07-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision: str = "0016_qc_procedure_pdf_longblob"
down_revision: str | None = "0015_delivery_note_photos"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # LONGBLOB est spécifique à MySQL/MariaDB ; sous SQLite (bancs de test) le type
    # binaire est déjà illimité, rien à faire.
    if op.get_bind().dialect.name == "mysql":
        op.alter_column(
            "quality_control_rules",
            "procedure_pdf",
            existing_type=sa.LargeBinary(),
            type_=mysql.LONGBLOB(),
            existing_nullable=True,
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "mysql":
        op.alter_column(
            "quality_control_rules",
            "procedure_pdf",
            existing_type=mysql.LONGBLOB(),
            type_=sa.LargeBinary(),
            existing_nullable=True,
        )
