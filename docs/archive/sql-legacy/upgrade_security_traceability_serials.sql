-- APSYS QR - securite, tracabilite produit et generations de numeros
-- A executer une seule fois sur une base existante, apres sauvegarde.

SET NAMES utf8mb4;
SET time_zone = '+00:00';

SET @rename_serial_number_sql = IF(
  (SELECT COUNT(*) FROM INFORMATION_SCHEMA.TABLES
   WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'produits_qr') = 1
  AND
  (SELECT COUNT(*) FROM INFORMATION_SCHEMA.TABLES
   WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'Serial_Number') = 0,
  'RENAME TABLE produits_qr TO Serial_Number',
  'SELECT 1'
);
PREPARE rename_serial_number_stmt FROM @rename_serial_number_sql;
EXECUTE rename_serial_number_stmt;
DEALLOCATE PREPARE rename_serial_number_stmt;

UPDATE logs_produits
SET created_at = CURRENT_TIMESTAMP
WHERE created_at IS NULL;

ALTER TABLE users
  ADD COLUMN IF NOT EXISTS session_version INT UNSIGNED NOT NULL DEFAULT 0 AFTER role;

ALTER TABLE Serial_Number
  ADD COLUMN IF NOT EXISTS created_by_user_id INT UNSIGNED NULL DEFAULT NULL AFTER updated_by,
  ADD COLUMN IF NOT EXISTS updated_by_user_id INT UNSIGNED NULL DEFAULT NULL AFTER created_by_user_id;

ALTER TABLE logs_produits
  ADD COLUMN IF NOT EXISTS product_id INT UNSIGNED NULL DEFAULT NULL AFTER serial,
  ADD COLUMN IF NOT EXISTS ip_address VARCHAR(64) NULL DEFAULT NULL AFTER nouvelle_valeur,
  ADD COLUMN IF NOT EXISTS user_agent VARCHAR(255) NULL DEFAULT NULL AFTER ip_address,
  MODIFY created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP;

ALTER TABLE controles_qualite
  MODIFY created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  MODIFY updated_at DATETIME NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP;

CREATE INDEX IF NOT EXISTS idx_serial_number_created_by_user_id ON Serial_Number (created_by_user_id);
CREATE INDEX IF NOT EXISTS idx_serial_number_updated_by_user_id ON Serial_Number (updated_by_user_id);
CREATE INDEX IF NOT EXISTS idx_logs_product_id ON logs_produits (product_id);

CREATE TABLE IF NOT EXISTS app_settings (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  setting_key VARCHAR(100) NOT NULL,
  setting_value TEXT NULL DEFAULT NULL,
  updated_by_user_id INT UNSIGNED NULL DEFAULT NULL,
  updated_by_username VARCHAR(100) NULL DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_app_settings_key (setting_key),
  KEY idx_app_settings_updated_by_user_id (updated_by_user_id),
  CONSTRAINT fk_app_settings_updated_by_user_id
    FOREIGN KEY (updated_by_user_id) REFERENCES users(id)
    ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

ALTER TABLE Serial_Number
  ADD CONSTRAINT fk_serial_number_created_by_user_id
    FOREIGN KEY (created_by_user_id) REFERENCES users(id)
    ON DELETE SET NULL,
  ADD CONSTRAINT fk_serial_number_updated_by_user_id
    FOREIGN KEY (updated_by_user_id) REFERENCES users(id)
    ON DELETE SET NULL;

ALTER TABLE logs_produits
  ADD CONSTRAINT fk_logs_serial_number_id
    FOREIGN KEY (product_id) REFERENCES Serial_Number(id)
    ON DELETE SET NULL;

CREATE TABLE IF NOT EXISTS serial_generations (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  created_by_user_id INT UNSIGNED NULL DEFAULT NULL,
  created_by_username VARCHAR(100) NULL DEFAULT NULL,
  prefix VARCHAR(100) NOT NULL,
  quantity INT UNSIGNED NOT NULL,
  first_serial VARCHAR(100) NULL DEFAULT NULL,
  last_serial VARCHAR(100) NULL DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_serial_generations_user_id (created_by_user_id),
  KEY idx_serial_generations_created_at (created_at),
  CONSTRAINT fk_serial_generations_user_id
    FOREIGN KEY (created_by_user_id) REFERENCES users(id)
    ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS serial_generation_items (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  generation_id INT UNSIGNED NOT NULL,
  serial VARCHAR(100) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_serial_generation_items_generation_serial (generation_id, serial),
  KEY idx_serial_generation_items_serial (serial),
  CONSTRAINT fk_serial_generation_items_generation_id
    FOREIGN KEY (generation_id) REFERENCES serial_generations(id)
    ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
