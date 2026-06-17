-- APSYS / Innled QR v1.4.8
-- Ajoute une classe Produit au-dessus des sous-classes existantes.

CREATE TABLE IF NOT EXISTS product_families (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  name VARCHAR(120) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_product_families_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

SET @rename_sous_ensemble_sql = IF(
  (SELECT COUNT(*) FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'categories_produits') = 1
  AND (SELECT COUNT(*) FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'sous_ensemble_produit') = 0,
  'RENAME TABLE categories_produits TO sous_ensemble_produit',
  'SELECT 1'
);
PREPARE rename_sous_ensemble_stmt FROM @rename_sous_ensemble_sql;
EXECUTE rename_sous_ensemble_stmt;
DEALLOCATE PREPARE rename_sous_ensemble_stmt;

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

ALTER TABLE sous_ensemble_produit
  ADD COLUMN IF NOT EXISTS family_id INT UNSIGNED NULL DEFAULT NULL AFTER nom;

CREATE INDEX IF NOT EXISTS idx_sous_ensemble_family_id
  ON sous_ensemble_produit (family_id);

INSERT IGNORE INTO product_families (name) VALUES
  ('Muza'),
  ('Technopar 4'),
  ('Eve');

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

-- Selon la version MariaDB, ajouter la contrainte manuellement si ADD CONSTRAINT IF NOT EXISTS
-- n'est pas supporte :
-- ALTER TABLE sous_ensemble_produit
--   ADD CONSTRAINT fk_sous_ensemble_family_id
--   FOREIGN KEY (family_id) REFERENCES product_families(id)
--   ON DELETE SET NULL;
