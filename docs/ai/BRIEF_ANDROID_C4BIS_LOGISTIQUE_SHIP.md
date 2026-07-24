# Brief mobile — C4bis : expédition au scan (solo + lot), APK 1.2.1

> Émis par la coordination mobile (Claude Fable 5) le 2026-07-24. **Lot MOBILE** (duo mobile),
> second et dernier lot de la mini-mission logistique (cf. `docs/ai/CADRAGE_LOGISTIQUE_C4BIS.md`).
> Le lot backend C4bis (capacité `scan.ship` + `secondary_actions: ["ship"]`) est **déjà mergé
> sur `main` (v1.32.0, PR #64)** — le contrat serveur est en place, ce lot le consomme.
> Aucun secret / URL / IP / keystore dans ce lot.

## 0. But

Rétablir le parcours logistique (expédition / bon de livraison) rendu inaccessible par D5-B, **sans
réintroduire le picker Production/Logistique**, en consommant l'action serveur `secondary_actions:
["ship"]` déjà émise sur un produit **en stock**. L'expédition doit fonctionner **en solo et en
lot**. Extension strictement additive des couches D5-A/B/C ; **aucun nouvel endpoint, aucun nouveau
contrat réseau, aucune règle métier neuve** — on réutilise l'écran de finalisation logistique
existant, intact.

## 1. Modèle / effort recommandés

**Claude Opus 4.8, effort medium.** Lot petit et bien cerné (une capacité miroir, une politique
parallèle, un plan de lot, un routage vers un écran existant), mais deux invariants de correctness
comptent : **exclusion mutuelle ship ⋁ return_sav** et **lot commun seulement si TOUS éligibles**.
Escalader au coordinateur au moindre doute de contrat.

## 2. État des lieux (à NE PAS réécrire — tout est câblé)

Base = tip mobile `f65e2f3` (branche `hardening/mobile-production-1.2`, 1.2.0/vc104).

- **Écran de finalisation logistique INTACT** : `LogisticsController`, `LogisticsScreenBinder`,
  `LogisticsFormAdapter.ship(...)` / `shipBatch(...)`, route `NativeRoute.LOGISTICS_ACTIONS` →
  `screenRouter.showLogisticsActions(serials: List<String>)`, API `GET /api/mobile/logistique/context`
  + `POST /api/mobile/ship`. Collecte déjà client / n° de commande / champs logistiques et expédie.
- **Cause de la régression** : plus aucune navigation vers cet écran. `menuLogisticsScanButton`
  pointe désormais sur le scanner universel (`showScannerScreen()`), qui route par `next_action` —
  table C4 §9 sans action d'expédition. **On ne rebranche PAS le bouton sur l'ancien mode** ; on fait
  émerger l'action « Expédier » depuis le scan, pilotée serveur, exactement comme `return_sav`.

## 3. Périmètre (strictement additif, parallèle à `return_sav`)

### 3.1 Capacité — `MobileApiCapabilities.kt`
- Constante `SCAN_SHIP = "scan.ship"` (miroir du backend) + accesseur `supportsShip`.
  Parallèle exact de `SCAN_RETURN_SAV` / `supportsReturnSav`.

### 3.2 Politique — `ScannerAuthorizationPolicy.kt`
- Ajouter `fun canOfferShip(secondaryActions: List<String>?): Boolean` parallèle à `canOfferReturnSav` :
  ```
  capabilities.supportsShip &&
    (secondaryActions?.any { it.trim() == ACTION_SHIP } == true) &&
    hasPermission(PERMISSION_SHIP)
  ```
  - `ACTION_SHIP = "ship"` (companion), `PERMISSION_SHIP = "logistique.expedier"` (permission RBAC
    déjà présente dans `OPERATEUR_PERMISSIONS`).
  - ⚠️ **Différence avec return_sav** : ship passe par `POST /api/mobile/ship` (façade logistique),
    **PAS** par `/batch/status`. Donc `canOfferShip` **n'exige PAS** `supportsBatchStatusTransition`.
    Ne pas copier cette condition par réflexe.

### 3.3 Routage solo — `ScanRoutingDecider.kt`
- Ajouter `ACTION_SHIP`… non : le `next_action` reste `view_product`. Ajouter au `data class
  ScanRouteDecision` le champ `val offerShip: Boolean`, calculé :
  `destination == ScanDestination.VIEW_PRODUCT && policy.canOfferShip(response.secondaryActions)`.
  - ⚠️ `offerShip` et `offerReturnSav` sont tous deux portés par `VIEW_PRODUCT` mais **mutuellement
    exclusifs côté serveur** (stock ⇒ ship ; expédié ⇒ return_sav). Ne pas supposer qu'un seul suffit :
    les calculer indépendamment, l'exclusion vient du serveur.

### 3.4 Plan de lot — `UniversalBatchActionPlanner.kt`
- Ajouter `data class CommonShip(val serials: List<String>, override val summary: BatchSummary)` au
  `sealed interface UniversalBatchPlan`.
- Dans la branche `ScanDestination.VIEW_PRODUCT`, remplacer la décision binaire actuelle par :
  ```
  when {
    routed.all { it.decision.offerShip }      -> CommonShip(serials, summary)
    routed.all { it.decision.offerReturnSav } -> CommonReturnSav(serials, summary)
    else                                       -> Mixed(summary)
  }
  ```
  - Un lot mélangeant produits en stock (ship) et expédiés (return_sav) ⇒ **`Mixed`** (décision PO 4 :
    action commune seulement si TOUS éligibles à la MÊME action). Non-régression : un lot 100 %
    expédiés reste `CommonReturnSav`.

### 3.5 Consommation UI — `MainActivity.kt`
- **Solo** (`handleScanRouting`, autour de la ligne 1237-1240) : dans la branche `VIEW_PRODUCT`,
  après `screenRouter.showDashboard(serial)`, si `decision.offerShip` → proposer « Expédier » qui
  **ouvre l'écran de finalisation logistique** pour cette série :
  `screenRouter.showLogisticsActions(listOf(serial))`. (≠ return_sav : pas un simple dialogue de
  confirmation — l'expédition a besoin des champs partagés du bon de livraison, que cet écran
  collecte déjà.)
- **Lot** (`presentUniversalBatchPlan`, autour de la ligne 1370) : `is UniversalBatchPlan.CommonShip
  -> screenRouter.showLogisticsActions(plan.serials)`. **Ne PAS** router vers `confirmUniversalTransition`
  (réservé aux cibles `/batch/status` STOCK / RETURN_SAV).
- **Convergence** : solo = liste d'une série ; les deux passent par le même écran
  `LOGISTICS_ACTIONS` → `LogisticsFormAdapter.ship/shipBatch` → `POST /ship`. Aucun nouveau chemin.
- Chaînes UI : ajouter les libellés « Expédier » / question de confirmation dans `strings.xml`
  (parallèle à `return_sav*`). Rien en dur.

## 4. Interdits / garde-fous

- Pas de nouvel endpoint, pas de nouveau contrat DTO réseau, pas de picker Production/Logistique
  réintroduit, pas de règle métier d'éligibilité côté mobile autre que le filtrage déjà porté par
  `secondary_actions` serveur.
- Ne pas toucher la branche `return_sav` ni les cibles `/batch/status`.
- Ne jamais générer/renseigner keystore, mot de passe, URL prod, signature : **build de
  vérification uniquement** (variant `ciProof` / debug). La release signée reste hors session (D7-b,
  propriétaire seul).
- Branche parallèle, jamais de commit direct sur `main`. Aucun push sans revue indépendante + GO PO.

## 5. Tests (JVM pures, obligatoires — parallèles à l'existant)

- `ScannerAuthorizationPolicyTest` : `canOfferShip` vrai si capacité `scan.ship` + marqueur `ship` +
  permission `logistique.expedier` ; faux si capacité absente / marqueur absent / permission absente ;
  chemin superadmin. Non-régression `canOfferReturnSav` inchangée.
- `ScanRoutingDeciderTest` : `view_product` + `secondary_actions=["ship"]` + capacité ⇒ `offerShip=true`,
  `offerReturnSav=false` ; `secondary_actions=["return_sav"]` sur un expédié ⇒ inverse ; exclusion mutuelle.
- `UniversalBatchActionPlannerTest` : lot 100 % ship ⇒ `CommonShip` ; lot ship+return_sav ⇒ `Mixed` ;
  lot 100 % return_sav ⇒ `CommonReturnSav` (non-régression) ; un élément non éligible ⇒ `Mixed`.
- `MobileApiCapabilitiesTest` / `MobileApi12ContractTest` : `scan.ship` reconnu et typé.
- Lancer **toute la suite JVM** (`testDebugUnitTest`, actuellement 1425 tests) : zéro régression, plus
  les nouveaux. Lint 0/4, R8 `ciProof` OK, `git diff --check` propre, scan secrets propre.

## 6. Versioning & build

- `app/build.gradle.kts` : `versionCode = 105`, `versionName = "1.2.1"` (depuis 104/1.2.0).
- Notes de version : `mobile-android/docs/RELEASE_NOTES_1_2_1.md` (nouvelle) résumant « expédition
  rétablie au scan, solo + lot ». Mentionner que 1.2.0 avait la logistique en limitation connue.
- **Build via processus détaché WMI** (cf. [[apk-build-loopback-blocker]]) — la chaîne Gradle
  standard échoue dans l'arbre de processus Claude.

## 7. Livraison attendue

Fichiers touchés, branche/HEAD/parent, diff exact ; suite JVM complète verte (compte avant/après) ;
lint + R8 ciProof ; version bumpée 1.2.1/vc105 ; note de version 1.2.1 ; note de livraison dans le
canal mobile. Puis arrêt sur « Revue C4bis mobile » (revue coordinateur + GO PO avant tout push
distant, comme les lots D5/D7).

## 8. Suite (hors ce lot)

Après intégration : recette device par le propriétaire (solo + lot, champs partagés, lot mixte =
Mixed, compat serveur sans capacité = aucune action) ; puis release réelle signée 1.2.1 (D7-b,
propriétaire seul, keystore/URL/signature hors session).
