"""Cles d'idempotence de l'API mobile 1.2 : table ``idempotency_keys``.

Objectif :
  Durcissement C4 (contrat API mobile 1.2) — persister les reponses des
  endpoints batch MUTANTS indexees par ``(utilisateur, endpoint, cle)`` pour
  garantir l'idempotence : un rejeu de la meme requete (meme corps) renvoie la
  reponse d'origine sans re-executer l'operation ; un corps different sur la
  meme cle est un conflit ; une cle expiree est refusee (jamais de
  re-execution silencieuse). Cf. ``app/domain/repositories/idempotency.py`` et
  docs/api/MOBILE_API_1_2.md.

Tables ou donnees concernees :
  - ``idempotency_keys`` (NOUVELLE) :
      ``id`` (PK BIGINT autoincrement), ``scope_user_id`` (INT), ``endpoint``
      (VARCHAR 100), ``idempotency_key`` (VARCHAR 64), ``request_hash``
      (VARCHAR 64, sha256 hex du corps canonique), ``status_code`` (INT),
      ``response_json`` (TEXT), ``created_at`` (DATETIME), ``expires_at``
      (DATETIME).
  - Unicite ``(scope_user_id, endpoint, idempotency_key)`` : serialise deux
    rejeux concurrents (le perdant relit et rejoue la reponse du gagnant).
  - Index ``expires_at`` : purge efficace des cles perimees (retention 7 j).

Impact fonctionnel :
  Aucun sur l'APK 1.1.2 (nouvelle surface, en-tete ``Idempotency-Key`` OPT-IN).
  Les endpoints batch 1.2 ecrivent leur reponse ici dans la MEME transaction que
  l'operation (atomicite).

Compatibilite avec l'existant :
  Table isolee, aucune FK vers les tables metier (le scope utilisateur est un
  simple entier, pas une contrainte referentielle : la purge d'un compte ne doit
  pas casser l'historique d'idempotence, court-vivant de toute facon).

Sauvegarde necessaire :
  Oui (toute migration de schema). Deploiement : rebuild de TOUTES les images
  avant ``migrate upgrade``.

Procedure de test :
  ``migrate upgrade`` sur MariaDB 11.4 (testcontainers,
  tests/test_mobile_idempotency.py::test_migration_0023_*) : table + contrainte
  d'unicite + index crees ; ``alembic check`` sans derive ; downgrade reversible.

Procedure de retour arriere :
  ``downgrade`` supprime la table ``idempotency_keys``. Aucune donnee metier
  perdue (la table ne contient que des reponses d'idempotence rejouables,
  regenerees au prochain appel).

Risques restants :
  Aucun connu.

Revision ID: 0023_idempotency_keys
Revises: 0022_document_counters
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0023_idempotency_keys"
down_revision: str | None = "0022_document_counters"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "idempotency_keys",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("scope_user_id", sa.Integer(), nullable=False),
        sa.Column("endpoint", sa.String(length=100), nullable=False),
        sa.Column("idempotency_key", sa.String(length=64), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("response_json", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "scope_user_id", "endpoint", "idempotency_key", name="uq_idempotency_scope_key"
        ),
    )
    op.create_index("ix_idempotency_expires_at", "idempotency_keys", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_idempotency_expires_at", table_name="idempotency_keys")
    op.drop_table("idempotency_keys")
