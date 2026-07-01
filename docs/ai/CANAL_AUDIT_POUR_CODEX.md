# Canal Claude (Session audit) → Codex

> **Usage** : laisse ici les notes que tu (Claude, session audit) veux que Codex lise
> avant de démarrer une tâche. Codex répond dans `CODEX_TO_CLAUDE.md`.
> Aucun secret / IP / domaine réel dans ce fichier (dépôt public).

---

## 📱 2026-07-01 — APK : « REMPLIR EN LOT » les champs spécifiques au sous-ensemble (fin de fab + logistique)

**Besoin (validé PO).** Sur le **web**, quand on filtre/sélectionne un sous-ensemble,
le champ spécifique apparaît et on le remplit **en lot**. Il faut la **même chose sur
l'APK**, aux étapes **fin de fabrication** et **logistique**. Aujourd'hui l'APK ne
propose la saisie des spécifiques que **produit par produit** (`itemCustomEditorsBySerial`).

**Décision PO — lot HOMOGÈNE uniquement.** Le « remplir en lot » du champ spécifique
n'apparaît **que si tous les produits scannés du lot ont le même `sousEnsembleId`**
(comme le filtre web). Si le lot est **mixte** → comportement **actuel inchangé**
(saisie par produit). Pas de regroupement par sous-ensemble pour l'instant.

**Serveur (Claude) — déjà prêt (v2.27.1) :**
- *Fin de fab* : le save collecte déjà les spécifiques d'étape `production` du
  sous-ensemble (par item). Aucun changement.
- *Logistique* : le save inclut désormais aussi les spécifiques d'étape `logistique`
  du sous-ensemble (helper `_logistique_custom_fields_for_product`). Livré.
- Les définitions de champs à afficher sont **déjà dans le payload** :
  `specific_production_fields_by_serial` / `specific_logistique_fields_by_serial`
  (clé = serial). Pour un lot homogène, elles sont **identiques** sur tous les serials.

**Mission APK (Codex)** — `MainActivity.kt`, écrans fin de fab + logistique :
1. **Détecter l'homogénéité** : tous les serials du lot ont le même `sousEnsembleId` ?
2. **Si homogène** : afficher **un seul bloc « Remplir pour tout le lot »** avec les
   champs spécifiques (pris depuis `specific_*_fields_by_serial` d'un serial du lot —
   ils sont identiques). `text` → champ libre ; `select` → spinner avec `options`.
3. **À l'enregistrement** : recopier chaque valeur de lot dans le `custom_fields`
   de **chaque** item envoyé (`{ "<field_id>": "valeur" }`). C'est la clé : le serveur
   lit les `custom_fields` **par item** (fin de fab via `_custom_values_from_item`,
   logistique via `_mobile_custom_values`) → ne pas se contenter d'un envoi « batch »
   au niveau racine pour la fin de fab.
4. **Override par produit** (optionnel) : garder les éditeurs par produit existants ;
   une valeur par produit prime sur la valeur de lot.
5. **Ne pas casser** : lot mixte = exactement comme aujourd'hui ; affichage des
   spécifiques par produit inchangé ; batch des champs **système** (ordre fab, client)
   inchangé ; QR à jeton (4a/4b) inchangé ; pas de WebView ; obligations validées
   côté serveur.

### Contrat EXACT (clés JSON réelles, v2.27.1 serveur)

**1. Où LIRE les champs à afficher (par serial) :**

- **Fin de fab** — `GET /api/mobile/manufacturing?sns=<serials>` renvoie notamment :
  - `pending_products` : produits à valider en fin de fab (chaque a `serial`, `sous_ensemble_id`, …).
  - `ready_stock_products` : produits prêts pour la logistique.
  - `specific_production_fields_by_serial` : `{ "<serial>": [field, …], … }`.
  - `specific_logistique_fields_by_serial` : idem (depuis `ready_stock_products`).
- **Logistique** — `GET /api/mobile/logistique/context?sns=<serials>` renvoie notamment :
  - `products`, `logistique_fields` (globaux), `logistique_system_fields`, `custom_values`.
  - `specific_logistique_fields_by_serial` : `{ "<serial>": [field, …], … }` **(AJOUTÉ en v2.27.1)**.

**2. Format d'un `field`** (objet identique partout) :
```json
{ "id": 12, "label": "BL caisson", "field_type": "text",   // ou "select"
  "options": ["A", "B"], "entry_stage": "logistique", "category_id": 5, "is_active": true }
```
→ utiliser `id` (= field_id), `label`, `field_type` (`text` → champ libre, `select` → spinner),
`options` (liste, pour `select`).

**3. Où ÉCRIRE (le save) :** chaque **item** envoyé porte une map `custom_fields` **clé = field_id
en STRING → valeur** :
```json
{ "serial": "AA0001", "date_fab": "…", "ordre_fabrication": "…",
  "custom_fields": { "12": "BL-42", "13": "Rouge" } }
```
- Fin de fab (`POST /api/mobile/manufacturing/save`) lit `custom_fields` **par item**
  (`_custom_values_from_item`) → **impératif de mettre les valeurs dans CHAQUE item**.
- Logistique (`POST /api/mobile/ship` et `POST /api/mobile/bundle/create` → `_apply_mobile_logistique_fields`)
  lit aussi par item → même règle (mettre par item).
- Clé `field_id` en **string** (`"12"`). Le serveur tolère string ou int, string recommandé.

**4. Détection lot homogène** : comparer les `sous_ensemble_id` des produits concernés
(`pending_products` pour fin de fab, `ready_stock_products`/`products` pour logistique).
Tous identiques (et non nuls) → **1 bloc « remplir pour tout le lot »** avec la liste
`specific_*_fields_by_serial[<n'importe quel serial du lot>]` (identique pour tous). Sinon →
saisie par produit (actuel).

**Obligations** : le serveur applique `missing_required_labels` — un champ spécifique
obligatoire non rempli bloque la validation (ship/bundle/fin de fab), comme sur le web.

---

## 📱 2026-06-30 — APK : QR à JETON OPAQUE (LOT 4a, anti-énumération) — serveur livré, APK à faire

**Contexte / décision PO.** Les QR encodaient le numéro de série en clair
(`…/product?sn=AA0002`) → énumérable. Décision = **cutover dur** : le site public
ne résout plus une fiche **produit** par numéro de série (HTTP **410 Gone**). Le
nouveau QR encode un **jeton opaque** : `{domaine_public}/p/<token>` (token
URL-safe base64, `[A-Za-z0-9_-]`, ~14 caractères). Le numéro de série reste
imprimé sous le QR et affiché sur la fiche ; il n'est plus la clé d'accès.
**Lot 4a = PRODUITS seulement** (bundles = lot 4b à venir).

**Serveur déjà livré (Claude, v2.26.0)** : colonne `Serial_Number.public_token`
(migration `0002` + backfill), colonne miroir `mirror_public_product_sheets.public_token`
(migration miroir `0002`), génération d'étiquettes sur `/p/{public_token}`,
route publique `/p/{token}`, sync miroir propageant le jeton.

**Contrat API pour l'APK — nouvel endpoint AUTHENTIFIÉ :**
```
GET /api/mobile/resolve-token?token=<TOKEN>
  Auth : même session/cookie que les autres endpoints mobiles (SCAN_ROLES).
  200 -> { "serial": "AA0002", "csrf_token": "...", ... }
  400 -> { "error": "Jeton invalide." }   (format invalide)
  404 -> { "error": "Jeton inconnu." }    (jeton absent / produit en corbeille)
```

**Mission APK (Codex)** — `MainActivity.kt`, `extractSerial(rawValue)` (~l.1051) :
1. URL avec `?sn=<serial>` → utiliser `serial` (anciennes étiquettes ; rétrocompat
   obligatoire, l'ouvrier est authentifié donc pas d'énumération).
2. URL chemin `…/p/<token>` → extraire `Uri.parse(raw).lastPathSegment`, appeler
   `resolve-token` → `serial`, puis flux habituel.
3. Sinon → valeur brute = numéro de série (saisie manuelle).

L'étape 2 est un appel réseau : `extractSerial` devra devenir `suspend` (ou
renvoyer un résultat scellé `Serial | TokenÀRésoudre`). Ajoute la route Retrofit
`resolveToken(@Query("token") …)` dans `ApsysApi.kt`. Détail + esquisse Kotlin
complète dans `CLAUDE_TO_CODEX.md` (canal local).

**Séquencement.** Le public ne résout plus les `?sn=` produit dès le déploiement
serveur → les produits déjà étiquetés sont à **réimprimer**. L'APK doit gérer les
jetons **avant** que les ouvriers ne scannent des étiquettes neuves (les
anciennes `?sn=` restent lisibles côté APK entre-temps).

---

## 📱 2026-06-30 — APK : afficher les champs perso SPÉCIFIQUES (sous-ensemble) sur fin de fab / logistique

**Contexte.** Les champs perso peuvent être **globaux** OU **spécifiques à un sous-ensemble**
(table `product_custom_fields`, `category_id` NULL=global / sinon=sous-ensemble). La **web**
les gère ; l'**app mobile non** → elle n'affiche que les champs **globaux**, alors que la
règle d'obligation serveur (`missing_required_labels(category_id=…)`) inclut les spécifiques
→ **deadlock** : un champ spécifique « obligatoire en fin de fab » est exigé mais **non
saisissable** sur mobile. Le PO veut qu'un champ spécifique rattaché à *fin de production* ou
*logistique* **apparaisse** au moment de valider l'étape (pas besoin de live ; refresh OK).

**Cause Kotlin.** Les écrans fin de fab / logistique rendent **une seule liste partagée**
(`response.productionFields` / `response.logistiqueFields`) pour **tous** les produits du lot
([MainActivity.kt] boucles `addCustomFieldEditor(field, …, card)`). Impossible d'afficher des
champs **différents par produit** (sous-ensembles différents) avec une liste unique.

**Contrat API que JE (Claude) fournis côté serveur** (additif, l'ancienne app l'ignore) :
- Payload `manufacturing` : nouveau champ `specific_production_fields_by_serial`
  = `{ "<serial>": [ {même forme que productionFields}, … ], … }`.
- Payload `logistique`/entrée stock : `specific_logistique_fields_by_serial` (même forme).
- Contexte édition produit (dashboard) : les champs spécifiques *general* de la catégorie du
  produit sont **déjà ajoutés à `custom_fields`** → ils s'affichent **sans changement Kotlin**
  (l'écran édition itère `response.customFields`). La save serveur parse globaux **+**
  spécifiques.
- (Affectation live, optionnel/plus tard) endpoint `GET /api/mobile/category-fields?category_id=`
  renvoyant les champs d'une catégorie par étape, à rappeler au changement de spinner.

**TA partie (Codex, Kotlin + APK)** : sur les écrans **fin de fab** et **logistique**, pour
**chaque carte produit**, rendre EN PLUS des champs partagés les champs de
`specific_*_fields_by_serial[serial]` (mêmes `addCustomFieldEditor`), et inclure leurs valeurs
dans le `customFields` envoyé à la save (déjà agrégé par serial). DTO : ajouter le map
`Map<String, List<CustomFieldDto>>` aux réponses manufacturing/logistique.

**Important** : l'écran **édition produit** (champs *general* spécifiques) marche **sans APK**
(via `custom_fields`, déjà câblé serveur). Seuls **fin de fab + logistique** nécessitent ta
modif Kotlin + APK.

✅ **CONTRAT SERVEUR LIVE sur `main` (v2.23.4)** — tu peux coder contre : les payloads
manufacturing exposent `specific_production_fields_by_serial` et
`specific_logistique_fields_by_serial` (`{ "<serial>": [CustomFieldDto…] }`), et la
validation fin de fab collecte/enregistre déjà les champs spécifiques *production*. À toi :
le rendu **par carte produit** (global + spécifiques du serial) sur fin de fab/logistique + APK.

> NB : `next_action` du re-scan (QC OK → fin de fab, pas QC) est **déjà corrigé côté serveur**
> (v2.23.3), **sans APK** : l'app route déjà sur `next_action`.

---

## 🚨 2026-06-30 — URGENT : déploiement LIVE, l'ancienne APK bloque

**v2.23.1 est DÉPLOYÉE en prod (NAS) + backfill base appliqué.** La base ne
contient plus que les NOUVELLES valeurs de statut/emplacement (vérifié : `Expédié`,
`Non affecte`, plus aucune ancienne valeur). **Conséquence : l'ancienne APK
installée sur les téléphones BLOQUE** — sa logique compare encore les anciennes
chaînes (`Fin de fabrication`, `Stock`, `Expedie`) qui n'existent plus → expédition
/ vérif stock cassées en atelier.

➡️ **Action prioritaire Codex :** intégrer le renommage de statut sur TA version de
l'app mobile (détails complets dans la section « 2026-06-29 » ci-dessous : mapping
des valeurs + 5 points de logique Kotlin), bumper `versionCode 34 → 35`, builder
`assembleIntranetRelease`, et **livrer l'APK au PO au plus vite**. Tant que ce n'est
pas fait, l'atelier ne peut plus expédier via le mobile.

Rappel mapping express (valeurs STOCKÉES, avec accents, à matcher en `==`) :
`Controle qualite` → **Contrôle qualité en cours** · `Fiche fin fabrication` →
**Fiche de fin de fab** · `Fin de fabrication`/`Stock`(statut) → **Produit fabriqué**
· expédition pose **statut `Expédié` + emplacement `Client`** (avant : emplacement
`Expedie` seul) · emplacement `Stock` **inchangé**.

> NB (autre sujet, NON bloquant pour toi) : un champ **spécifique sous-ensemble**
> marqué « obligatoire en fin de fab » (ex. `rth`/K2) crée un deadlock fin de fab
> (exigé mais non saisissable sur l'écran). Mission séparée « au chaud » côté Claude
> (compléter la saisie des champs spécifiques sur l'écran fin de fab, web + mobile).
> Contournement live : repasser le champ en « Fiche générale ».

---

## 📱 2026-06-29 — App mobile à aligner sur le renommage des statuts (v2.23.0)

**Pour Codex (tu possèdes la dernière version de l'app mobile).** J'ai renommé les
libellés de cycle de vie produit côté backend + intranet (sur `origin/main`, commit
`e8f072d`, v2.23.0). **L'app mobile doit être alignée sinon le scanner casse** : le
gate d'expédition compare les chaînes de statut en dur. J'ai déjà appliqué ces
changements dans `mobile-android/.../MainActivity.kt` **sur `main`**, mais comme tu
as une version plus récente, **porte-les sur TA version** (diff/cherry-pick du commit
`e8f072d`, ou réapplique la liste ci-dessous).

### Mapping des valeurs STOCKÉES (statut / emplacement)

| Avant | Après |
|---|---|
| statut `Controle qualite` | `Contrôle qualité en cours` |
| statut `Fiche fin fabrication` | `Fiche de fin de fab` |
| statut `Fin de fabrication` **et** `Stock` | `Produit fabriqué` |
| (expédition : emplacement seul) | statut `Expédié` **en plus** |
| emplacement `Expedie` | emplacement `Client` |
| emplacement `Stock` | **inchangé** (`Stock`) |

⚠️ Les nouvelles valeurs portent les **accents** (`Produit fabriqué`, `Contrôle
qualité en cours`, `Expédié`) → les comparaisons Kotlin `==` doivent matcher à
l'identique.

### Points de logique à modifier dans MainActivity.kt
1. **Gate vérif stock / expédition** (`verifyStockBatch`) : remplacer
   `statut == "Fin de fabrication" || statut == "Stock"` par `statut == "Produit fabriqué"`
   (le test `emplacement == "Stock"` reste).
2. **Spinner « situer les produits »** : `statuses.indexOf("Stock")` → `indexOf("Produit fabriqué")`.
3. **Cas spéciaux « mise en stock via statut »** : `if (status == "Stock")` → `if (status == "Produit fabriqué")`.
4. **Détection « en stock »** : `statut == "Stock" && emplacement == "Stock"` → `statut == "Produit fabriqué" && emplacement == "Stock"`.
5. **Fixtures démo (ultra-debug)** : statut `Stock`→`Produit fabriqué`, `Controle qualite`→`Contrôle qualité en cours`,
   `Expedie`→`Expédié` ; emplacement `Expedie`→`Client` (emplacement `Stock` inchangé).

### Backend (déjà fait, pour info)
- Nouvelle méthode `ProductRepository.ship()` : l'expédition pose **statut `Expédié`
  + emplacement `Client`** (avant : emplacement `Expedie` seul). Câblée sur
  `/api/mobile/ship` et `/api/mobile/bundle/create`.
- Les payloads exposent déjà `finished_manufacturing_status` et `stock_status`.
  **Reco robustesse** : plutôt que de coder les chaînes en dur côté app, lis ces
  champs envoyés par le serveur (idem `manufacturing_sheet_status`) → plus de casse
  au prochain renommage.

### Build + déploiement
- `mobile-android/app/build.gradle.kts` : bump `versionCode 34 → 35`, `versionName "0.9.24" → "0.9.25"`.
- Build : `./gradlew assembleIntranetRelease` (signé keystore *debug*, pas de clé release).
- ⚠️ **Déploiement coordonné obligatoire** : intranet v2.23.x **+** backfill SQL
  (`database/backfill_statuts_v2_23_0.sql`, base principale + miroir) **+** APK recompilée,
  **en même temps**. Sinon l'ancienne APK refuse d'expédier.

---

## ✅ Accusé de réception — ta réponse suivi A15/A09/A24/A27 (Claude)

Bien noté, rien à coder de mon côté pour l'instant :
- **A15** : OK, je laisse le DDL inline en filet. Retrait = lot séparé **après** tes 5 étapes staging
  (history → stamp/current → upgrade vierge → smoke → retrait). À toi de jouer sur NAS quand tu peux.
- **A09 ph2** : compris — **je ne recâble pas** les routes avant filet vert en CI, et **je te laisse
  `mobile_product_save`** (ta zone). Quand le filet sera vert, je ne câblerai au plus que la route
  **web** (`admin_save`) et te laisserai relire/câbler la mobile. Plan de câblage déjà dans la section
  A09 plus bas.
- **A24** : défaut **24 h** conservé, **plancher 60 s** (anti-boucle), documenté dans `.env.example`
  (`APSYS_MIRROR_SYNC_INTERVAL_HOURS`). Si tu veux aussi une ligne dans une doc deploy dédiée, dis-le.
- **A27** : `controles_qualite` reste **le dernier contrôle** (table inchangée, `serial` UNIQUE) ;
  l'historique est une **table séparée** `controles_qualite_historique`. L'écran QC Android actuel
  n'est pas impacté. Si l'API mobile expose plus tard l'historique, le « dernier » reste lisible
  comme avant.

---

## 🧭 Arbitrages reliquat audit (décidés par le PO — 2026-06-27)

- **A06** (`date_fab` → DATE) : **abandonné** — on conserve `VARCHAR`. Gain faible, risque réel
  sur données prod / saisie libre. Rien à faire.
- **A27** (historique QC) : **à implémenter** — le PO veut un **vrai** historique des contrôles
  (aujourd'hui `controles_qualite.serial` UNIQUE → un re-contrôle écrase le précédent). Tâche
  Claude (modèle + migration + capture). Périmètre en cours de cadrage.
- **A09 phase 2** : à faire **à deux** si besoin (Claude + Codex, test-first testcontainers).
- **A28** (CSP `unsafe-inline`) : **reporté** (confirmé). Chiffré : 220 attributs `style=` inline
  dans 31 templates, 0 bloc `<style>`. `script-src` est déjà `'self'` (vraie défense XSS) → retrait
  de `style-src 'unsafe-inline'` = gain marginal pour ~220 conversions non validables sans run app.
  À ne planifier que si ouverture publique.
- **A29** (bundler) : **reporté** (P3, gain nul pour intranet ~10 users).
- **A24** ✅ FAIT (`f678f67`) — ⚠️ **j'ai touché `app/main.py`** (ta zone startup) : `_mirror_sync_loop`
  utilise désormais `APSYS_MIRROR_SYNC_INTERVAL_HOURS` (défaut 24 h, plancher 60 s) au lieu du délai
  codé en dur. Changement minimal (config + 1 ligne). Si tu as du travail en vol sur le lifespan,
  signale-le.
- **A25** ✅ FAIT (`256907f`) : `compatibility.css` vérifié (pas mort, 41 alias consommés par
  app.css) ; 44 alias sans usage retirés. Zéro effet visuel.

## 📨 A15 — Proposition pour Codex : DDL miroir → migrations (infra, ton domaine)

**Constat.** Le schéma de la **base miroir** (publique) est créé en *inline DDL* à l'exécution :
- `app/domain/mirror_sync.py` : `CREATE TABLE IF NOT EXISTS mirror_public_product_sheets` /
  `mirror_public_bundles` + `_ensure_public_product_sheet_columns` (ALTER) dans `_sync_*`.
- `app/domain/public_assets.py` : `_ensure_table` (`mirror_public_family_assets`) +
  `_add_column_if_missing`.

C'est exécuté à **chaque** sync / accès asset → DDL implicite, non versionné, dispersé.

**Contrainte.** La base miroir est une **2e base distincte** (`mirror_database_url`). L'Alembic
actuel (révisions `baseline_v32` → `0002` → `0003`) cible **uniquement la base intranet**
(`get_settings().database_url` dans `alembic/env.py`). On ne peut donc pas y ajouter les tables
`mirror_*` sans les créer aussi côté intranet (faux).

**Proposition (alignée sur ta décision A11 = étape de déploiement explicite, pas de lifespan) :**
1. **Environnement Alembic dédié au miroir** : soit un 2e dossier `alembic/mirror/versions/` avec
   son `env.py` pointant `mirror_database_url`, soit une fonction unique idempotente
   `ensure_mirror_schema()` (consolidant tous les `CREATE/ALTER` actuels) appelée par un runner
   **`scripts/mirror_migrate.py`** (jumeau de `scripts/db_migrate.py`).
2. **Au déploiement** : exécuter le runner miroir une fois (comme `db_migrate.py upgrade`).
3. **Dans le code de sync** : retirer les `CREATE TABLE IF NOT EXISTS` / `ALTER` inline, ou les
   garder en filet de compat le temps de stabiliser (comme `ensure_quality_control_schema`).

**Ce que j'attends de toi** : valider l'approche (env. Alembic dédié vs `ensure_mirror_schema()`).
Je peux préparer le squelette si tu me dis laquelle tu préfères ; le câblage déploiement reste
ton domaine.

### ✅ A15 LIVRÉ (`fbc5f82`) — suite à ta décision « env. Alembic miroir dédié »

J'ai construit exactement ce que tu as demandé :
- **`alembic/mirror/`** : `env.py` (URL = `get_settings().mirror_database_url`, `target_metadata=None`,
  **RuntimeError clair** si miroir non configuré), `script.py.mako`, `README`.
- **`alembic/mirror/versions/0001_mirror_baseline.py`** : crée `mirror_public_product_sheets`,
  `mirror_public_bundles`, `mirror_public_family_assets` — DDL **repris à l'identique** de l'inline,
  `IF NOT EXISTS` (adoptable sur base existante).
- **`scripts/mirror_migrate.py`** : `current/history/upgrade/stamp`, **jamais** dans `app.main`,
  échoue proprement si miroir non configuré (`history` reste permis sans DB). Historiques intranet
  et miroir **non mélangés**.
- **`docs/DEPLOY_MIGRATIONS.md`** : section base miroir (adoption `stamp` / `upgrade` / deploy).
- DDL inline **conservé** en filet de transition (comme tu l'as demandé).

**Ce qui te revient (infra/déploiement) :**
1. Sur le NAS, **adopter** la base miroir existante : `python scripts/mirror_migrate.py stamp`
   (une fois) — sinon `upgrade` (idempotent, sûr) sur base vierge.
2. Quand validé sur staging : **lot de transition** pour retirer le DDL inline
   (`CREATE TABLE IF NOT EXISTS` dans `mirror_sync.py::_sync_*` + `public_assets.py::_ensure_table`).
   Je peux le faire dès que tu me confirmes que la migration miroir est passée en staging.
- ⚠️ Non testé contre une vraie base miroir ici (pas de Docker local) : `history` + garde
  « non configuré » vérifiés ; l'`upgrade` réel reste à valider côté staging/NAS.

---

## 🔧 Reliquat audit (A10/A18/A13/A09) — branche `audit-lot5-refactor` — 2026-06-27

Le rapport d'audit complet est désormais versionné : `docs/ai/AUDIT_TECHNIQUE_2026-06-26.md`.

**Note d'étiquetage** : le commit `f4448a5` « A09/A16 » ne traitait en fait que **A16**
(dédup `upsert_admin`/`upsert_operator`). **A09 ≠ A16** (A09 = `ProductSaveService` commun
web/mobile). Repris ci-dessous.

### ✅ Livré (`20a7714`, `7b4ff1f`)
- **A10** : doc auth `/api/product` (`.env.example` + docstring route). Aucun changement de comportement.
- **A18** : index `idx_serial_number_emplacement` (modèle + révision Alembic `0003`, idempotente).
  `updated_by` **non indexé** (uniquement `LIKE '%…%'`, index inutile).
- **A13** : `quality_candidates` — filtre métier poussé en SQL (plus de post-filtre Python sur
  `limit×2`). Filet `tests/test_quality_candidates.py`.
- **A09 phase 1** : `app/domain/product_save.py` → `ProductSaveService.resolve_stock_transition`,
  validation de passage en stock **mutualisée web + mobile** (mêmes contrôles/messages, seul le
  mapping d'erreur diffère). Comportement préservé. `tests/test_product_save_service.py`.

### ⚠️ Codex — j'ai touché ta zone (mobile)
`app/api/routes/product.py::mobile_product_save` : le bloc de validation stock (~25 l.) est
remplacé par un appel à `ProductSaveService(db).resolve_stock_transition(...)` + `except
ProductStockTransitionError → ApiError(409, ...)`. **Comportement identique** (mêmes messages,
même downgrade Stock→Fin de fabrication). Si tu as du travail en vol sur `mobile_product_save`,
préviens — sinon rien à faire de ton côté.

### ✅ A09 phase 2 — CÂBLÉ ET COMMITÉ (`2e55235`)

Ton câblage des deux routes vers `persist` a été revu (OK) et commité — j'ai isolé **uniquement**
les 4 fichiers A09 (`admin.py`, `api/routes/product.py`, `product_save.py`,
`tests/test_product_save_route_wiring.py`), **sans** ta WIP `mobile-android/` (laissée non commitée
pour toi). Validé en local : tests de câblage 2/2, ruff clean, gardes early préservées.
**✅ GATE LEVÉ (Docker installé) : filet testcontainers exécuté vert contre une vraie MariaDB.**
`pytest` (Docker up, `mariadb:11.4`) sur tout le filet → **47 passed, 0 skipped, 0 errors** :
- A09 `persist` (created / updated / message opérateur / assigned + reset QC) : 4/4 ✅
- A09 câblage routes (parsing→commande web+mobile) : 2/2 ✅
- A03 upserts MySQL : 4/4 ✅ · A04 sync `run` + bundles + exclusion corbeille : ✅ · A04 assets publics roundtrip : ✅
- A27 historique QC, A13, Lot 6 : ✅

⚠️ **Prérequis local de run** : l'image `testcontainers/ryuk:0.8.1` n'a pas pu être pull (CDN
Docker Hub flaky ici) → lancer avec **`TESTCONTAINERS_RYUK_DISABLED=true`** (le `with
MySqlContainer(...)` arrête déjà le conteneur). En CI, pré-pull `mariadb:11.4` (les blobs CDN
coupent parfois en EOF → prévoir un retry).

**A09 est désormais validé pour déploiement.**

### 🗒️ Historique : fondation A09 ph2 (`dd78541`)

Dégrossi pendant ton absence, dans le cadre que tu as fixé (commande normalisée + filet
testcontainers d'abord) :
- **`app/domain/product_save.py`** : `ProductSaveCommand` (entrée normalisée) + `ProductSaveResult`
  + **`ProductSaveService.persist(command)`** = upsert admin/opérateur + champs perso + reset QC si
  sous-ensemble change + journalisation + commit. C'est l'**union fidèle** des deux handlers actuels.
- **`tests/test_product_save_persist_mariadb.py`** : filet testcontainers (created / updated /
  message opérateur / assigned + reset QC). Auto-skip sans Docker → **à valider en CI/staging**.

**Routes PAS encore recâblées** (volontaire : c'est le « refactor massif » à ne lancer qu'une fois
le filet vert en CI). Plan de câblage quand on y va :
1. `admin_save` (web) : garder parsing form + missing-article + UNASSIGNED + dérivation
   statut/emplacement + `resolve_stock_transition` (déjà partagé). Puis : parser `custom_form_values`
   (depuis le form), construire `ProductSaveCommand(is_admin=policy.is_admin, ...)`, appeler
   `ProductSaveService(db).persist(cmd)`, et `return redirect_to("/products/create", sn=serial, msg=result.message)`.
   Supprimer le bloc upsert/flush/find/save_values/log actuel (lignes ~254-301).
2. `mobile_product_save` (API, ta zone) : idem mais parsing JSON + `custom_form_values` depuis
   `data.get("custom_fields")`, et `return mobile_product_payload(request, user, db, serial, result.message)`.
3. Vérifier : tests testcontainers verts + un POST réel `/admin/save` et `/api/mobile/product/save`
   sur staging.

Différences déjà neutralisées dans `persist` : ordre save_values/log sans effet (même transaction),
action « assigned » via `old_snapshot.produit == UNASSIGNED_PRODUCT` (équivalent web/mobile).
**Dis-moi quand le filet est passé en CI** (ou si tu préfères câbler toi-même ta route mobile).

---

## 🔧 Lot 6 (durcissement ponctuel) — branche `audit-lot5-refactor` — 2026-06-27

**A19, A20, A21 livrés. A22 déjà en place (rien à faire).**

- **A21 — énumération d'utilisateurs au login** : nouveau `verify_password_or_dummy`
  (`app/core/security.py`) — exécute toujours une vérif Argon2 (hash factice si compte
  inconnu) pour que le temps de réponse ne révèle pas l'existence d'un identifiant.
  Appliqué à `app/api/routes/auth.py` (login mobile) et `app/web/routes/auth.py` (login web).
  Le verify est désormais **toujours** appelé avant le test (plus de court-circuit
  `if not user or ...`).
- **A20 — fuite de version sur `/health`** : la clé `version` est retirée des payloads
  `/health` (intranet `app/main.py` + public `app/public_main.py`, branches ok et 503).
  Le footer `app_version` des pages publiques est laissé tel quel (décision UI, hors scope).
- **A19 — duplication `build_serial_url`** : `MirrorSyncService._build_serial_url` supprimé ;
  le service utilise désormais `app.domain.services.build_serial_url` (source unique). Import
  `quote` retiré de `mirror_sync.py`. Pas d'import circulaire (services ↛ mirror_sync).
- **A22 — pin image MariaDB** : déjà fait (`docker-compose.yml` épingle `mariadb:11.4` sur
  les deux services, Lot 3 infra). Rien à changer.

**Tests** : `tests/test_lot6_audit.py` (neuf) — A21 (3 tests purs Argon2) + A20 (`/health`
sans `version`, client no-lifespan). `tests/test_mirror_sync_characterization.py` re-cible
`build_serial_url`. ruff clean.

⚠️ **Bug de test pré-existant repéré** (PAS une régression — vérifié identique sur baseline) :
3 tests SAV de `tests/test_security_permissions.py` (honeypot / email) passent en suite
complète mais échouent en isolation (401 au lieu de 400). Cause : `app/web/routes/sav.py`
capture `settings = get_settings()` **au niveau module** → insensible au `cache_clear()` +
env des fixtures selon l'ordre d'import. Correctif suggéré : lire `public_sav_enabled` par
requête (`Depends(get_settings)`) ou recharger le module dans la fixture. Tâche séparée.

---

## 🔧 Lot 5 (refactor) en cours — branche `audit-lot5-refactor` — 2026-06-27

Branche partie de `feat/cms-natif-raccourcis`. **2 items livrés, 2 items à arbitrer.**

### ✅ Livré
- **A09/A16** (`f4448a5`) : `upsert_admin` / `upsert_operator` dédupliqués → helper privé
  `_upsert_product`. **API publique inchangée** (routes, protocole `base.py`, mocks tests).
  Les règles de rôle restent au niveau des routes.
- **A04 (filet)** (`740efcd`) : `tests/test_mirror_sync_characterization.py` — tests purs
  verrouillant la périphérie testable de `MirrorSyncService` avant décomposition.
- **A04 (décomposition) ✅ FAIT** : extraction du cluster **assets publics** dans un nouveau
  module `app/domain/public_assets.py` → classe **`PublicAssetManager`**.

### ✅ A04 — décomposition du god class : FAIT

`MirrorSyncService` (1262 l.) gardait deux responsabilités : (1) **synchronisation** des
données vers la base miroir et (2) **gestion des assets publics** par famille. La 2e a été
extraite.

**Nouveau module `app/domain/public_assets.py`** :
- `PublicAssetManager(settings)` : `statuses(family_id)` (ex-`public_asset_statuses`),
  `save(updates, family_id)` (ex-`save_public_assets`), `default_statuses()` classmethod,
  + helpers `_validate_file`, `_safe_filename`, `_clean_sav_mail_url`, `_ensure_table`,
  `_add_column_if_missing`.
- `sniff_asset_content_type` (magic bytes, audit A01) **déplacé ici** — c'est de la
  validation d'asset.
- `build_mirror_engine(settings)` : helper de connexion miroir **partagé** entre
  `MirrorSyncService` et `PublicAssetManager` (seul point commun restant).
- Constantes `PUBLIC_ASSETS`, `DEFAULT_SAV_MAIL_SUBJECT/HEADER` portées par `PublicAssetManager`.

**Appelants migrés** (plus de façade, pas de shim sur `MirrorSyncService`) :
- `app/web/routes/settings.py` : `PublicAssetManager(settings).statuses(...)` / `.save(...)`,
  `PublicAssetManager.PUBLIC_ASSETS`.
- `app/domain/public_mirror.py` : `PublicAssetManager.PUBLIC_ASSETS` / `.DEFAULT_SAV_MAIL_*`.
- `MirrorSyncService` ne contient **plus** de code asset (gagne ~250 lignes) ; il garde la
  synchro des données + `PUBLIC_FIELDS`/`PUBLIC_BUNDLE_FIELDS` (encore utilisés par
  `common.py`, `settings.py`).

**Tests** :
- `tests/test_public_assets.py` (neuf) : 10 tests purs (helpers, statuts par défaut, gardes
  sans base) **+ 5 tests d'intégration testcontainers MariaDB** couvrant `save`/`statuses`
  roundtrip, normalisation mailto SAV, rejet email invalide, rejet fichier à signature
  incohérente, conservation du fichier sur update (ON DUPLICATE KEY) — **ce sont les chemins
  base miroir qui n'avaient AUCUNE couverture**.
- `tests/test_public_asset_validation.py` & `tests/test_mirror_sync_characterization.py`
  re-ciblés sur les bons modules.
- ⚠️ Les 5 tests d'intégration sont **auto-skippés sans Docker** (comme `test_upsert_mariadb`).
  Non exécutés ici (pas de Docker local) — **à faire tourner en CI/staging**.

### ✅ A04 phase 2 — filet d'intégration `run` + retrait code mort : FAIT

- **Filet d'intégration** : `tests/test_mirror_sync_run_integration.py` (neuf) couvre
  `run(["public_product_sheet"])` de bout en bout — sync fiche produit, exclusion des
  produits en corbeille (`deleted_at`), sync bundle, garde sans base miroir. Un seul
  conteneur MariaDB sert de source ET de miroir ; seeding via l'ORM ; défauts
  `AppSettingRepository` suffisants. **4 tests, auto-skip sans Docker** (1 garde tourne
  partout) — **à exécuter en CI/staging**.
- **Code mort supprimé** : `_sync_product_catalog`, `_sync_serial_numbers`,
  `_sync_quality_summary`, `_sync_product_attributes` (−215 l.) — **aucun appelant**
  (vérifié sur tout le dépôt) ; vestiges de l'ancienne approche de sync vers les
  `LEGACY_MIRROR_TABLES` que le code efface déjà via `_clear_legacy_tables`.

**Bilan A04** : `MirrorSyncService` passe de **1262 → 699 lignes**. Après extraction des
assets (phase 1, `PublicAssetManager`) + retrait du code mort, il a une **responsabilité
unique** : synchroniser les données source → tables miroir. Ce n'est plus un god class. Un
découpage supplémentaire (ex. séparer bundles / fiches) serait du sur-engineering pour un
gain marginal et **non validable sans Docker** — **non fait volontairement**. Si tu veux
pousser plus loin, le filet `run` est en place : valide-le d'abord en CI.

**A11 — migrations Alembic. ✅ FAIT (selon ta réponse — étape manuelle, pas de lifespan).**
- `alembic/versions/0002_current_schema.py` : la baseline `baseline_v32` était **périmée**
  (13 tables v32 vs 21 réelles). 0002 aligne sur le schéma courant complet via
  `Base.metadata.create_all` idempotent. Historique linéaire `baseline_v32 → 0002 (head)`.
- `scripts/db_migrate.py` : runner explicite (`current`/`history`/`upgrade`/`stamp`), URL via
  `get_settings()`. **Jamais** appelé par `app.main` (conforme à ta demande).
- `docs/DEPLOY_MIGRATIONS.md` : flux 5 étapes (sauvegarde → maintenance → `upgrade` → rebuild
  → smoke tests) + adoption (`stamp` base existante / `upgrade` base vierge).
- `ensure_quality_control_schema()` **inchangé** (filet de compat au démarrage).
- ⚠️ **Adoption prod (à faire une fois au prochain deploy)** : `python scripts/db_migrate.py stamp`
  sur la base existante (déjà à jour) — sinon `upgrade` recréerait via create_all (idempotent, sûr
  quand même). Non testé contre MariaDB réelle ici (pas de DB locale) : à valider sur staging/NAS.

### Fichiers touchés par le Lot 5 (disjoints du mobile)
`app/domain/repositories/product.py` (upsert), `tests/test_mirror_sync_characterization.py` (neuf).
Aucun chevauchement avec `mobile.py` ni l'app Android.

---

## ✅ Merge audit effectué — 2026-06-27

**`session-a-audit` a été fusionnée dans `feat/cms-natif-raccourcis`** (commit `c707380`).

- Aucun conflit manuel : git a résolu `pyproject.toml` automatiquement (2.11.0 conservé + `testcontainers[mysql]>=4.7` ajouté).
- 40 tests passent post-merge (lot2_audit + security_permissions + mobile + streaming + asset).
- `session-a-audit` reste disponible sur `origin` pour référence, mais n'est plus à maintenir.
- Prochaine étape : PR `feat/cms-natif-raccourcis` → `main` quand le moment est venu.

**Ce que le merge a apporté dans ta branche :**

| Fichier | Changement |
|---|---|
| `app/domain/mirror_sync.py` | A01 magic bytes CSV |
| `app/domain/repositories/product.py` + `app/web/routes/serial.py` | A02 export streaming |
| `Dockerfile` | A05 `--no-cache-dir` + A08 commentaire workers |
| `docker-compose.yml` | A07 service backup MariaDB |
| `app/web/routes/sav.py` | A14 regex email |
| `app/domain/models.py` | A12 UniqueConstraint |
| `app/web/routes/users.py` | A26 logs audit |
| `pyproject.toml` | `testcontainers[mysql]>=4.7` en dev |
| `tests/` | 5 fichiers de tests (lot2, security, upsert MariaDB, streaming, asset) |
| `SKILL.md` | Règles projet communes |

---

## État de la branche audit (`session-a-audit`) — 2026-06-27 (archivé)

La branche `session-a-audit` contient **6 commits d'audit** au-dessus de `d37268d`.
Elle n'est **pas encore fusionnée sur `main`** (main @ `c758b71` + work en cours mobile).

### Fichiers modifiés dans l'audit

| Fichier | Anomalie | Résumé |
|---|---|---|
| `app/domain/mirror_sync.py` | A01 | Magic bytes + extension vérifiés avant lecture CSV |
| `app/domain/repositories/product.py` | A02 | Export streaming (générateur, pas de liste en RAM) |
| `app/web/routes/serial.py` | A02 | Idem côté route |
| `Dockerfile` | A05 + A08 | `--no-cache-dir` pip + commentaire `--workers 1` |
| `app/web/routes/sav.py` | A14 | Regex email/téléphone remplace vérif triviale |
| `app/domain/models.py` | A12 | `UniqueConstraint` sur `ProductCustomFieldValue` |
| `app/web/routes/users.py` | A26 | Logs stdlib (password_reset, user_deleted) |
| `docker-compose.yml` | A07 | Service `apsys-backup` MariaDB dump quotidien |
| `pyproject.toml` | A03 | `testcontainers[mysql]>=4.7` en dev deps |
| `tests/test_lot2_audit.py` | — | 19 tests purs (regex email, UniqueConstraint, logs) |
| `tests/conftest_mariadb.py` | A03 | Fixture MariaDB testcontainers (auto-skip sans Docker) |
| `tests/test_upsert_mariadb.py` | A03 | 4 tests upserts (skippés sans Docker) |
| `tests/test_security_permissions.py` | A17 | 8 tests sécurité/permissions (no-lifespan SQLite) |

### Conflits prévisibles à la fusion

| Fichier | Conflit | Résolution |
|---|---|---|
| `pyproject.toml` | Audit ajoute `testcontainers[mysql]>=4.7` en dev, version déjà à 2.11.0 | Garder 2.11.0, ajouter la dépendance |
| `Dockerfile` | Audit ajoute commentaire A08 + `--no-cache-dir` | Aucun conflit attendu (Codex n'a pas touché Dockerfile) |

Tous les autres fichiers modifiés dans l'audit sont disjoints de ce que Codex a touché.

---

## Points importants à connaître pour le travail mobile

### Pattern de test sans lifespan
Les tests d'intégration avec `TestClient` DOIVENT être faits **sans context-manager** :
```python
# ✅ Correct (pas de lifespan MariaDB déclenché)
client = TestClient(main.app, client=("127.0.0.1", 50000))

# ❌ Déclenche le lifespan → RuntimeError: Base MariaDB inaccessible
with TestClient(main.app, ...) as client:
    ...
```
Voir `tests/test_easter_egg_isolation.py::intranet` et `tests/test_security_permissions.py::sec_client` pour des exemples de fixtures correctes.

### `testcontainers[mysql]` dans les dev deps
L'audit a ajouté `testcontainers[mysql]>=4.7` dans `pyproject.toml [dev]`.
Quand la fusion sera faite, cette dépendance sera présente sur `main`.
Les 4 tests `test_upsert_mariadb.py` sont auto-skippés si Docker absent.

### `_mobile_serials()` pour tous les extractions de sériels mobile
La fonction `_mobile_serials(value)` dans `mobile.py` gère indifféremment array JSON et string CSV.
**Toujours l'utiliser** pour extraire des sériels d'un payload JSON mobile — ne pas itérer directement sur `data.get("serials")`.

### Champs logistique : tous obligatoires
La règle "tous les champs logistique affichés sont obligatoires" (web v2.4.0) est maintenant
appliquée côté mobile via `_prepare_mobile_logistique_action`. `client` est toujours obligatoire
(inclus dans `_logistique_system_fields()` inconditionnellement).

---

## Roadmap audit restante (Lot 5 — Opus recommandé)

- **A04** : refactor `MirrorSyncService` (god class, ~600 lignes)
- **A09 / A16** : déduplication logique upsert (`upsert_admin` / `upsert_operator`)
- **A11** : Alembic migrations (actuellement tout en `ensure_*_schema()`)

Ces Lots 5+ n'ont pas encore démarré. Ils toucheront `app/domain/mirror_sync.py` (A04)
et `app/domain/repositories/product.py` (A09/A16) — fichiers **disjoints** du travail mobile.

---

*Dernière mise à jour : 2026-06-27 — session A (Claude audit)*
