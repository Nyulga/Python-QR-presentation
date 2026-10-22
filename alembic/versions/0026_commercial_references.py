"""Références commerciales : catalogue plat + lien article + satellites publics copiés.

Objectif :
  Dédoubler le catalogue de références (décision PO 2026-10-21, mission
  v1.2.0) : l'existant ``product_references`` devient la référence ARTICLE
  (interne — rien n'y change) ; un NOUVEAU catalogue PLAT ``commercial_references``
  porte l'identité PUBLIQUE (code + désignation) et ses deux satellites
  (politique de publication, specs de plaque signalétique). Chaque référence
  article pointe OBLIGATOIREMENT vers sa commerciale.

Tables ou données concernées :
  - ``commercial_references`` (NOUVELLE) : id, code UNIQUE (80), designation
    (255), is_active, sort_order, created_at, updated_at — catalogue plat
    (pas de sous-ensemble/famille).
  - ``commercial_reference_publication_fields`` (NOUVELLE) : calque de
    ``reference_publication_fields`` avec FK → ``commercial_references``
    (ON DELETE CASCADE, index, UNIQUE (reference_id, surface, field_key)).
  - ``commercial_reference_nameplate_specs`` (NOUVELLE) : calque de
    ``reference_nameplate_specs`` avec FK → ``commercial_references``.
  - ``product_references.commercial_reference_id`` (NOUVELLE colonne) : FK
    ``commercial_references.id`` ON DELETE RESTRICT, NOT NULL après backfill.
  - SEED dans la même révision : pour CHAQUE ligne de ``product_references``
    (actives ET archivées) → création d'une commerciale COPIE (code,
    désignation, is_active, sort_order), lien, puis COPIE de ses lignes
    ``reference_publication_fields`` et ``reference_nameplate_specs`` vers les
    tables commerciales (mêmes surfaces/clés/ordres). Collision de code
    impossible : l'unicité de ``product_references.code`` est la même contrainte.

Impact fonctionnel :
  Aucun à la migration seule : les consommateurs publics basculent dans le même
  lot (code applicatif). Les lignes d'origine (publication + plaque article) NE
  SONT PAS supprimées ni modifiées — le code cesse simplement de les lire
  (contrainte PO ABSOLUE : aucune donnée de base effacée ou altérée).

Compatibilité avec l'existant :
  PUREMENT ADDITIVE : 3 nouvelles tables + 1 nouvelle colonne + copies. Aucun
  DELETE/UPDATE destructif, AUCUN changement de type d'une colonne existante
  (piège archive : un ajout de colonne est géré par ``archive-setup``, un
  changement de type ne l'est pas). Les chaînes mirror/portal/legacy sont
  intouchées.

Sauvegarde nécessaire :
  Oui (toute migration de schéma) — dumps quotidiens apsys-backup + archive.

Procédure de test :
  ``tests/test_ref_article_commerciale_migration.py`` (testcontainers MariaDB) :
  seed complet (copie + liens + copies publication/plaque), tables existantes
  intouchées, cycle upgrade → downgrade → upgrade, ``alembic check`` à head.

Procédure de retour arrière :
  ``downgrade`` supprime UNIQUEMENT les objets créés ici : FK + colonne
  ``commercial_reference_id``, puis les 3 tables (satellites d'abord). Les
  données article d'origine sont intactes par construction. Perte assumée :
  les commerciales et politiques/specs éditées après coup disparaissent —
  cohérent tant que le code lecteur est revenu avec.

Risques restants :
  Un backfill sur une base où ``product_references.code`` dépasserait 80
  caractères est impossible (même type copié). RESTRICT sur le lien : une
  commerciale liée n'est pas supprimable par accident.

Revision ID: 0026_commercial_references
Revises: 0025_reference_publication
Create Date: 2026-10-21
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0026_commercial_references"
down_revision: str | None = "0025_reference_publication"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_FK_LINK_NAME = "fk_product_references_commercial_reference_id"


def upgrade() -> None:
    op.create_table(
        "commercial_references",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column(
            "designation",
            sa.String(length=255),
            server_default=sa.text("''"),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_table(
        "commercial_reference_nameplate_specs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("reference_id", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=80), nullable=False),
        sa.Column("value", sa.String(length=255), nullable=True),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["reference_id"], ["commercial_references.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_commercial_reference_nameplate_specs_reference_id"),
        "commercial_reference_nameplate_specs",
        ["reference_id"],
        unique=False,
    )
    op.create_table(
        "commercial_reference_publication_fields",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("reference_id", sa.Integer(), nullable=False),
        sa.Column("surface", sa.String(length=30), nullable=False),
        sa.Column("field_key", sa.String(length=120), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["reference_id"], ["commercial_references.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "reference_id",
            "surface",
            "field_key",
            name="uq_commercial_reference_publication_fields_key",
        ),
    )
    op.create_index(
        op.f("ix_commercial_reference_publication_fields_reference_id"),
        "commercial_reference_publication_fields",
        ["reference_id"],
        unique=False,
    )

    # Colonne de lien, NULLABLE le temps du backfill (aucune ligne existante
    # n'est altérée au-delà de ce remplissage additif).
    op.add_column(
        "product_references",
        sa.Column("commercial_reference_id", sa.Integer(), nullable=True),
    )

    # --- SEED : une commerciale COPIE par référence article + lien + satellites.
    bind = op.get_bind()
    articles = bind.execute(
        sa.text(
            "SELECT id, code, designation, is_active, sort_order "
            "FROM product_references ORDER BY id"
        )
    ).all()
    for article_id, code, designation, is_active, sort_order in articles:
        result = bind.execute(
            sa.text(
                "INSERT INTO commercial_references (code, designation, is_active, sort_order) "
                "VALUES (:code, :designation, :is_active, :sort_order)"
            ),
            {
                "code": code,
                "designation": designation or "",
                "is_active": is_active,
                "sort_order": sort_order,
            },
        )
        commercial_id = result.lastrowid
        bind.execute(
            sa.text(
                "UPDATE product_references SET commercial_reference_id = :cid WHERE id = :aid"
            ),
            {"cid": commercial_id, "aid": article_id},
        )
        # Copie de la politique de publication (ordre d'insertion conservé :
        # SELECT ... ORDER BY id, inséré dans le même ordre).
        bind.execute(
            sa.text(
                "INSERT INTO commercial_reference_publication_fields "
                "(reference_id, surface, field_key, created_at) "
                "SELECT :cid, surface, field_key, created_at "
                "FROM reference_publication_fields WHERE reference_id = :aid ORDER BY id"
            ),
            {"cid": commercial_id, "aid": article_id},
        )
        # Copie des specs de plaque (ordre d'affichage conservé).
        bind.execute(
            sa.text(
                "INSERT INTO commercial_reference_nameplate_specs "
                "(reference_id, label, value, sort_order, created_at) "
                "SELECT :cid, label, value, sort_order, created_at "
                "FROM reference_nameplate_specs WHERE reference_id = :aid ORDER BY id"
            ),
            {"cid": commercial_id, "aid": article_id},
        )

    # Lien obligatoire une fois backfillé + FK RESTRICT (une commerciale liée
    # ne se supprime pas). existing_type = le type POSÉ CI-DESSUS (colonne
    # neuve) — aucun changement de type d'une colonne préexistante.
    op.alter_column(
        "product_references",
        "commercial_reference_id",
        existing_type=sa.Integer(),
        nullable=False,
    )
    op.create_foreign_key(
        _FK_LINK_NAME,
        "product_references",
        "commercial_references",
        ["commercial_reference_id"],
        ["id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    # Uniquement les objets créés ici ; les données article d'origine
    # (publication + plaque comprises) n'ont jamais été modifiées.
    op.drop_constraint(_FK_LINK_NAME, "product_references", type_="foreignkey")
    op.drop_column("product_references", "commercial_reference_id")
    # DROP TABLE emporte index/contraintes/FK (leçon MariaDB de 0024).
    op.drop_table("commercial_reference_publication_fields")
    op.drop_table("commercial_reference_nameplate_specs")
    op.drop_table("commercial_references")
