"""Compteurs de documents metier : table ``document_counters`` + seed au max existant.

Objectif :
  Durcissement C1 — remplacer la generation ``COUNT(*)+1`` des numeros de
  documents (bons de livraison, fiches de fin de fabrication, bundles) par un
  compteur persistant monotone, verrouille par ``SELECT ... FOR UPDATE`` a la
  reservation (cf. ``app/domain/repositories/document_counter.py``). Elimine la
  reutilisation d'un numero apres suppression du dernier document et les
  doublons/500 en concurrence.

Tables ou donnees concernees :
  - ``document_counters`` (NOUVELLE) : ``counter_key`` (PK VARCHAR(50)),
    ``next_value`` (BIGINT NOT NULL). Une ligne par type de document.

Seed (initialisation SANS reutilisation) :
  Chaque compteur est initialise a ``MAX(suffixe numerique des serials
  existants) + 1`` pour son type — PAS un ``COUNT`` : sur une base ou des
  documents ont deja ete supprimes, le compteur repart APRES le plus grand
  numero jamais attribue encore present, jamais au-dessous. Base vide → 1.

Impact fonctionnel :
  Aucun changement de format (``{prefixe}{n:06d}`` conserve) ni de contrat
  (routes web/mobile inchangees). Les prochains documents crees prennent le
  numero du compteur au lieu de ``COUNT+1``.

Compatibilite avec l'existant :
  Les serials deja attribues ne sont pas touches. Le seed lit uniquement les
  serials strictement de la forme ``{prefixe}<chiffres>`` (REGEXP) : un serial
  hors format est ignore par le max (aucun ne devrait exister).

Sauvegarde necessaire :
  Oui (toute migration de schema) — dumps quotidiens apsys-backup + archive.
  Deploiement : rebuild de TOUTES les images avant ``migrate upgrade``.

Procedure de test :
  ``migrate upgrade`` sur MariaDB 11.4 (testcontainers, cf.
  tests/test_document_counters.py) : table creee, 3 compteurs semes au max+1
  sur base peuplee, ``alembic check`` sans derive, downgrade reversible,
  upgrade rejoue (scenario de restauration).

Procedure de retour arriere :
  ``downgrade`` supprime la table ``document_counters``. Les repositories
  retombent alors sur le chemin de demarrage a froid (recreation de la ligne au
  max+1 a la prochaine reservation) — aucune perte de numero. Sans risque de
  reutilisation tant que les documents existants ne sont pas eux-memes supprimes
  avant re-upgrade.

Risques restants :
  Aucun connu. Un trou de numerotation apres rollback d'une creation est
  acceptable par conception (jamais une reutilisation).

Revision ID: 0022_document_counters
Revises: 0021_roles_permissions
Create Date: 2026-07-17
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0022_document_counters"
down_revision: str | None = "0021_roles_permissions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "document_counters",
        sa.Column("counter_key", sa.String(length=50), nullable=False),
        sa.Column("next_value", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint("counter_key"),
    )
    _seed_counters()


def _seed_counters() -> None:
    """Seme les 3 compteurs a ``MAX(suffixe numerique) + 1`` par type de document.

    SQL statique par type (noms de tables/prefixes en litteral — aucune
    interpolation de donnee externe). ``SUBSTRING(serial, N)`` extrait le suffixe
    apres le prefixe (indexation 1-based : N = longueur_prefixe + 1) ; le filtre
    ``REGEXP '^PREFIXE[0-9]+$'`` ecarte tout serial hors format avant le CAST.
    """
    bind = op.get_bind()

    # Bons de livraison : prefixe 'BL' (longueur 2 → SUBSTRING a partir de 3).
    delivery_max = bind.execute(
        sa.text(
            "SELECT COALESCE(MAX(CAST(SUBSTRING(serial, 3) AS UNSIGNED)), 0) "
            "FROM delivery_notes WHERE serial REGEXP '^BL[0-9]+$'"
        )
    ).scalar()
    # Fiches de fin de fabrication : prefixe 'FAB' (longueur 3 → SUBSTRING a partir de 4).
    manufacturing_max = bind.execute(
        sa.text(
            "SELECT COALESCE(MAX(CAST(SUBSTRING(serial, 4) AS UNSIGNED)), 0) "
            "FROM manufacturing_sheets WHERE serial REGEXP '^FAB[0-9]+$'"
        )
    ).scalar()
    # Bundles : prefixe 'BDL' (longueur 3 → SUBSTRING a partir de 4).
    bundle_max = bind.execute(
        sa.text(
            "SELECT COALESCE(MAX(CAST(SUBSTRING(serial, 4) AS UNSIGNED)), 0) "
            "FROM bundles WHERE serial REGEXP '^BDL[0-9]+$'"
        )
    ).scalar()

    insert = sa.text(
        "INSERT INTO document_counters (counter_key, next_value) "
        "VALUES (:key, :value)"
    )
    bind.execute(insert, {"key": "delivery_note", "value": int(delivery_max or 0) + 1})
    bind.execute(
        insert, {"key": "manufacturing_sheet", "value": int(manufacturing_max or 0) + 1}
    )
    bind.execute(insert, {"key": "bundle", "value": int(bundle_max or 0) + 1})


def downgrade() -> None:
    op.drop_table("document_counters")
