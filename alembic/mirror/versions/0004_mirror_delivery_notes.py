"""Publication des bons de livraison au miroir public (mission « rattachement »,
Lot 3).

Ajoute deux tables au miroir public, alimentées par
``MirrorSyncService._sync_public_delivery_notes`` (DELETE+INSERT à chaque
synchro, comme les autres tables miroir) et lues par le portail client
(``app/domain/public_mirror.py``) avec un filtrage multi-tenant DÉRIVÉ à la
lecture (un BL est visible si ≥1 de ses lignes porte une série accessible à
l'entreprise) :

- ``mirror_public_delivery_notes`` : en-tête d'un bon (n° BL + payload des
  colonnes d'en-tête cochées dans la liste blanche dédiée) ;
- ``mirror_public_delivery_note_lines`` : une ligne par produit du bon, portant
  le n° de série produit NORMALISÉ (clé de jointure de visibilité avec
  ``portal_asset_access.normalized_serial`` — JAMAIS affiché), le ``bundle_serial``
  éventuel (lien fiche bundle) et le payload des colonnes de ligne cochées.

Contrairement à la baseline miroir (0001, non réversible car elle supprimerait
tout le jeu public), ces tables sont INTRODUITES par cette révision : leur
downgrade les supprime simplement (données re-synchronisées depuis la source).

``IF NOT EXISTS`` : idempotent sur une base miroir déjà alimentée.

Le compte public ``apsys_portal_public``/``apsys_qr_mirror`` possède déjà
``GRANT SELECT ON apsys_qr_mirror.*`` au niveau BASE : aucun GRANT nouveau, pas
d'angle mort ``information_schema`` — ces tables SONT donc exigées par le
validateur (``REQUIRED_MIRROR_TABLES``).

Revision ID: 0004_mirror_delivery_notes
Revises: 0003_mirror_bundle_public_token
Create Date: 2026-07-22

Note : l'identifiant de révision est court (26 car.) — ``alembic_version.
version_num`` est un ``VARCHAR(32)`` ; un id plus long échoue à l'``UPDATE``.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004_mirror_delivery_notes"
down_revision: str | None = "0003_mirror_bundle_public_token"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS mirror_public_delivery_notes (
          id INT NOT NULL PRIMARY KEY,
          serial VARCHAR(100) NOT NULL,
          payload_json LONGTEXT NULL,
          synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE KEY uq_mirror_public_delivery_notes_serial (serial)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS mirror_public_delivery_note_lines (
          id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
          delivery_note_id INT NOT NULL,
          normalized_serial VARCHAR(100) NOT NULL,
          bundle_serial VARCHAR(100) NULL,
          payload_json LONGTEXT NULL,
          synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          KEY idx_mirror_public_delivery_note_lines_note (delivery_note_id),
          KEY idx_mirror_public_delivery_note_lines_serial (normalized_serial)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )


def downgrade() -> None:
    # Tables INTRODUITES par cette révision : leur suppression réverse exactement
    # la migration (le contenu est re-synchronisé depuis la base source). C'est le
    # même principe que 0003 (qui retire la colonne qu'il ajoute), pas la baseline.
    op.execute("DROP TABLE IF EXISTS mirror_public_delivery_note_lines")
    op.execute("DROP TABLE IF EXISTS mirror_public_delivery_notes")
