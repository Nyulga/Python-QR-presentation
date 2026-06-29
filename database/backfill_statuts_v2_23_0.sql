-- =============================================================================
-- Backfill des libellés de statut / emplacement  (v2.23.0)
-- =============================================================================
-- Aligne les données EXISTANTES sur les nouveaux libellés métier introduits en
-- v2.23.0 (renommage complet statut + emplacement, cf. app/domain/constants.py).
--
-- Mapping appliqué :
--   statut      'Fin de fabrication'      -> 'Produit fabriqué'
--   statut      'Stock' (ancien statut)   -> 'Produit fabriqué'
--   statut      'Fiche fin fabrication'   -> 'Fiche de fin de fab'
--   statut      'Controle qualite[...]'   -> 'Contrôle qualité en cours[...]'
--   emplacement 'Expedie'                 -> 'Client'  (+ statut -> 'Expédié')
--
-- L'emplacement 'Stock' NE CHANGE PAS (c'est désormais le seul rôle de "Stock").
--
-- A EXECUTER UNE FOIS sur la base PRINCIPALE du NAS, APRES déploiement du code
-- v2.23.0 (ou juste avant le redémarrage). Idempotent : ré-exécutable sans effet
-- une fois la migration faite (les WHERE ne ciblent que les anciennes valeurs).
--
-- Le miroir public (mirror_public_product_sheets) est REGENERE depuis
-- Serial_Number à chaque synchronisation : après ce backfill, lancer une synchro
-- miroir réaligne tout (y compris 'Expédié'). La partie B ci-dessous corrige le
-- miroir immédiatement au cas où, mais ne sait pas déduire 'Expédié' (le miroir
-- n'a pas de colonne emplacement) : seule la resynchro le fait pleinement.
-- =============================================================================

SET NAMES utf8mb4;

START TRANSACTION;

-- ----------------------------------------------------------------------------
-- A. Base principale : table Serial_Number
-- ----------------------------------------------------------------------------

-- A1. Produits expédiés D'ABORD (avant les renommages de statut) : l'ancienne
--     expédition ne posait que l'emplacement 'Expedie'. On pose désormais le
--     statut 'Expédié' ET l'emplacement 'Client'.
UPDATE Serial_Number
   SET statut = 'Expédié',
       emplacement = 'Client'
 WHERE emplacement = 'Expedie';

-- A2. Statut final de production : 'Fin de fabrication' et l'ancien statut
--     'Stock' fusionnent en 'Produit fabriqué'.
UPDATE Serial_Number
   SET statut = 'Produit fabriqué'
 WHERE statut IN ('Fin de fabrication', 'Stock');

-- A3. Statut intermédiaire après QC OK.
UPDATE Serial_Number
   SET statut = 'Fiche de fin de fab'
 WHERE statut = 'Fiche fin fabrication';

-- A4. Contrôle qualité (gère le suffixe ' etape N' via REPLACE).
UPDATE Serial_Number
   SET statut = REPLACE(statut, 'Controle qualite', 'Contrôle qualité en cours')
 WHERE statut LIKE 'Controle qualite%';

COMMIT;

-- ----------------------------------------------------------------------------
-- B. Miroir public : table mirror_public_product_sheets (statut uniquement)
--    ⚠️ Cette table vit dans la base du SITE PUBLIC (conteneur apsys-qr-public,
--    .env.public), PAS dans la base principale. À exécuter sur la base MIROIR —
--    ou plus simplement : NE PAS exécuter Part B et relancer une SYNCHRO MIROIR
--    (DELETE+INSERT depuis Serial_Number déjà corrigé), qui réaligne tout, y
--    compris 'Expédié'. Part A (ci-dessus) est déjà committée et indépendante.
-- ----------------------------------------------------------------------------
START TRANSACTION;

UPDATE mirror_public_product_sheets
   SET statut = 'Produit fabriqué'
 WHERE statut IN ('Fin de fabrication', 'Stock');

UPDATE mirror_public_product_sheets
   SET statut = 'Fiche de fin de fab'
 WHERE statut = 'Fiche fin fabrication';

UPDATE mirror_public_product_sheets
   SET statut = REPLACE(statut, 'Controle qualite', 'Contrôle qualité en cours')
 WHERE statut LIKE 'Controle qualite%';

COMMIT;

-- ----------------------------------------------------------------------------
-- Vérification (doit renvoyer 0 ligne sur les anciennes valeurs)
-- ----------------------------------------------------------------------------
-- SELECT statut, emplacement, COUNT(*) AS n
--   FROM Serial_Number
--  WHERE statut IN ('Fin de fabrication','Stock','Fiche fin fabrication')
--     OR statut LIKE 'Controle qualite%'
--     OR emplacement = 'Expedie'
--  GROUP BY statut, emplacement;
