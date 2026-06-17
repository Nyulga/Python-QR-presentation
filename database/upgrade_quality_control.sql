-- APSYS QR Code - Ajout du controle qualite
-- A executer une seule fois sur une base existante.

SET NAMES utf8mb4;

CREATE TABLE IF NOT EXISTS controles_qualite (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  serial VARCHAR(100) NOT NULL,
  resultat VARCHAR(20) NOT NULL DEFAULT 'en_attente',
  controle_visuel VARCHAR(20) NOT NULL DEFAULT 'en_attente',
  controle_fonctionnel VARCHAR(20) NOT NULL DEFAULT 'en_attente',
  controle_etiquette VARCHAR(20) NOT NULL DEFAULT 'en_attente',
  commentaire TEXT NULL DEFAULT NULL,
  updated_by VARCHAR(100) NULL DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_controles_qualite_serial (serial),
  KEY idx_controles_qualite_resultat (resultat),
  KEY idx_controles_qualite_updated_at (updated_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
