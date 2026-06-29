-- APSYS / Innled QR v1.4.15
-- Renomme le referentiel historique categories_produits en sous_ensemble_produit.
-- L'application applique cette migration automatiquement au demarrage.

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

INSERT IGNORE INTO sous_ensemble_produit (nom) VALUES
  ('Numéro de série non affecté'),
  ('Tête T4'),
  ('Rallonge T4'),
  ('Embase T4'),
  ('Tête Muza'),
  ('Caisson Muza'),
  ('Muza Touch'),
  ('Article non créer');
