-- Upgrade v2.6.0 : fiches de fin de fabrication persistees.
--
-- Table snapshot creee a la validation (web ou mobile). Le PDF n'est PAS stocke :
-- rows_json fige l'instantane (champs production + lignes produits) pour permettre
-- une regeneration fidele a la demande. Idempotent (CREATE TABLE IF NOT EXISTS) ;
-- applique automatiquement par ensure_quality_control_schema() au demarrage.

CREATE TABLE IF NOT EXISTS manufacturing_sheets (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  serial VARCHAR(100) NOT NULL,
  ordre_fabrication VARCHAR(255) NULL DEFAULT NULL,
  date_fab VARCHAR(50) NULL DEFAULT NULL,
  product_count INT NOT NULL DEFAULT 0,
  rows_json LONGTEXT NULL DEFAULT NULL,
  created_by_user_id INT UNSIGNED NULL DEFAULT NULL,
  created_by_username VARCHAR(100) NULL DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_manufacturing_sheets_serial (serial),
  KEY idx_manufacturing_sheets_created_at (created_at),
  KEY idx_manufacturing_sheets_ordre (ordre_fabrication),
  CONSTRAINT fk_manufacturing_sheets_created_by_user_id
    FOREIGN KEY (created_by_user_id) REFERENCES users(id)
    ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
