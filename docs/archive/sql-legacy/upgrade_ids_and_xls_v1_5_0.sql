-- APSYS / Innled QR v1.5.0
-- Ajoute les liaisons par ID pour les produits et les regles QC.
-- Les exports passent cote application en .xls, sans modification SQL necessaire.

ALTER TABLE Serial_Number
  ADD COLUMN product_family_id INT UNSIGNED NULL AFTER id,
  ADD COLUMN sous_ensemble_id INT UNSIGNED NULL AFTER product_family_id;

CREATE INDEX idx_serial_number_product_family_id ON Serial_Number (product_family_id);
CREATE INDEX idx_serial_number_sous_ensemble_id ON Serial_Number (sous_ensemble_id);

ALTER TABLE Serial_Number
  ADD CONSTRAINT fk_serial_number_product_family
    FOREIGN KEY (product_family_id) REFERENCES product_families(id)
    ON DELETE SET NULL,
  ADD CONSTRAINT fk_serial_number_sous_ensemble
    FOREIGN KEY (sous_ensemble_id) REFERENCES sous_ensemble_produit(id)
    ON DELETE SET NULL;

UPDATE Serial_Number p
LEFT JOIN sous_ensemble_produit c ON c.nom = p.produit
SET
  p.sous_ensemble_id = COALESCE(p.sous_ensemble_id, c.id),
  p.product_family_id = COALESCE(p.product_family_id, c.family_id)
WHERE p.sous_ensemble_id IS NULL
   OR p.product_family_id IS NULL;

ALTER TABLE quality_control_rules
  ADD COLUMN product_family_id INT UNSIGNED NULL AFTER id,
  ADD COLUMN sous_ensemble_id INT UNSIGNED NULL AFTER product_family_id;

CREATE INDEX idx_quality_rules_product_family_id ON quality_control_rules (product_family_id);
CREATE INDEX idx_quality_rules_sous_ensemble_id ON quality_control_rules (sous_ensemble_id);

ALTER TABLE quality_control_rules
  ADD CONSTRAINT fk_quality_rules_product_family
    FOREIGN KEY (product_family_id) REFERENCES product_families(id)
    ON DELETE CASCADE,
  ADD CONSTRAINT fk_quality_rules_sous_ensemble
    FOREIGN KEY (sous_ensemble_id) REFERENCES sous_ensemble_produit(id)
    ON DELETE CASCADE;

UPDATE quality_control_rules q
LEFT JOIN product_families f
  ON f.name = REPLACE(q.product_name, '__product__:', '')
SET q.product_family_id = f.id
WHERE q.product_family_id IS NULL
  AND q.product_name LIKE '__product__:%';

UPDATE quality_control_rules q
LEFT JOIN sous_ensemble_produit c ON c.nom = q.product_name
SET
  q.sous_ensemble_id = COALESCE(q.sous_ensemble_id, c.id),
  q.product_family_id = COALESCE(q.product_family_id, c.family_id)
WHERE q.sous_ensemble_id IS NULL
  AND q.product_name NOT LIKE '__product__:%';
