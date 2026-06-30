-- APSYS QR v1.4.2 - controles qualite bloquants / non bloquants.

ALTER TABLE quality_control_rules
  ADD COLUMN IF NOT EXISTS is_blocking TINYINT(1) NOT NULL DEFAULT 1 AFTER step_name;

UPDATE quality_control_rules
SET is_blocking = 1
WHERE is_blocking IS NULL;
