"""Publication des dossiers SAV au miroir public (mission SAV/RMA, lot S5).

Ajoute deux tables au miroir public, alimentées par
``MirrorSyncService._sync_public_rma_cases`` (DELETE+INSERT à chaque synchro,
comme les autres tables miroir) et lues par la page publique ``/r/{jeton}``
(``app/domain/public_mirror.py``) :

- ``mirror_public_rma_cases`` : un dossier consultable par son jeton public. Le
  ``payload_json`` ne contient QUE les champs optionnels effectivement cochés
  dans les réglages Sync SQL (liste blanche EN DUR côté code) ;
- ``mirror_public_rma_comments`` : les commentaires à visibilité ``customer``
  du dossier, l'auteur réduit à un libellé neutre (« Service SAV ») — jamais un
  nom d'utilisateur interne.

INVARIANT STRUCTUREL : le filtrage se fait à la PROJECTION, jamais à
l'affichage. Ces tables ne reçoivent que ce qui a le droit de sortir ; ce qui
n'est pas copié n'existe pas pour l'extérieur. En particulier, aucune colonne de
numéro de série produit n'existe ici (ni index) : le miroir SAV ne doit pas
devenir un annuaire de séries interrogeable — les séries éventuellement publiées
vivent DANS le ``payload_json``, et seulement si le réglage est coché.

``public_token`` est la SEULE clé de lecture (anti-énumération) : le numéro
``RMA-AAAA-XXXXXX`` n'est jamais accepté en entrée d'une route publique. Un
dossier dont le jeton a été révoqué (``rma_cases.public_token`` passé à NULL,
lot S4) n'est tout simplement pas réinséré à la synchro suivante : il disparaît
du miroir.

Déploiement : ces tables sont créées VIDES et le restent tant que l'interrupteur
``rma_public_enabled`` (défaut : éteint) n'a pas été coché par le PO — décision
PO du 2026-07-25, le lot part en production inactif.

Contrairement à la baseline miroir (0001, non réversible car elle supprimerait
tout le jeu public), ces tables sont INTRODUITES par cette révision : leur
downgrade les supprime simplement (données re-synchronisées depuis la source).

``IF NOT EXISTS`` : idempotent sur une base miroir déjà alimentée.

Le compte public ``apsys_portal_public``/``apsys_qr_mirror`` possède déjà
``GRANT SELECT ON apsys_qr_mirror.*`` au niveau BASE : aucun GRANT nouveau, pas
d'angle mort ``information_schema`` — ces tables SONT donc exigées par le
validateur (``REQUIRED_MIRROR_TABLES``).

Revision ID: 0005_mirror_rma_cases
Revises: 0004_mirror_delivery_notes
Create Date: 2026-07-25

Note : l'identifiant de révision est court (21 car.) — ``alembic_version.
version_num`` est un ``VARCHAR(32)`` ; un id plus long échoue à l'``UPDATE``.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005_mirror_rma_cases"
down_revision: str | None = "0004_mirror_delivery_notes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS mirror_public_rma_cases (
          id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
          public_token VARCHAR(64) NOT NULL,
          rma_number VARCHAR(20) NOT NULL,
          status VARCHAR(100) NULL,
          opened_at DATETIME NULL,
          payload_json LONGTEXT NULL,
          synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE KEY uq_mirror_public_rma_cases_token (public_token)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS mirror_public_rma_comments (
          id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
          public_token VARCHAR(64) NOT NULL,
          created_at DATETIME NULL,
          author_label VARCHAR(100) NULL,
          content TEXT NULL,
          synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          KEY idx_mirror_public_rma_comments_token (public_token)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )


def downgrade() -> None:
    # Tables INTRODUITES par cette révision : leur suppression réverse exactement
    # la migration (le contenu est re-synchronisé depuis la base source). Même
    # principe que 0004, pas la baseline.
    op.execute("DROP TABLE IF EXISTS mirror_public_rma_comments")
    op.execute("DROP TABLE IF EXISTS mirror_public_rma_cases")
