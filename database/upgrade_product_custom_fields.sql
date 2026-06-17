-- APSYS QR - Champs et libelles produits personnalisables
-- A executer une seule fois sur une base existante avant ou apres redeploiement.

CREATE TABLE IF NOT EXISTS product_custom_fields (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  field_key VARCHAR(80) NOT NULL,
  label VARCHAR(100) NOT NULL,
  field_type VARCHAR(20) NOT NULL DEFAULT 'text',
  field_options TEXT NULL DEFAULT NULL,
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  show_in_table TINYINT(1) NOT NULL DEFAULT 1,
  entry_stage VARCHAR(30) NOT NULL DEFAULT 'general',
  sort_order INT NOT NULL DEFAULT 0,
  created_by_user_id INT UNSIGNED NULL DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_product_custom_fields_key (field_key),
  KEY idx_product_custom_fields_active_order (is_active, sort_order),
  KEY idx_product_custom_fields_created_by_user_id (created_by_user_id),
  CONSTRAINT fk_product_custom_fields_created_by_user_id
    FOREIGN KEY (created_by_user_id) REFERENCES users(id)
    ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

ALTER TABLE product_custom_fields
  ADD COLUMN IF NOT EXISTS field_type VARCHAR(20) NOT NULL DEFAULT 'text' AFTER label;

ALTER TABLE product_custom_fields
  ADD COLUMN IF NOT EXISTS field_options TEXT NULL DEFAULT NULL AFTER field_type;

ALTER TABLE product_custom_fields
  ADD COLUMN IF NOT EXISTS show_in_table TINYINT(1) NOT NULL DEFAULT 1 AFTER is_active;

ALTER TABLE product_custom_fields
  ADD COLUMN IF NOT EXISTS entry_stage VARCHAR(30) NOT NULL DEFAULT 'general' AFTER show_in_table;

CREATE TABLE IF NOT EXISTS product_custom_field_values (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  product_id INT UNSIGNED NOT NULL,
  field_id INT UNSIGNED NOT NULL,
  value TEXT NULL DEFAULT NULL,
  updated_by_user_id INT UNSIGNED NULL DEFAULT NULL,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_product_custom_field_values_product_field (product_id, field_id),
  KEY idx_product_custom_field_values_field_id (field_id),
  KEY idx_product_custom_field_values_updated_by_user_id (updated_by_user_id),
  CONSTRAINT fk_product_custom_field_values_serial_number_id
    FOREIGN KEY (product_id) REFERENCES Serial_Number(id)
    ON DELETE CASCADE,
  CONSTRAINT fk_product_custom_field_values_field_id
    FOREIGN KEY (field_id) REFERENCES product_custom_fields(id)
    ON DELETE CASCADE,
  CONSTRAINT fk_product_custom_field_values_updated_by_user_id
    FOREIGN KEY (updated_by_user_id) REFERENCES users(id)
    ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
