-- APSYS QR - Etape fiche fin de fabrication
-- Ajoute le routage des champs personnalises vers :
-- general, production ou logistique.

ALTER TABLE product_custom_fields
  ADD COLUMN IF NOT EXISTS entry_stage VARCHAR(30) NOT NULL DEFAULT 'general' AFTER show_in_table;

UPDATE product_custom_fields
SET entry_stage = 'general'
WHERE entry_stage IS NULL OR entry_stage = '';
