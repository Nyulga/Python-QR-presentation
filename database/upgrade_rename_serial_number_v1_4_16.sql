-- APSYS / Innled QR v1.4.16
-- Renomme la table historique produits_qr en Serial_Number.
-- A executer seulement si la migration automatique au demarrage ne peut pas etre utilisee.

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

CREATE TABLE IF NOT EXISTS Serial_Number (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  serial VARCHAR(100) NOT NULL,
  produit VARCHAR(150) NOT NULL DEFAULT 'Numero de serie non affecte',
  statut VARCHAR(100) NOT NULL DEFAULT 'Stock',
  client VARCHAR(150) NULL DEFAULT NULL,
  date_fab VARCHAR(50) NULL DEFAULT NULL,
  commentaire TEXT NULL DEFAULT NULL,
  updated_by VARCHAR(100) NULL DEFAULT NULL,
  created_by_user_id INT UNSIGNED NULL DEFAULT NULL,
  updated_by_user_id INT UNSIGNED NULL DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  deleted_at DATETIME NULL DEFAULT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_serial_number_serial (serial),
  KEY idx_serial_number_produit (produit),
  KEY idx_serial_number_statut (statut),
  KEY idx_serial_number_deleted_at (deleted_at),
  KEY idx_serial_number_created_at (created_at),
  KEY idx_serial_number_created_by_user_id (created_by_user_id),
  KEY idx_serial_number_updated_by_user_id (updated_by_user_id),
  CONSTRAINT fk_serial_number_created_by_user_id
    FOREIGN KEY (created_by_user_id) REFERENCES users(id)
    ON DELETE SET NULL,
  CONSTRAINT fk_serial_number_updated_by_user_id
    FOREIGN KEY (updated_by_user_id) REFERENCES users(id)
    ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
