-- Innled QR v1.6.3 - medias publics rattaches au Produit.
-- A executer sur la base miroir apsys_qr_mirror avec un compte admin/root.

ALTER TABLE mirror_public_product_sheets
  ADD COLUMN IF NOT EXISTS product_family_id INT NULL AFTER serial;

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
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

GRANT SELECT
  ON apsys_qr_mirror.mirror_public_family_assets
  TO 'apsys_qr_public_reader'@'%';

ALTER TABLE mirror_public_family_assets
  ADD COLUMN IF NOT EXISTS mail_subject_template TEXT NULL AFTER external_url,
  ADD COLUMN IF NOT EXISTS mail_body_header_template TEXT NULL AFTER mail_subject_template;

FLUSH PRIVILEGES;
