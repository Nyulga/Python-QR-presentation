ALTER TABLE controles_qualite
  ADD COLUMN IF NOT EXISTS details_json TEXT NULL DEFAULT NULL AFTER controle_etiquette;

CREATE TABLE IF NOT EXISTS quality_control_rules (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  product_name VARCHAR(150) NOT NULL,
  label VARCHAR(120) NOT NULL,
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  sort_order INT NOT NULL DEFAULT 0,
  created_by_user_id INT UNSIGNED NULL DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_quality_control_rules_product_order (product_name, is_active, sort_order),
  KEY idx_quality_control_rules_created_by_user_id (created_by_user_id),
  CONSTRAINT fk_quality_control_rules_created_by_user_id
    FOREIGN KEY (created_by_user_id) REFERENCES users(id)
    ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS product_alerts (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  serial VARCHAR(100) NOT NULL,
  alert_type VARCHAR(80) NOT NULL,
  requested_value VARCHAR(150) NULL DEFAULT NULL,
  message TEXT NULL DEFAULT NULL,
  status VARCHAR(30) NOT NULL DEFAULT 'open',
  created_by_user_id INT UNSIGNED NULL DEFAULT NULL,
  created_by_username VARCHAR(100) NULL DEFAULT NULL,
  resolved_by_user_id INT UNSIGNED NULL DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  resolved_at DATETIME NULL DEFAULT NULL,
  PRIMARY KEY (id),
  KEY idx_product_alerts_status_type (status, alert_type, created_at),
  KEY idx_product_alerts_serial (serial),
  KEY idx_product_alerts_created_by_user_id (created_by_user_id),
  KEY idx_product_alerts_resolved_by_user_id (resolved_by_user_id),
  CONSTRAINT fk_product_alerts_created_by_user_id
    FOREIGN KEY (created_by_user_id) REFERENCES users(id)
    ON DELETE SET NULL,
  CONSTRAINT fk_product_alerts_resolved_by_user_id
    FOREIGN KEY (resolved_by_user_id) REFERENCES users(id)
    ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
