-- APSYS QR v1.4.13 - indexes optionnels de performance NAS.
-- L'application ajoute deja ces indexes automatiquement au demarrage.
-- Ce fichier sert uniquement au diagnostic ou a une application manuelle.

CREATE INDEX IF NOT EXISTS idx_produits_deleted_id
  ON Serial_Number (deleted_at, id);

CREATE INDEX IF NOT EXISTS idx_produits_produit_deleted
  ON Serial_Number (produit, deleted_at);

CREATE INDEX IF NOT EXISTS idx_produits_statut_deleted
  ON Serial_Number (statut, deleted_at);

CREATE INDEX IF NOT EXISTS idx_produits_updated_at
  ON Serial_Number (updated_at);

CREATE INDEX IF NOT EXISTS idx_logs_produits_serial_created
  ON logs_produits (serial, created_at);

CREATE INDEX IF NOT EXISTS idx_logs_produits_action_serial
  ON logs_produits (action, serial);

CREATE INDEX IF NOT EXISTS idx_controles_resultat_serial
  ON controles_qualite (resultat, serial);
