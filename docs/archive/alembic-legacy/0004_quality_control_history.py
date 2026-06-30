"""Table d'historique des contrôles qualité (audit A27).

``controles_qualite`` ne conserve qu'une ligne par numéro de série (``serial``
UNIQUE) : un re-contrôle écrase le précédent. Cette table ``controles_qualite_historique``
conserve un instantané par enregistrement / réinitialisation.

Création idempotente via la définition du modèle (source de vérité unique,
``app.domain.models``), ``checkfirst=True`` : aucune action si la table existe
déjà (créée par ``ensure_quality_control_schema`` au démarrage).

Revision ID: 0004_quality_control_history
Revises: 0003_add_emplacement_index
Create Date: 2026-06-27
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

from app.domain.models import QualityControlHistory

revision: str = "0004_quality_control_history"
down_revision: str | None = "0003_add_emplacement_index"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    QualityControlHistory.__table__.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    QualityControlHistory.__table__.drop(bind=bind, checkfirst=True)
