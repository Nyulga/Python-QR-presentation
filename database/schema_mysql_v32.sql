-- APSYS QR Code - Schema MySQL V3.2 compatible Python
-- Importer uniquement sur une base vide ou apres sauvegarde.

SET NAMES utf8mb4;
SET time_zone = '+00:00';

CREATE TABLE IF NOT EXISTS users (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  username VARCHAR(100) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  role ENUM('superadmin','admin','operateur') NOT NULL DEFAULT 'operateur',
  session_version INT UNSIGNED NOT NULL DEFAULT 0,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_users_username (username),
  KEY idx_users_role (role)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS product_families (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  name VARCHAR(120) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_product_families_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS sous_ensemble_produit (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  nom VARCHAR(150) NOT NULL,
  family_id INT UNSIGNED NULL DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_sous_ensemble_nom (nom),
  KEY idx_sous_ensemble_family_id (family_id),
  CONSTRAINT fk_sous_ensemble_family_id
    FOREIGN KEY (family_id) REFERENCES product_families(id)
    ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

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

CREATE TABLE IF NOT EXISTS Serial_Number (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  serial VARCHAR(100) NOT NULL,
  product_family_id INT UNSIGNED NULL DEFAULT NULL,
  sous_ensemble_id INT UNSIGNED NULL DEFAULT NULL,
  produit VARCHAR(150) NOT NULL DEFAULT 'NumÃ©ro de sÃ©rie non affectÃ©',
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
  KEY idx_serial_number_product_family_id (product_family_id),
  KEY idx_serial_number_sous_ensemble_id (sous_ensemble_id),
  KEY idx_serial_number_created_by_user_id (created_by_user_id),
  KEY idx_serial_number_updated_by_user_id (updated_by_user_id),
  CONSTRAINT fk_serial_number_product_family_id
    FOREIGN KEY (product_family_id) REFERENCES product_families(id)
    ON DELETE SET NULL,
  CONSTRAINT fk_serial_number_sous_ensemble_id
    FOREIGN KEY (sous_ensemble_id) REFERENCES sous_ensemble_produit(id)
    ON DELETE SET NULL,
  CONSTRAINT fk_serial_number_created_by_user_id
    FOREIGN KEY (created_by_user_id) REFERENCES users(id)
    ON DELETE SET NULL,
  CONSTRAINT fk_serial_number_updated_by_user_id
    FOREIGN KEY (updated_by_user_id) REFERENCES users(id)
    ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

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
  category_id INT UNSIGNED NULL DEFAULT NULL,
  created_by_user_id INT UNSIGNED NULL DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_product_custom_fields_key (field_key),
  KEY idx_product_custom_fields_active_order (is_active, sort_order),
  KEY idx_product_custom_fields_category_id (category_id),
  KEY idx_product_custom_fields_created_by_user_id (created_by_user_id),
  CONSTRAINT fk_product_custom_fields_created_by_user_id
    FOREIGN KEY (created_by_user_id) REFERENCES users(id)
    ON DELETE SET NULL,
  CONSTRAINT fk_product_custom_fields_category_id
    FOREIGN KEY (category_id) REFERENCES sous_ensemble_produit(id)
    ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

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

CREATE TABLE IF NOT EXISTS logs_produits (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  serial VARCHAR(100) NOT NULL,
  product_id INT UNSIGNED NULL DEFAULT NULL,
  user_id INT UNSIGNED NULL DEFAULT NULL,
  username VARCHAR(100) NULL DEFAULT NULL,
  role VARCHAR(50) NULL DEFAULT NULL,
  action VARCHAR(100) NOT NULL,
  ancienne_valeur LONGTEXT NULL DEFAULT NULL,
  nouvelle_valeur LONGTEXT NULL DEFAULT NULL,
  ip_address VARCHAR(64) NULL DEFAULT NULL,
  user_agent VARCHAR(255) NULL DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_logs_serial (serial),
  KEY idx_logs_product_id (product_id),
  KEY idx_logs_user_id (user_id),
  KEY idx_logs_created_at (created_at),
  CONSTRAINT fk_logs_serial_number_id
    FOREIGN KEY (product_id) REFERENCES Serial_Number(id)
    ON DELETE SET NULL,
  CONSTRAINT fk_logs_user_id
    FOREIGN KEY (user_id) REFERENCES users(id)
    ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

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

CREATE TABLE IF NOT EXISTS controles_qualite (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  serial VARCHAR(100) NOT NULL,
  resultat VARCHAR(20) NOT NULL DEFAULT 'en_attente',
  controle_visuel VARCHAR(20) NOT NULL DEFAULT 'en_attente',
  controle_fonctionnel VARCHAR(20) NOT NULL DEFAULT 'en_attente',
  controle_etiquette VARCHAR(20) NOT NULL DEFAULT 'en_attente',
  details_json TEXT NULL DEFAULT NULL,
  current_step INT NOT NULL DEFAULT 1,
  total_steps INT NOT NULL DEFAULT 1,
  completed_steps INT NOT NULL DEFAULT 0,
  commentaire TEXT NULL DEFAULT NULL,
  updated_by VARCHAR(100) NULL DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_controles_qualite_serial (serial),
  KEY idx_controles_qualite_resultat (resultat),
  KEY idx_controles_qualite_updated_at (updated_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS quality_control_rules (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  product_family_id INT UNSIGNED NULL DEFAULT NULL,
  sous_ensemble_id INT UNSIGNED NULL DEFAULT NULL,
  product_name VARCHAR(150) NOT NULL,
  label VARCHAR(120) NOT NULL,
  step_order INT NOT NULL DEFAULT 1,
  step_name VARCHAR(120) NOT NULL DEFAULT 'Etape 1',
  is_blocking TINYINT(1) NOT NULL DEFAULT 1,
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  sort_order INT NOT NULL DEFAULT 0,
  created_by_user_id INT UNSIGNED NULL DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_quality_control_rules_family_order (product_family_id, is_active, step_order, sort_order),
  KEY idx_quality_control_rules_subset_order (sous_ensemble_id, is_active, step_order, sort_order),
  KEY idx_quality_control_rules_product_order (product_name, is_active, step_order, sort_order),
  KEY idx_quality_control_rules_created_by_user_id (created_by_user_id),
  CONSTRAINT fk_quality_control_rules_family_id
    FOREIGN KEY (product_family_id) REFERENCES product_families(id)
    ON DELETE CASCADE,
  CONSTRAINT fk_quality_control_rules_sous_ensemble_id
    FOREIGN KEY (sous_ensemble_id) REFERENCES sous_ensemble_produit(id)
    ON DELETE CASCADE,
  CONSTRAINT fk_quality_control_rules_created_by_user_id
    FOREIGN KEY (created_by_user_id) REFERENCES users(id)
    ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS demandes_sav (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  serial VARCHAR(100) NOT NULL,
  nom VARCHAR(150) NOT NULL,
  email VARCHAR(190) NOT NULL,
  telephone VARCHAR(50) NULL DEFAULT NULL,
  probleme TEXT NOT NULL,
  statut ENUM('nouvelle','en_cours','terminee','annulee') NOT NULL DEFAULT 'nouvelle',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_demandes_sav_serial (serial),
  KEY idx_demandes_sav_statut (statut),
  KEY idx_demandes_sav_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

INSERT IGNORE INTO product_families (name) VALUES
('Muza'),
('Technopar 4'),
('Eve');

INSERT IGNORE INTO sous_ensemble_produit (nom) VALUES
('NumÃ©ro de sÃ©rie non affectÃ©'),
('TÃªte T4'),
('Rallonge T4'),
('Embase T4'),
('TÃªte Muza'),
('Caisson Muza'),
('Muza Touch'),
('Article non crÃ©er');

UPDATE sous_ensemble_produit c
JOIN product_families f ON f.name = 'Muza'
SET c.family_id = f.id
WHERE c.family_id IS NULL
  AND c.nom LIKE '%Muza%';

UPDATE sous_ensemble_produit c
JOIN product_families f ON f.name = 'Technopar 4'
SET c.family_id = f.id
WHERE c.family_id IS NULL
  AND (c.nom LIKE '%T4%' OR c.nom LIKE '%Technopar%');
