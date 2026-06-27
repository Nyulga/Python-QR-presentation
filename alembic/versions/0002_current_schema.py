"""Alignement de la baseline sur le schema courant (toutes les tables ORM).

Contexte (audit A11)
--------------------
La revision ``baseline_v32`` ne represente que l'etat ``schema_mysql_v32.sql``
(13 tables, ere v1.x). Depuis, le schema reel a beaucoup evolue : les tables
``bundles``, ``bundle_items``, ``manufacturing_sheets``, ``cms_contents``,
``cms_media``, ``error_logs``, ``product_alerts``, ``user_dashboard_layouts``
(et les colonnes/index associes) sont aujourd'hui creees au demarrage par
``ensure_quality_control_schema()`` et par les scripts ``upgrade_*.sql``.

Cette revision aligne Alembic sur le schema courant **complet** en s'appuyant
sur la source de verite unique : ``Base.metadata`` (app.domain.models), qui
declare l'integralite des 21 tables. ``create_all`` est idempotent
(``checkfirst=True``) : sur une base deja a jour il ne cree rien.

Strategie d'adoption
--------------------
- **Base existante deja a jour** (production) : ``alembic stamp head`` une seule
  fois — rien n'est execute, la base est simplement marquee a jour.
- **Base vierge** (dev / nouveau deploiement) : ``alembic upgrade head`` cree
  toutes les tables, puis ``ensure_quality_control_schema()`` (conserve comme
  filet au demarrage) reconcilie les details bas niveau (index nommes, charset
  utf8mb4, colonnes ajoutees historiquement).

Les evolutions futures du schema doivent passer par de nouvelles revisions
Alembic incrementales (``op.add_column`` / ``op.create_table`` ...), plus par
l'ajout de ``_add_column_if_missing`` dans ``ensure_quality_control_schema()``.

Revision ID: 0002_current_schema
Revises: baseline_v32
Create Date: 2026-06-27
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

from app.domain.models import Base

revision: str = "0002_current_schema"
down_revision: str | None = "baseline_v32"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Idempotent : create_all(checkfirst=True) ne touche pas aux tables existantes.
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)


def downgrade() -> None:
    # Volontairement non reversible : ne jamais supprimer tout le schema (et donc
    # toutes les donnees) via une migration. Restaurer depuis une sauvegarde.
    raise NotImplementedError(
        "Downgrade de la baseline interdit : restaurer depuis une sauvegarde MariaDB."
    )
