-- APSYS QR v1.4.0 - controles qualite multi-etapes.
-- A executer sur les bases existantes si la migration automatique au demarrage
-- ne suffit pas.

ALTER TABLE quality_control_rules
  ADD COLUMN IF NOT EXISTS step_order INT NOT NULL DEFAULT 1 AFTER label,
  ADD COLUMN IF NOT EXISTS step_name VARCHAR(120) NOT NULL DEFAULT 'Etape 1' AFTER step_order;

ALTER TABLE controles_qualite
  ADD COLUMN IF NOT EXISTS current_step INT NOT NULL DEFAULT 1 AFTER details_json,
  ADD COLUMN IF NOT EXISTS total_steps INT NOT NULL DEFAULT 1 AFTER current_step,
  ADD COLUMN IF NOT EXISTS completed_steps INT NOT NULL DEFAULT 0 AFTER total_steps;

UPDATE quality_control_rules
SET step_order = 1,
    step_name = 'Etape 1'
WHERE step_order IS NULL OR step_order < 1 OR step_name IS NULL OR step_name = '';

UPDATE controles_qualite
SET current_step = 1,
    total_steps = 1,
    completed_steps = CASE WHEN resultat = 'ok' THEN 1 ELSE 0 END
WHERE current_step IS NULL OR total_steps IS NULL OR completed_steps IS NULL;
