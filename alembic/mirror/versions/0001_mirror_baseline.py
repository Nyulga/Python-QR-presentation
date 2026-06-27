"""Baseline du schéma de la base miroir publique (audit A15).

Crée les tables publiées par ``MirrorSyncService`` / ``PublicAssetManager`` :
``mirror_public_product_sheets``, ``mirror_public_bundles`` et
``mirror_public_family_assets``. Le DDL est repris **à l'identique** de l'ancien
DDL inline (``CREATE TABLE IF NOT EXISTS`` dans le code de sync), afin que la
migration soit adoptable sur une base miroir existante sans rien casser.

``IF NOT EXISTS`` : idempotent — sur une base miroir déjà alimentée (créée par
l'ancien DDL inline), ``upgrade`` ne touche à rien ; sinon utiliser ``stamp``
pour marquer la base à jour. Le filet inline reste en place côté code le temps
de la transition (cf. docs/DEPLOY_MIGRATIONS.md).

Revision ID: 0001_mirror_baseline
Revises:
Create Date: 2026-06-27
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001_mirror_baseline"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS mirror_public_product_sheets (
          id INT NOT NULL PRIMARY KEY,
          serial VARCHAR(100) NOT NULL,
          product_family_id INT NULL,
          qr_url TEXT NULL,
          product_family VARCHAR(120) NULL,
          sous_ensemble VARCHAR(150) NULL,
          statut VARCHAR(100) NULL,
          client VARCHAR(150) NULL,
          date_fab VARCHAR(50) NULL,
          commentaire TEXT NULL,
          created_at DATETIME NULL,
          updated_at DATETIME NULL,
          quality_resultat VARCHAR(20) NULL,
          quality_progress VARCHAR(50) NULL,
          quality_updated_at DATETIME NULL,
          custom_values_json LONGTEXT NULL,
          payload_json LONGTEXT NULL,
          visible_fields_json LONGTEXT NOT NULL,
          synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE KEY uq_mirror_public_product_sheets_serial (serial),
          KEY idx_mirror_public_product_sheets_statut (statut)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS mirror_public_bundles (
          id INT NOT NULL PRIMARY KEY,
          serial VARCHAR(100) NOT NULL,
          label VARCHAR(150) NULL,
          payload_json LONGTEXT NULL,
          synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE KEY uq_mirror_public_bundles_serial (serial)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS mirror_public_family_assets (
          product_family_id INT NOT NULL DEFAULT 0,
          asset_key VARCHAR(80) NOT NULL,
          enabled TINYINT(1) NOT NULL DEFAULT 0,
          title VARCHAR(120) NOT NULL,
          filename VARCHAR(180) NULL,
          content_type VARCHAR(100) NULL,
          content LONGBLOB NULL,
          external_url TEXT NULL,
          mail_subject_template TEXT NULL,
          mail_body_header_template TEXT NULL,
          updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            ON UPDATE CURRENT_TIMESTAMP,
          PRIMARY KEY (product_family_id, asset_key),
          KEY idx_mirror_public_family_assets_family (product_family_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )


def downgrade() -> None:
    # Volontairement non réversible : ne jamais supprimer les tables publiques
    # (et leurs données) via une migration. Restaurer depuis une sauvegarde.
    raise NotImplementedError(
        "Downgrade de la baseline miroir interdit : restaurer depuis une sauvegarde."
    )
