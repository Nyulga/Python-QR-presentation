"""Suppression des tables CMS (modules CMS intranet + public retirés).

Le CMS intranet (`/cms/intranet`) et le CMS site public (`/cms/public`) ont été
supprimés de l'application. Cette révision retire leurs tables.

``DROP TABLE IF EXISTS`` : idempotent. Étape de déploiement explicite
(cf. docs/DEPLOY_MIGRATIONS.md) — jamais lancée au démarrage de l'app.

Revision ID: 0005_drop_cms_tables
Revises: 0004_quality_control_history
Create Date: 2026-06-27
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0005_drop_cms_tables"
down_revision: str | None = "0004_quality_control_history"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("DROP TABLE IF EXISTS cms_media")
    op.execute("DROP TABLE IF EXISTS cms_contents")


def downgrade() -> None:
    # Non réversible : les modèles CmsContent/CmsMedia ont été supprimés du code.
    raise NotImplementedError(
        "Réintroduction des tables CMS non supportée (modules CMS retirés). "
        "Restaurer depuis une sauvegarde si nécessaire."
    )
