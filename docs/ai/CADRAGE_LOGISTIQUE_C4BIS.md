# Cadrage — ré-intégration logistique (expédition) pilotée serveur (C4bis, cible 1.2.1)

> Coordination mobile (Claude Fable 5), 2026-07-23. Mini-mission correctif **cross-duo**
> (backend + mobile) suite à une régression découverte en recette device de la 1.2.0.
> Aucun secret / URL / IP dans ce fichier.

## 1. Contexte — la régression

Sur l'APK 1.2.0 réel, l'affectation, le QC, la fin de fabrication et la mise en stock fonctionnent,
mais **le parcours logistique (bon de livraison / expédition) est inaccessible**.

**Cause racine** : l'unique entrée logistique était le mode « Scan logistique »
(`menuLogisticsScanButton → showScannerScreen(ScannerMode.LOGISTICS)`). Le lot **D5-B** a supprimé
le choix Production/Logistique et repointé ce bouton vers le scanner universel
(`MainActivity.kt` → `showScannerScreen()` sans mode). Or le scanner universel route par `next_action`
de la table **C4 §9**, qui **ne contient aucune action logistique/expédition** : un produit en stock
scanné donne `view_product` → fiche produit, sans chemin vers `bundle/create` / `ship`.

**Ce qui est INTACT** (donc pas à réécrire) :
- Backend : `POST /api/mobile/bundle/create` (créer bundle + expédier), `POST /api/mobile/ship`
  (tout-ou-rien, C4 §3.3), `GET /api/mobile/logistique/context`.
- Mobile : `LogisticsController`, l'écran d'actions logistiques, l'expédition par lot, les
  builders de payload — tous présents et câblés.
- Seul le **point d'entrée de navigation** a disparu.

## 2. Décisions PO (2026-07-23) actées

- **Ré-intégration PILOTÉE SERVEUR** (extension du contrat C4), pas une entrée mobile dédiée : une
  action « expédier / ajouter au bon de livraison » exposée par le serveur, comme `return_sav`.
- **Expédition SOLO ET LOT** : les deux parcours doivent exister (produit seul ou lot).
- **Séquencement** : la **1.2.0 sort maintenant** (parcours OK) ; la logistique arrive en **1.2.1**.
  La logistique est une **limitation connue** de la 1.2.0, pas un bloquant.

## 3. Design cible

### 3.1 Extension de contrat backend (C4bis) — additive

Point d'insertion exact, parallèle à `return_sav` (`app/domain/services/product_import_service.py`,
`scan_status_payload`) : aujourd'hui un produit **en stock** (`FINISHED_MANUFACTURING_STATUS` +
`emplacement == STOCK_LOCATION`) donne `next_action = "view_product"`. On y ajoute un
`secondary_actions` additif signalant l'éligibilité à l'expédition.

- **Nouvelle capacité** dans `MOBILE_API_CAPABILITIES` (nom à figer, cf. §5) — ex. `scan.ship`.
- **`secondary_actions: ["ship"]`** (nom d'action à figer) émis **uniquement** sur un produit en
  stock éligible. Champ additif : un APK 1.1.2 / 1.2.0 l'ignore, `next_action` reste `view_product`.
- **Aucun nouvel endpoint mutant** : l'expédition réutilise `bundle/create` (+ `ship`) existants.
- Test de contrat + entrée dans `docs/api/MOBILE_API_1_2.md` (nouvelle sous-section §9/§10).

### 3.2 Consommation mobile — solo et lot convergents

- **Solo** (scan individuel D5-B) : produit en stock → action « Expédier » proposée si la capacité +
  `secondary_actions` concordent (via `ScannerAuthorizationPolicy`, comme `canOfferReturnSav`) →
  ouvre la **finalisation** (§3.3) pour ce seul produit.
- **Lot** (Mode lot D5-C) : accumuler des produits en stock → **action commune d'expédition**
  proposée uniquement si **tous** sont éligibles (nouveau plan `CommonShip` dans
  `UniversalBatchActionPlanner`, parallèle à `CommonStock`/`CommonReturnSav`) → même finalisation.
- **Convergence** : solo = lot d'un seul élément ; les deux passent par la **même étape de
  finalisation** puis `bundle/create` (+ `ship`).

### 3.3 Étape de finalisation (champs partagés)

Un bon de livraison porte des **champs partagés** (client, n° de commande, champs logistiques). La
finalisation les collecte (réutiliser `GET /logistique/context` + l'écran/adaptateur logistiques
existants), valide côté serveur (déjà le cas dans `bundle/create`/`ship`), puis expédie. Aucune
validation métier neuve côté mobile.

## 4. Compatibilité

- Serveur sans la capacité → aucune action d'expédition proposée : l'app reste fonctionnelle (état
  1.2.0 actuel). Aucune rupture.
- Additif pur : `next_action` inchangé, endpoints d'expédition inchangés.

## 5. Questions de conception à figer (au cadrage backend)

1. **Nom de la capacité** : `scan.ship` ? `logistics.ship` ? (cohérence avec la nomenclature
   `MOBILE_API_CAPABILITIES` existante.)
2. **Nom de l'action** : `ship` ? `add_to_delivery_note` ? (impacte `secondary_actions` et le mapping
   mobile.)
3. **Éligibilité de lot** : le mobile filtre-t-il l'éligibilité « en stock » depuis les données de
   scan déjà reçues (chaque `data` porte statut/emplacement), ou faut-il un contrôle serveur dédié
   (réutiliser `batch/scan/check`) ? *Reco : filtrage mobile depuis les données de scan, validation
   finale par `bundle/create`/`ship` — pas de nouvel endpoint.*
4. **Lot mixte** (stock + non-stock, ou stock + déjà expédié) : action commune proposée seulement si
   TOUS éligibles ; sinon lot mixte → choix explicite (cohérent D5-C). À confirmer.
5. **Solo = bundle d'un ?** Confirmer qu'un produit seul s'expédie via `bundle/create` (bon de
   livraison d'une série) plutôt qu'un chemin distinct — évite un second contrat.

## 6. Plan et séquencement

1. **Lot backend (C4bis)** — duo backend : capacité + `secondary_actions` sur produit en stock +
   test de contrat + docs `MOBILE_API_1_2.md`. Version backend à bumper. **À faire en premier**
   (le mobile le consomme).
2. **Lot mobile (D5-D / logistique)** — duo mobile, base = tip mobile après 1.2.0 : politique
   d'éligibilité (`canOfferShip`), plan `CommonShip`, routage solo + lot vers la finalisation
   logistique existante, gardes + tests. Cible APK **1.2.1**.
3. **Recette** : device (solo + lot, champs partagés, lot mixte, compat serveur sans capacité).

Aucun push sans revue indépendante + GO PO, comme les lots précédents. Briefs backend puis mobile à
émettre après validation de ce cadrage.
