-- APSYS QR v1.5.9 - utilisateur public lecture seule pour la base miroir.
-- A executer en root MariaDB apres creation de la base apsys_qr_mirror.
-- Remplacer CHANGE_ME_PUBLIC_READER_PASSWORD par un mot de passe long et unique.

CREATE USER IF NOT EXISTS 'apsys_qr_public_reader'@'%'
  IDENTIFIED BY 'CHANGE_ME_PUBLIC_READER_PASSWORD';

CREATE TABLE IF NOT EXISTS apsys_qr_mirror.mirror_public_assets (
  asset_key VARCHAR(80) NOT NULL PRIMARY KEY,
  enabled TINYINT(1) NOT NULL DEFAULT 0,
  title VARCHAR(120) NOT NULL,
  filename VARCHAR(180) NULL,
  content_type VARCHAR(100) NULL,
  content LONGBLOB NULL,
  external_url TEXT NULL,
  mail_subject_template TEXT NULL,
  mail_body_header_template TEXT NULL,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
    ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS apsys_qr_mirror.mirror_public_family_assets (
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
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

GRANT SELECT
  ON apsys_qr_mirror.mirror_public_product_sheets
  TO 'apsys_qr_public_reader'@'%';

GRANT SELECT
  ON apsys_qr_mirror.mirror_public_assets
  TO 'apsys_qr_public_reader'@'%';

GRANT SELECT
  ON apsys_qr_mirror.mirror_public_family_assets
  TO 'apsys_qr_public_reader'@'%';

FLUSH PRIVILEGES;

SHOW GRANTS FOR 'apsys_qr_public_reader'@'%';
