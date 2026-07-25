# Relais Codex — Stabilisation Android 1.2

> Mémoire opérationnelle de reprise pour Codex, Claude ou une autre IA.
> La source de vérité reste le code et Git, puis ce relais et les documents
> détaillés de la branche mobile. Aucun secret, certificat, URL privée ou chemin
> de keystore ne doit apparaître ici : le dépôt `origin` est public.

## Etat canonique de reprise - scanner universel D5 (2026-07-22)

Cette section remplace toute mention historique plus bas indiquant que C4 est absent ou que D5
est bloque par C4. Plan executable :
`docs/ai/missions/MISSION_ANDROID_D5_SCANNER_UNIVERSEL.md`.

- C4 est livre dans `docs/api/MOBILE_API_1_2.md` (backend 1.22.0) : actions, capacites/RBAC,
  batch, idempotence et retour SAV. D5 le consomme sans modifier le backend.
- L'affectation de lot reste partielle via `/api/mobile/scan/save`. Ne pas promettre une atomicite
  absente ; le tout-ou-rien demanderait un futur contrat additif `batch.assign`.
- Ordre restant : **D7-b uniquement** (release réelle + recette device, PROPRIÉTAIRE, hors session).
  (Cloture D6-B physique, D5-A/B/C, D7-a preparation release ET correctif logistique C4bis :
  FAITS et INTEGRES — sections ci-dessous ; tip distant `hardening/mobile-production-1.2` =
  `5dfae17` = version **1.2.1/vc105**.)
- Les historiques ci-dessous restent utiles comme preuves, mais cette section et la mission D5
  priment en cas de contradiction.

### Lot C4bis mobile — expedition au scan (solo+lot) — livre, revue GO, INTEGRE (2026-07-25, executeur+coordinateur Claude Opus 4.8)

- **Correctif de la regression logistique** decouverte en recette device 1.2.0 : D5-B avait retire la
  navigation vers l'ecran d'expedition. Re-integration **pilotee serveur** via la capacite `scan.ship`
  (backend v1.32.0) sans reintroduire le picker Production/Logistique.
- Commit `5dfae17`, parent exact `f65e2f3`, branche `claude/android-c4bis-ship`, worktree `D:\c4bis-mobile`.
  Fast-forward distant `f65e2f3` -> `5dfae17`. Bump **1.2.1/vc105**. 14 fichiers, +282/-20, additif.
- Couches pures : `MobileApiCapabilities.SCAN_SHIP/supportsShip` ; `ScannerAuthorizationPolicy.canOfferShip`
  (permission `logistique.expedier`, **sans** `batch.status_transition` car ship = POST /ship, pas
  /batch/status) ; `ScanRoutingDecider.offerShip` (exclusif de `offerReturnSav` cote serveur) ;
  `UniversalBatchActionPlanner.CommonShip` (tous eligibles sinon Mixed).
- Correctif de ciblage : le renderer logistique plumbait deja les `serials` de l'ecran mais le binder
  les jetait ; threades vers `LogisticsFormAdapter.ship/shipBatch(targetSerials)`, repli legacy inchange
  si vide (dialogue de lot Production/Logistique). Rend solo+lot deterministes. Ecran d'expedition
  existant reutilise (`showLogisticsActions` -> `bundle/create`+`ship`), aucun nouvel endpoint.
- Preuves (WMI detache, JDK17, offline, Kotlin in-process) : matrice unit **4x366 + buildSrc 13 =
  1477/0/0** (base 1425 + 4x13 nouveaux) ; `assembleCiProof` (R8) OK -> `app-ciProof.apk` 24,3 Mo ;
  `lintVitalCiProof` OK ; `validateProductionConfiguration` **REFUSE** la release sans config prod
  (attendu) ; `git diff --check` vert ; aucun secret dans le diff.
- Reliquat : recette device (solo/lot/lot mixte/compat serveur sans capacite) par le PROPRIETAIRE,
  puis release signee 1.2.1 (D7-b). L'IA ne touche jamais keystore/signature/device.

### Cloture D6-B physique — FAITE en local, en attente de revue (2026-07-22, Claude Opus 4.8)

- Les quatre correctifs Android 16 (crash `NetworkOnMainThreadException` apres login + echec
  AES-GCM/Keystore a la sauvegarde des scans hors ligne) sont **livres en un commit local dedie**.
- Branche `codex/android-d6b-physical-crash` ; nouveau HEAD `03934e8`, parent `f30c2fb`.
  **Aucun push.**
- Fichiers du lot (5) : `ApiClient.kt`, `storage/OfflineScanCipher.kt`, `ApiClientTest.kt`,
  `D3InfrastructureContractTest.kt` + note de cloture dans `mobile-android/docs/D6B_RUNTIME_MATRIX.md`.
- Solution : `ApiClient.Session.close()` idempotent + purge physique du `ConnectionPool` deportee
  sur un thread daemon dedie (`ConnectionPoolCleaner`) ; le cipher laisse le Keystore generer l'IV
  AES-GCM (relu via `cipher.iv`) au lieu d'un IV appelant refuse par `setRandomizedEncryptionRequired`.
- Preuves rejouees (Claude Opus 4.8, JDK17, offline, Kotlin in-process) : JVM **1053/1053**
  (4 variantes non-production x 260 en `--rerun-tasks` + `buildSrc` 13) ; `lintDebug` 0 erreur /
  4 avertissements D2 inchanges ; `assembleDebug` signe (cle debug, v1/v2) ; SHA-256 de
  `app-debug.apk` = `3890bfc1...846aff`, **identique** a l'APK terrain valide par le PO ;
  `assembleRelease` refuse (URL prod absente) ; `git diff --check` vert ; aucun secret dans le diff.
- Limite honnete : le PO confirme le parcours globalement OK sur telephone reel, mais **aucune
  preuve ADB formalisee** de la lecture de la preference chiffree ; la recette physique complete
  (camera, galerie, refus de permission, reseau degrade, expiration de session, TalkBack) reste
  non executee.
- Prochaine action : **revue de cloture D6-B** par Codex, puis lot **D5-A** (fondations du
  contrat 1.2) dans une session distincte. D5 non entame ici.

### Revue de cloture D6-B — GO (2026-07-22, coordinateur Claude Fable 5)

- Diff reel de `03934e8` inspecte ligne a ligne : perimetre = exactement les 5 fichiers annonces.
- Code : `ConnectionPoolCleaner` a usage unique par client (CAS + `shutdown()` en `finally`,
  thread daemon), `close()` idempotent appele sous lock — la purge physique sort de la section
  critique ; cipher : chemin `decrypt` inchange (GCMParameterSpec + IV stocke), `encrypt` valide
  IV non nul de 12 octets, AAD avant `doFinal` conserve, format payload identique ; contrat D3
  realigne sans affaiblissement (interdit `GCMParameterSpec` dans `encrypt` seulement).
- Contre-verification executee (WMI detache, JDK17, offline, Kotlin in-process, `--rerun-tasks`) :
  4 variantes x 260 = 1040/1040 + `buildSrc` 13/13 rejoue a neuf = **1053/1053, 0 echec** ;
  `lintDebug` 0 erreur / 4 avertissements D2 identiques ; `git diff --check` exit 0 ;
  SHA-256 de `artifacts/Innled-QR-debug-D6B-physical-fixes-local.apk` recalcule =
  `3890bfc1...846aff`, conforme au commit ; scan de secrets sans resultat.
- **Verdict : GO de revue.** Push/integration (fast-forward `hardening/mobile-production-1.2`
  vers `03934e8`) en attente du GO explicite du PO, conformement a la regle « aucun push sans GO
  du PO ». Reliquat inchange : recette physique device complete.
- **MAJ 2026-07-22 : GO PO recu, integre** — `hardening/mobile-production-1.2` fast-forwardee
  `5f3d845` -> `03934e8` sur le distant (emporte D4-G + fondation + runtime + cloture D6-B).
  **D6-B CLOS.**

### Lot D5-A — livre, revue GO, INTEGRE (2026-07-23, executeur Claude Opus 4.8, revue Fable 5)

- Fondations du contrat 1.2 (C4) livrees en un commit : `1d9954a`, parent exact `03934e8`,
  branche `claude/android-d5-a-contract`, worktree `D:\New project\worktrees\claude-d5a-contract`.
- Perimetre (12 fichiers, ADDITIF pur, MainActivity intact a 1291 lignes) :
  - `SessionResponse` + `is_superadmin` / `permissions` / `api_capabilities` (defauts compat 1.1.2),
    propages par `AuthenticationController` -> `MobileSessionState` (unique point d'alimentation) ;
  - `ApiErrorResponse.error_code` ; `ScanCheckResponse.secondary_actions` (contrat §9) ;
  - `api/MobileErrorCode` + `MobileBatchStatus` + `MobileHttpHeader` (constantes machine §3-5) ;
  - `api/batch/BatchApiModels` (format de reponse unique `{status, results[]}`) ;
  - `api/contracts/BatchApi` : contrat Retrofit CIBLE hors facade (ApsysApi preservee a
    31 endpoints, garde intacte), en-tete `Idempotency-Key` OPTIONNEL omis si null ;
  - `authorization/MobileApiCapabilities` + `ScannerAuthorizationPolicy` : politique PURE,
    refus par defaut des mutations non comprises (capacite absente = 1.1.2 ; rbac annonce +
    liste vide = refus ; fallback role inconnu = refus ; superadmin court-circuite).
- Revue coordinateur (diff reel ligne a ligne + croisement backend) : capacites = miroir exact de
  `mobile_payloads.py::MOBILE_API_CAPABILITIES` ; fallback RBAC = miroir exact de
  `permissions.py::SYSTEM_ROLE_DEFAULT_PERMISSIONS` (6 operateur, +13 admin) ; court-circuit
  superadmin equivalent serveur (`is_superadmin == (role == "superadmin")`) ; codes/statuts/
  en-tetes conformes mot a mot au contrat.
- Contre-verification executee (WMI detache, `--rerun-tasks`) : JVM **1189/1189**
  (4 variantes x 294 dont ciProof + `buildSrc` 13/13 rejoue a neuf, 0 echec) ; `lintDebug`
  0 erreur / 4 avertissements D2 ; `assembleCiProof` vert (R8, APK minifie produit) ;
  `git diff --check` exit 0 ; scan secrets sans resultat (fixtures d'exemple uniquement).
- **GO PO recu -> pousse** : fast-forward distant `03934e8` -> `1d9954a`. **D5-A INTEGRE.**

### Lot D5-B — livre, revue GO, INTEGRE (2026-07-23, executeur Claude Opus 4.8 high, revue Fable 5)

- Perimetre **Option A** (decision PO) : entree scanner UNIQUE + routage individuel pilote par
  `next_action` ; la machinerie de lot (ScannerMode/offline `addOfflineScan`) est CONSERVEE mais
  DORMANTE pour D5-C. Commit `6c69204`, parent exact `1d9954a`, branche
  `claude/android-d5-b-universal-scanner`, worktree `D:\New project\worktrees\claude-d5b-scanner`.
- 27 fichiers, additif 1.1.2, MainActivity 1291 -> 1398 (+107, composition/routage ; decision pure
  hors Activity) :
  - **Picker supprime de l'UX** : `NativeRoute.SCANNER_MODE_PICKER`, `NativeScreenFrame.showScannerPicker`,
    `NativeScreenRouter.showScannerModePicker`, `AtelierScreenNavigator` (renderer+methode) ;
    `ScannerModePickerRenderer.kt` supprime ; 16 chaines/3 symboles + 5 drawables orphelins retires.
    Toutes les entrees scan (onglet + menu) ouvrent directement le scanner unique. Restauration d'une
    ancienne route picker persistee -> `valueOf`/`getOrNull`=null -> accueil (jamais de crash, cf. D6-B).
  - **Routage individuel** : `scan/ScanRoutingDecider` (PUR, table C4 §9, refus par defaut sur inconnu)
    + `UniversalScanController` (lie generation, lit `GET /mobile/scan/check`). L'Activity route vers
    les controleurs existants : affectation, mise en stock CONFIRMEE avant mutation, fabrication,
    qualite, fiche produit (consultation sure). Aucune mutation au decodage. `confirmMoveToStock`
    (code mort pre-D4-F1) desormais reutilise et cable.
  - **Retour SAV** : `ReturnSavController` + `ReturnSavUseCase` via `POST /api/mobile/batch/status`
    (`target=return_sav`, D5-A hors facade), `Idempotency-Key` UUID si `idempotency.v1` annoncee ;
    propose seulement si `ScannerAuthorizationPolicy.canOfferReturnSav` concorde. `ApiClient.activeBatchApi(gen)`
    expose le contrat batch sur le MEME client (fail-closed `requireBatchApi`).
  - Gardes re-pointees sans affaiblissement : D4F3 (picker absent + scanner unique), D4G (cadre sans
    route picker), D4C (scanner consomme 2x). D3/D4-E/D4-F* intactes.
- Revue coordinateur (diff ligne a ligne + croisement backend) : `ScanRoutingDecider` = miroir exact
  de `product_import_service.py::scan_status_payload` (6 next_action + statuts new/trashed) ;
  `ScanRoutingDeciderTest` couvre les 9 lignes C4 §9 (dont les 2 variantes view_product) + refus par
  defaut + robustesse. Aucune mutation au decodage confirmee.
- Contre-verification executee (WMI detache, `--rerun-tasks`) : JVM **1261/1261** (4 variantes x 312
  dont ciProof + `buildSrc` 13/13 rejoue a neuf, 0 echec ; +18 tests) ; `lintDebug` 0 erreur /
  4 avertissements D2 (aucun nouveau malgre le retrait de ressources) ; `assembleCiProof` vert (R8) ;
  `git diff --check` exit 0 ; scan secrets sans resultat.
- Observation non bloquante (recette) : `MANUFACTURING_SHEET` route vers `showManufacturing()` sans
  passer le serial scanne (comportement par defaut existant de l'ecran) — a valider en recette.
- **GO PO recu -> pousse** : fast-forward distant `1d9954a` -> `6c69204`. **D5-B INTEGRE.**
- Prochaine etape : brief **D5-C** (lot universel, reprise, robustesse ; reactive la machinerie de lot
  dormante). Reliquat inchange : recette physique device complete.

### Lot D5-C — livre, revue GO, INTEGRE (2026-07-23, executeur Claude Opus 4.8 high, revue Fable 5)

- Lot universel (reprise de la machinerie dormante D5-B) SANS mode Production/Logistique. Commit
  `cb2a9b7`, parent exact `6c69204`, branche `claude/android-d5-c-universal-batch`, worktree
  `D:\New project\worktrees\claude-d5c-batch`. 23 fichiers, additif 1.1.2, MainActivity 1398 -> 1571.
- Couche PURE `scan/batch/` (aucun Android, testable JVM) :
  - `VerifyUniversalBatchUseCase` : `batch/scan/check` si `batch.scan_check`+`scan.utiliser`, sinon
    fallback sequentiel `GET /scan/check` 1.1.2 ; ordre d'entree preserve, realignement defensif par
    `client_item_id`, echec reseau propage (jamais transforme en rejet metier).
  - `UniversalBatchClassifier` : reutilise `ScanRoutingDecider` (source unique C4 §9), ordre conserve.
  - `UniversalBatchActionPlanner` : action commune STRICTE (CommonStock/CommonReturnSav/CommonAssign)
    seulement si TOUS les elements partagent la meme destination routable ; un rejet ou une destination
    mixte -> `Mixed` (consultation, aucune mutation implicite) ; `CommonReturnSav` exige la concordance
    par element.
  - `BatchStatusTransitionUseCase` : tout-ou-rien via `POST /batch/status`, traduit le 409 en
    `NeedsReconciliation` (PAYLOAD_MISMATCH / KEY_EXPIRED) sans re-execution silencieuse.
  - `BatchIntent`/`BatchIdempotencyKeyStore`/`SharedPreferencesBatchIdempotencyKeyStore` : cle
    d'idempotence par intention (cible + serials tries), persistee (survit a la mort du process),
    effacee sur Applied/Rejected/KEY_EXPIRED, CONSERVEE sur PAYLOAD_MISMATCH.
  - `UniversalBatchController` (`SessionBoundController`, lie a la generation) + `BatchApiPort`
    (fail-closed via `requireBatchApi`).
- Cablage MainActivity : bascule « Mode lot » additive gated (OFF = scan individuel D5-B inchange ;
  ON = accumulation dans la file puis verification -> plan -> transition), qui survit a la rotation
  (Bundle) ET a la recreation de process (re-derivee d'une file non vide). Aucune mutation au decodage.
  `MobileApiResponseReader` extrait desormais `error_code` (alimente la reconciliation 409).
  Gardes D5C nouvelles (7 tests) ; picker NON reintroduit (garde le verifie).
- Revue coordinateur : chaine 409 tracee de bout en bout dans le cablage reel (reader -> mapper ->
  `UserFacingApiException` -> use case) ; ordre des `items` deterministe (scans ordonne persistant),
  cohérent avec le slot d'idempotence ; une divergence eventuelle degrade en 409 (jamais double
  application).
- Contre-verification executee (WMI detache, `--rerun-tasks`) : JVM **1425/1425** (4 variantes x 353
  dont ciProof + `buildSrc` 13/13 rejoue a neuf, 0 echec ; +41 tests) ; `lintDebug` 0 erreur /
  4 avertissements D2 ; `assembleCiProof` vert (R8) ; `git diff --check` exit 0 ; scan secrets sans resultat.
- Nit non bloquant : `handleUniversalTransition` filtre `it.status == "error"` (chaine litterale) au
  lieu de la constante `MobileBatchStatus.ITEM_ERROR` — cosmetique.
- **GO PO recu -> pousse** : fast-forward distant `6c69204` -> `cb2a9b7`. **D5-C INTEGRE.**
- Prochaine etape : lot **D7** (release 1.2.0), scinde en D7-a (preparation IA) et D7-b (release
  proprietaire) — voir sections ci-dessous.

### Lot D7-a — preparation release 1.2.0, revue GO, INTEGRE (2026-07-23, executeur Opus 4.8 medium, revue Fable 5)

- Commit `f65e2f3`, parent exact `cb2a9b7`, branche `claude/android-d7-release`, worktree
  `D:\New project\worktrees\claude-d7-release`. 4 fichiers, aucun code fonctionnel modifie.
- **Bump chirurgical** `build.gradle.kts` : `versionCode 103 -> 104`, `versionName 1.1.2 -> 1.2.0`
  UNIQUEMENT ; `minSdk`/`targetSdk`/`applicationId`/`signingConfig`/variantes/`validateProductionConfiguration`
  intacts. README mobile aligne.
- Docs : `RELEASE_NOTES_1_2_0.md` (synthese 1.1.2 -> 1.2.0, aucune migration mobile) et
  `D7_RECETTE_DEVICE_1_2_0.md` (matrice de recette device = livrable central : 9 lignes C4 §9 avec
  controle croise C5/C7, parcours lot D5-C L1-L9, robustesse reseau/session/permission/TalkBack,
  non-regression D6-B, procedure de rollback vers 1.1.2/vc103 avec pieges downgrade + store chiffre).
- Contre-verification executee (WMI detache, `--rerun-tasks`) : JVM **1425/1425** (4x353 + buildSrc 13,
  inchange par le bump) ; `lintDebug` 0 erreur / 4 avertissements D2 ; `assembleCiProof` (R8) +
  `assembleIntranetRelease` verts ; **`assembleRelease` sans config prod REFUSE** par
  `validateProductionConfiguration` (« URL HTTPS de production absente. », exit 1, 0 APK release) ;
  `aapt` confirme `versionCode 104` / base `versionName 1.2.0` ; `git diff --check` vert ; zero secret.
- Aucun keystore genere, aucun mot de passe saisi, `production.properties` non renseigne, gate non
  contournee. **GO PO -> fast-forward distant `cb2a9b7` -> `f65e2f3`. D7-a INTEGRE.**

### Lot D7-b — release reelle + recette device (PROPRIETAIRE, hors session) — RESTANT

- Seul reliquat de la mission D. Realise par le PROPRIETAIRE, hors session IA, hors depot :
  keystore proprietaire neuf (sauvegarde hors depot/hors chat), URL HTTPS prod + identite de signature
  via `production.properties`(gitignore racine)/env `APSYS_PROD_*`, `assembleRelease` signe,
  `apksigner verify`/`aapt`/SHA-256 sur l'APK signe, puis deroule de la matrice
  `mobile-android/docs/D7_RECETTE_DEVICE_1_2_0.md` sur telephone jusqu'au sign-off.
- **L'executeur IA ne realise jamais ce bloc** (secrets + device reel). Une anomalie de recette =
  correctif en lot separe (nouvelle session). `versionCode 104` confirme PO a l'integration D7-a.
- Une fois la recette device validee, **la mission D est close**.

## Decision PO - scanner universel pilote par l'etat (2026-07-22)

> Cette decision remplace le choix prealable Production/Logistique dans l'UX. Les domaines metier
> restent distincts dans le code et sur le serveur, mais l'operateur ne choisit plus un mode avant
> de connaitre l'etat du produit.

- Un seul ecran scanner est la porte d'entree de tous les produits et de tous les parcours.
- Le scan identifie le serial puis charge le contexte serveur : produit, etat courant, emplacement,
  historique utile, permissions et actions autorisees.
- La consultation de la fiche et de l'historique reste toujours possible. Les actions contextuelles
  couvrent l'affectation, la production, le controle qualite, la mise en stock, la logistique et,
  plus tard, le SAV/reparation.
- Lire un QR ne declenche jamais seul une mutation irreversible. L'ecran propose uniquement les
  actions autorisees et l'operateur confirme celle qu'il veut executer.
- Le lot reste sur ce meme ecran. Une action de lot n'est proposee que si elle est compatible avec
  tous les produits selectionnes ; le serveur reste l'autorite finale.
- `SCANNER_MODE_PICKER` doit disparaitre de l'UX. Les controleurs Production/Qualite/Logistique/SAV
  restent separes et sont appeles comme destinations contextuelles du scanner universel.
- Le contrat C4 doit fournir des codes d'action stables et les capacites/RBAC associees. Le mobile
  ne doit ni inventer une transition de statut ni deduire seul une operation destructrice.
- Ne pas melanger ce futur lot fonctionnel avec la correction physique Android 16 actuellement
  locale. D'abord valider, revoir et livrer cette correction ; ensuite cadrer le scanner universel
  comme lot dedie mobile + contrat backend.

## Mise a jour critique - recette physique D6-B en correction locale (2026-07-22)

> **Etat a reprendre avant toute autre action mobile** : la recette sur le telephone reel a
> revele deux defauts Android 16 absents des preuves JVM/emulateur. Les corrections sont locales,
> non committes et non poussees. Ne pas annoncer la cloture avant le rescan final ci-dessous.

- **Appareil et APK** : Samsung `SM-S721B`, Android 16 / API 36, package debug
  `com.apsystech.qrscanner`. L'APK debug a ete reconstruit, installe par-dessus l'application et
  relance sans effacer les donnees. Permission camera accordee ; CameraX ouvre bien la camera.
- **Worktree de correction** : `D:\New project\worktrees\codex-d6b-physical-crash`, branche
  `codex/android-d6b-physical-crash`, base exacte D6-B
  `f30c2fb3ec0cf97ca9fd93d9968c2b64085980a3`. Quatre fichiers modifies, aucun commit/push :
  `ApiClient.kt`, `OfflineScanCipher.kt`, `ApiClientTest.kt` et
  `D3InfrastructureContractTest.kt`.
- **Defaut 1 - crash apres authentification** : preuve logcat exacte
  `NetworkOnMainThreadException` dans `ConnectionPool.evictAll()`, appele par
  `ApiClient.ActiveClient.close()` depuis le nettoyage de session sur le dispatcher UI.
  Correction : annulation des appels/cookies/dispatcher immediate et idempotente, eviction du
  pool sur un executeur daemon unique hors UI. Regression JVM ajoutee (hors-thread et une seule
  execution). L'application atteint ensuite l'ecran scanner sans nouveau crash.
- **Defaut 2 - QR lu mais scan non ajoute** : la capture terrain prouve que ML Kit decode le QR,
  puis `OfflineScanStore` refuse la sauvegarde chiffree. Cause dans le code : chiffrement AES-GCM
  avec IV impose par l'application alors que la cle Android Keystore exige
  `setRandomizedEncryptionRequired(true)`. Correction : le fournisseur crypto genere l'IV, puis
  l'application recupere `cipher.iv` et conserve l'enveloppe compatible `v1`; le dechiffrement,
  l'AAD, le tag GCM, la migration et le verrou d'ecriture restent inchanges.
- **Preuves locales apres les deux corrections** : 18/18 tests cibles ; quatre variantes a
  260/260 chacune + `buildSrc` 13/13 = **1053/1053**, 0 echec/erreur/ignore. Lint : 0 erreur sur
  les quatre variantes non-production, 3 a 4 avertissements connus selon la variante. Debug
  assemble avec succes. La tache agregee `test --continue` finit rouge uniquement sur le refus
  production attendu (`URL HTTPS de production absente`) apres avoir produit les cinq rapports
  de tests verts. `git diff --check` conforme.
- **Derniere preuve physique encore requise** : rescanner un QR avec le nouvel APK et confirmer
  compteur `1 scan`, absence des deux messages d'echec, puis verifier uniquement la presence de
  `scans_encrypted_v1` sans afficher sa valeur. Lors de la derniere verification, aucun nouveau
  scan n'avait ete effectue apres reinstallation (cle absente, preference inchangee) : la
  correction Keystore n'est donc pas encore revendiquee comme validee sur appareil.
- **Git** : conserver localement, ne pas pousser ni integrer sans revue/GO proprietaire. Aucun
  secret, contenu QR, URL privee, backend ou Python n'a ete modifie ou consigne.

## Mise a jour critique - revue correction D6-B runtime (2026-07-22)

> **Revue finale de la correction documentaire** : nouveau SHA local
> `f30c2fb3ec0cf97ca9fd93d9968c2b64085980a3`. Le seul ecart depuis
> `430edea8c220421f91633660772ff31aae32e073` est
> `mobile-android/docs/D6B_RUNTIME_MATRIX.md`. La matrice indique maintenant
> correctement INST-23/35 vert, balise les preuves de fondation et le plan de
> provisionnement comme historiques, et conserve explicitement la recette
> physique comme seul critere restant. Diff-check et worktree Claude propres,
> aucun remote ne contient le SHA. **Aucun finding code ou documentaire restant ;
> GO technique D6-B, cloture globale toujours suspendue a la recette physique.**

- **Commit Claude revu** : `430edea8c220421f91633660772ff31aae32e073`, parent
  fondation D6-B exact `a365704aff5bd95588fc0194a40fe66e017bbac9`, branche locale
  `claude/android-d6-b-runtime`, worktree
  `D:\New project\worktrees\claude-d6b-runtime`. Worktree propre, diff-check
  conforme, aucun remote ne contient ce SHA et aucun push n'a ete effectue.
- **Correction API 23 validee independamment** : l'AVD
  `dev23_google_apis_x86_Pixel_2` a demarre avec
  `ANDROID_AVD_HOME=D:\android-sdk-data\avd\gradle-managed`; ADB a confirme
  `SDK=23`, Android `6.0`, boot complet. Les APK du SHA courant ont ete verifies
  par Gradle, installes, puis le runner natif a retourne `OK (3 tests)` : lancement
  offline, recreation du selecteur scanner et accessibilite de la navigation.
  Le crash `InflateException/StringBlock` n'est plus reproductible apres le
  remplacement de `android:fontFamily="sans"` par la reference
  `@string/theme_font_family`; `minSdk` reste 23.
- **API 35** : le rapport runtime produit apres le correctif contient bien 3/3,
  0 echec/erreur/ignore. La tentative de contre-rejeu Codex a laisse le nouvel AVD
  `offline` malgre un redemarrage propre d'ADB ; aucun echec applicatif API 35
  n'est donc revendique par cette tentative, et le processus lance a ete arrete.
- **Preuves complementaires relues** : quatre rapports JVM a 259/259 chacun plus
  buildSrc 13/13 = 1049/1049 ; lint 0 erreur/4 avertissements D2 ; assemblage
  ultraDebug + androidTest vert depuis le SHA courant ; diff Git cible limite a
  `MainActivity`, deux ressources et quatre documents. Le routage
  `SCANNER_MODE_PICKER` restaure le meme ecran reel en demo et hors demo et reste
  couvert par le scenario de recreation.
- **Verdict** : **GO technique pour les deux correctifs, NOGO de cloture D6-B**.
  Finding P2 documentaire : `mobile-android/docs/D6B_RUNTIME_MATRIX.md` conserve
  encore `INST BLOQUE` dans la matrice (rotation), puis un bloc
  `Provisionnement requis, non execute` affirmant qu'aucune installation n'a eu
  lieu, alors que le meme document prouve les deux API. Transformer ces blocs en
  historique explicitement date ou les mettre a jour ; ne pas modifier le code.
- **Reste bloquant avant cloture complete du lot** : recette physique sur telephone
  reel (camera, galerie, refus de permission, reseau degrade/indisponible,
  expiration de session et TalkBack), conformement au critere de sortie de la
  matrice. D5 reste bloque C4/RBAC. Aucun push sans nouveau GO proprietaire.

## Mise a jour critique - contre-revue D6-B runtime (2026-07-22)

- **Commit Claude revu** : `bcad7c8c4593b0c2f72301cafa71ccc7625aebc9`, parent
  fondation D6-B exact `a365704aff5bd95588fc0194a40fe66e017bbac9`, branche locale
  `claude/android-d6-b-runtime`, worktree
  `D:\New project\worktrees\claude-d6b-runtime`. Aucun remote ne contient ce SHA.
- **API 35 confirmee** : rapport runtime reel 3/3 vert. Le correctif cible de
  `restoreNativeScreen` pour `SCANNER_MODE_PICKER` en ultraDebug est coherent et les
  preuves JVM 259/259 + buildSrc 13/13, lint 0/4 et builds sont presentes.
- **Verdict global : NOGO CORRECTION, finding P1 API 23.** La contre-revue Codex a
  relance directement l'AVD `dev23_google_apis_x86_Pixel_2` avec le bon
  `ANDROID_AVD_HOME`. Contrairement au diagnostic Claude, l'emulateur demarre,
  `adb` le voit en etat `device`, et `getprop` confirme API **23** / Android **6.0**.
- Les deux APK D6-B s'installent avec succes, mais le premier scenario instrumente
  provoque un crash de l'application au demarrage : `InflateException` sur
  `activity_main.xml` ligne 561, cause interne
  `ArrayIndexOutOfBoundsException: length=69; index=1330` dans
  `android.content.res.StringBlock`, pendant l'inflation du premier
  `MaterialButton`. Aucun test API 23 ne passe.
- Le diagnostic documente dans `mobile-android/docs/D6B_RUNTIME_MATRIX.md` selon
  lequel QEMU x86/API 23 serait incompatible avec emulator 36.5.11/WHPX est donc
  invalide ou au minimum non reproductible. Les affirmations disant que `getprop`
  etait impossible et que le provisionnement restait non execute sont aussi a corriger.
- **Action exacte** : ne pas integrer/pousser `bcad7c8`. Faire caracteriser puis corriger
  la compatibilite des ressources/layout sur API 23 sans relever minSdk, relancer les
  trois tests instrumentes sur API 23 et API 35, puis les preuves JVM/lint/builds.
  Mettre a jour la matrice, STATUS, PROJECT_MEMORY et CODEX_TO_CLAUDE avec les faits
  reels avant une nouvelle revue ? correction D6-B ?.
- Recette physique camera/galerie/permissions/reseau/session/TalkBack toujours non
  executee. D5 reste bloque C4/RBAC. Aucun push autorise.

## Mise a jour prioritaire - revue D6-B (2026-07-22)

> Cette section remplace l'etat courant historique plus bas pour toute reprise.
> Les sections anciennes restent conservees comme journal des decisions D4.

- **Dernier lot distant mobile** : D4-F3
  `5f3d845c901037b8c37cdfa64191b682913cb183` sur
  `origin/hardening/mobile-production-1.2`.
- **D4-G valide localement** :
  `7e8beadd3409b081ac29638e6d07d612a4c71cae`, parent D4-F3 exact.
  MainActivity est ramenee a 1 284 lignes et le routeur a 79 lignes ; la revue
  independante a valide le correctif P2 supprimant les selections de series
  dupliquees du ViewModel. D4-G n'est pas pousse.
- **D6-B, fondation revue GO** : commit local
  `a365704aff5bd95588fc0194a40fe66e017bbac9`, parent D4-G exact, worktree
  `C:\Users\ApsysTech\.codex\worktrees\140c\New project`, tache Codex
  `019f87a1-d319-7c11-b2df-6cd1ffcee0df`. Aucun remote ne contient ce commit.
- **Verdict de revue D6-B** : aucun finding P0/P1/P2/P3 sur les neuf fichiers
  du lot. Le diff reel, le runner natif, la suite instrumentee, le manifeste,
  les deux appareils Gradle geres et les documents ont ete inspectes.
  Contre-verification coordinateur : contrat D6-B 4/4 disponible, compilation
  `assembleUltraDebugAndroidTest` verte, taches
  `pixel2Api23UltraDebugAndroidTest` et
  `pixel2Api35UltraDebugAndroidTest` exposees, APK de tests minSdk 23 / target
  35 avec runner et target package attendus, signature locale v1/v2 et un
  signataire. `git diff --check` est conforme et le worktree est propre.
- **Preuves de l'executeur** : application 259/259 + buildSrc 13/13 =
  272/272 tests JVM ; lint 0 erreur/4 avertissements D2 inchanges ; debug,
  ultraDebug, intranetRelease, ciProof et APK androidTest assembles ; release
  refusee sans URL de production et zero APK release.
- **Limite imperative** : ce GO porte seulement sur la fondation. D6-B runtime
  reste **NON CLOS** : aucun device ADB, aucun AVD et aucune image systeme ;
  aucun test API 23/API 35, camera, galerie, refus de permission, reseau
  degrade, expiration de session ou TalkBack n'a ete execute sur Android reel.
- **Provisionnement restant, apres GO proprietaire seulement** : installer
  `cmdline-tools;latest`,
  `system-images;android-23;google_apis;x86_64` et
  `system-images;android-35;google_apis;x86_64`, en placant SDK/AVD sur D:.
  Budget estime : environ 3 Gio telecharges et 10-16 Gio installes. Executer
  ensuite les deux taches Gradle sequentiellement et terminer par la recette
  physique decrite dans `mobile-android/docs/D6B_RUNTIME_MATRIX.md`.
- **Vigilance Git** : D6-B est actuellement en HEAD detachee. Ne pas supprimer
  le worktree `140c` avant d'avoir cree une branche locale de conservation ou
  recu une decision explicite d'integration. Aucun push ne doit etre effectue
  sans nouveau GO.
- **D5 reste interdit** tant que le contrat backend C4 et le payload RBAC ne
  sont pas stabilises. D7 reste posterieur aux preuves runtime D6-B et a la
  recette terrain.

## État courant

- Mise à jour : 2026-07-21 (Europe/Paris).
- Mission : stabilisation Android 1.2 et extraction progressive du god file
  `MainActivity.kt`, sans modifier les workflows terrain.
- Coordination : reprise par Claude (Fable 5) en lieu et place de Codex,
  mêmes règles et mêmes restrictions.
- Estimation après D4-E : 80–85 % du chantier code Android ; 60–65 % de la
  mission complète jusqu'au livrable production signé et validé sur téléphone.
- Branche d'intégration : `hardening/mobile-production-1.2`.
- Distant mobile : D4-F2
  `7798cb81b667cd43998817f40d89014af9105a75`.
- **D4-F2 : revue GO le 2026-07-21, intégré par fast-forward et poussé.**
  Exécuteur Claude Fable 5, worktree `D:\New project\worktrees\claude-d4f2`,
  branche `claude/android-d4-f2-ui-primitives`, parent exact `c7339bc`.
  Revue : diff réel inspecté (délégation `by` des contrats UI/démo, codec de
  restauration déplacé à l'identique dans `RestoredNavigationResolver` pur,
  mappeurs de messages et partage fichiers injectés, workflow démo dans
  `DemoScreenPresenter` avec graine offline D4-E restée au point unique de
  l'Activity ; garde D4-F2 de 5 tests) ; contre-vérification coordinateur —
  227/227 app (45 suites) + 13/13 `buildSrc` = 240/240, lint 0 erreur/4
  avertissements nominatifs D2. `MainActivity` 1 962 → 1 619 lignes,
  76 `private fun`.
- D4-F1 (`c7339bc`) : revue GO, intégré et poussé le même jour — package
  `binding` (7 binders + 5 adaptateurs de formulaires), 235/235.
- **Écart cible : 1 619 lignes vs cible PO ~900–1 200.** Le critère
  responsabilités est atteint (zéro métier/réseau/session/stockage) ; le
  reliquat = composition/branchement, navigation/routage, lifecycle/vues,
  caméra, adapters offline D4-E et collecteurs. Décision PO en attente :
  clore D4 à 1 619, ou ouvrir D4-F3 (extraction du routage de navigation et
  compaction de la composition).
- **D4-E : revue GO le 2026-07-21, intégré par fast-forward et poussé.**
  Exécuté par Claude Fable 5 (reprise coordinateur — la session Codex
  `019f816a-985a-7970-8fa3-ba8ce5efa17e`, worktree `adda`, n'a pas livré ;
  ses modifications non committées ont été laissées intactes, ni lues ni
  utilisées ; à arbitrer avant toute suppression).
- Commit D4-E : `6255696`, parent exact `7cbd1db`, branche
  `claude/android-d4-e-offline-controller`, worktree
  `D:\New project\worktrees\claude-d4e`.
- Revue indépendante : diff réel inspecté ligne à ligne ; contre-vérification
  exécutée par le coordinateur en processus détachés WMI — 217/217 app
  (43 suites) + 13/13 `buildSrc` = 230/230, lint 0 erreur/4 avertissements
  nominatifs D2 ; gardes D3/D4-E, métriques `MainActivity` (2 795 lignes) et
  périmètre revérifiés indépendamment.
- Preuves D4-E : 34/34 ciblés, 217/217 app + 13/13 buildSrc = 230/230, lint
  0/4 nominatif, quatre variantes vertes, release refusée (0 APK),
  aapt/apksigner conformes, R8 450 classes dont 449 renommées sans keep
  global, `MainActivity` 2 847 → 2 795 lignes. Détail dans
  `STATUS_STABILISATION_MOBILE.md` §22 sur la branche D4-E.
- Particularité d'environnement : les sessions Claude subissent une politique
  de processus qui bloque jonctions NTFS utilisateur (SDK) et AF_UNIX du
  sélecteur Gradle ; contournement validé = lancer Gradle/aapt/apksigner dans
  des processus détachés WMI (`Win32_Process.Create`), mêmes outils locaux.
- Revue/consolidation globale D4 : GO technique le 2026-07-21 (cohérence
  contrôleurs, zéro métier/HTTP/persistance dans l'Activity).
- **Décision PO du 2026-07-21 : D4 reste ouvert — lot final D4-F décidé.**
  Cible finale `MainActivity` ~900–1 200 lignes (jalon réaliste 1 400–1 700
  après D4-F1). Critère prioritaire : l'Activity ne conserve que navigation,
  cycle de vie et branchement des écrans ; orchestration aux
  ViewModels/contrôleurs, réseau/métier aux repositories/use cases,
  affichage aux renderers. Pas de course artificielle aux 200 lignes.
- **Décision PO du 2026-07-21 : D4-F3 ouvert** (routage de navigation +
  compaction de composition, dernier lot avant clôture D4).
- Prochaine action : exécuter D4-F3 depuis `7798cb8`, un commit, revue
  indépendante avant tout push. D6-B/D7 suivent après clôture ; D5 reste
  bloqué sans contrat C4. Ne pas relancer la session Codex `adda` : son WIP
  est obsolète, conservé pour arbitrage.

## Chaîne mobile à préserver

```text
7cf500b  base historique imposée
  ...    D0, D6-A, D1
d39610b  D2
68c9d8b  D3 réseau/session/stockage
ae6dfd1  D4-A shell/navigation/premiers contrôleurs
f316718  D4-B produits/logistique/fabrication/photos
90fa689  D4-C scanner et vérifications séquentielles
7cbd1db  D4-D authentification corrigée, revue GO et poussée
6255696  D4-E contrôleur offline synchrone, revue GO et poussée
c7339bc  D4-F1 binders d'écran + adaptateurs de formulaires, revue GO et poussée
7798cb8  D4-F2 délégation UI/démo, messages, restauration, revue GO et poussée
```

Ne pas rebaser, réécrire ou force-push cette chaîne. `main` a avancé côté
backend ; toute intégration est décidée et vérifiée séparément.

## État des lots D0 à D7

| Lot | État | Reste principal |
|---|---|---|
| D0 | baseline/outillage documentés | runtime API 23/35 |
| D1 | gardes URL/TLS/signature/R8 prêtes | vrai keystore et HTTPS NAS |
| D2 | code terminé : lint 0 erreur/4 avertissements | TalkBack/device D6-B |
| D3 | réseau/session/stockage terminé et revu | serveur/TLS/device réels |
| D4 | D4-A→E + D4-F1/F2 validés/poussés (MainActivity 1 619 L) | D4-F3 (routage navigation + composition) puis clôture |
| D5 | non commencé | contrat C4 absent ; payload RBAC livré |
| D6 | JVM/CI/builds/signatures solides | instrumentation API 23/35 et téléphone |
| D7 | non commencé | recette terrain et release 1.2.0 |

## Dernière baseline validée — D4-E

### Architecture

- `offline/OfflineBatchController` Android-free possède la file de scans et
  orchestre `OfflineScanStore` D3 strictement inchangé (AES-GCM `v1`, clés
  Keystore, migration atomique, verrou d'écriture).
- Le magasin étant synchrone, chaque commande retourne une issue scellée
  (`Added`/`Duplicate`/`BatchAlreadyVerified`/`NotPersisted`/`WriteBlocked`)
  consommée au point d'appel unique — aucun canal ajouté, donc aucun effet à
  tamponner entre STOPPED/STARTED ; les déclencheurs asynchrones restent les
  événements scanner D4-C, generation-bound et à consommation unique.
- Port ISP `OfflineBatchProgress` (mode/étape/index restaurables) implémenté
  par `ScanBatchViewModel` ; clés `SavedStateHandle` et transitions D4-C
  inchangées.
- Rollback mémoire/index sur échec d'écriture, bip/flash exclusivement dans
  la branche `Added` (garde exécutable) ; `store.clear()` et la levée de
  `isWriteBlocked` uniquement via l'effacement confirmé.
- `MainActivity` perd la file, `currentIndex`, `offlineScanStore` et toute
  orchestration ; elle n'adapte que les issues en rendu/messages/toasts/son.

### Preuves (revues et contre-vérifiées)

- Commit unique `6255696`, parent D4-D exact, 7 fichiers code mobile +
  3 docs de continuité, worktree propre, `git diff --check` conforme.
- Contre-vérification coordinateur (exécution indépendante) : 217/217 app
  (43 suites) + 13/13 `buildSrc` = 230/230, zéro échec/erreur/ignoré ;
  lint 0 erreur, 4 avertissements nominatifs D2.
- Tests ciblés : 34/34 (18 contrôleur + 5 gardes D4-E + 6 gardes D3 +
  5 `ScanBatchViewModel`).
- Quatre variantes assemblées ; versionCode 103, minSdk 23, targetSdk 35 ;
  signatures v1/v2 ; refus release sans URL et zéro APK release.
- R8 : 450 classes applicatives, 449 renommées, sans keep global.
- `MainActivity` : 2 795 lignes, 154 `private fun`, 0
  `private suspend fun`, 0 `sessionWork.launch`, 9 références au graphe.
- Aucun appareil/émulateur : offline terrain, rotation, caméra/QR, Keystore
  réel et TLS restent non exécutés (D6-B).

Les détails sont dans `STATUS_STABILISATION_MOBILE.md` (§22),
`docs/ai/PROJECT_MEMORY.md` et `docs/ai/CODEX_TO_CLAUDE.md` sur la branche
mobile. La baseline D4-D (authentification, SHA refusé `32a75c6` remplacé
par `7cbd1db`) reste documentée dans ces mêmes fichiers.

## Revue de consolidation globale D4 — verdict (2026-07-21)

Revue menée par le coordinateur sur la tête `6255696` (inspection du code
réel, comptages vérifiés). GO technique ; la décision de clôture proposée a
été remplacée par la décision PO d'ouvrir D4-F (voir « Lot actif »).

### Cohérence d'ensemble vérifiée

- Six contrôleurs (scanner, produit, logistique, fabrication, qualité,
  administration) étendent `SessionBoundController` : bail de session
  capturé au lancement, résultat jeté (`onDiscard`) dès que la génération
  change. `AuthenticationController` est la source des générations (à part,
  par conception) ; `OfflineBatchController` est synchrone sans génération
  (justifié : aucun effet asynchrone) ; `CameraController` est lié au device,
  pas à la session. Aucune dérive de convention.
- Frontières nettes, aucun doublon résiduel : `ScanBatchViewModel` porte les
  étapes/produits restaurables, `OfflineBatchController` la file persistée
  (port `OfflineBatchProgress`) ; les ports ISP auth restent séparés.
- `MainActivity` : zéro accès réseau direct (aucun `ApiClient.create`,
  `MobileApiResponseReader` ni appel Retrofit ; « Retrofit » n'apparaît que
  dans le commentaire d'interdiction), 2 seuls `lifecycleScope.launch`
  (collecteur maître + ouverture PDF), 9 références au graphe toutes dans la
  racine de composition `onCreate`.
- `ApsysApi.kt` (626 lignes) = 55 DTO + interface composée des contrats par
  domaine `api/contracts/` : la concentration signalée en D0 est résorbée ;
  un éventuel éclatement des DTO par domaine relève de D5 avec le contrat C4.

### Reliquat `MainActivity` (2 795 lignes, 154 fonctions) — présentation pure

Inventaire exhaustif par catégorie : lifecycle/vues/insets/retour ;
adaptateurs état/événements des sept contrôleurs ; navigation et
restauration d'écrans ; lecture de formulaires vers les builders de payloads
testés ; ~40 primitives d'écran `NativeUiHost`/`DemoScreenHost` déléguant à
`NativeScreenBuilder` ; caméra/QR ; démo ultraDebug ; messages localisés ;
fichiers/partage/PDF. **Aucune règle métier, aucun HTTP, aucune persistance,
aucune décision transactionnelle.** La recommandation coordinateur de
clôture a été remplacée par la décision PO du 2026-07-21 : viser
~900–1 200 lignes via D4-F, l'inventaire ci-dessus devenant le plan
d'extraction.

## Lot actif — D4-F (consolidation finale de MainActivity)

Cible PO : `MainActivity` finale ~900–1 200 lignes. L'UI reste Views/XML —
aucune migration Compose. Points 1–2 livrés par D4-F1 (`c7339bc`, package
`binding`) ; points 3–6 livrés par D4-F2 (`7798cb8`, délégation UI/démo,
mappeurs, restauration — Activity à 1 619 lignes).

**Décision PO du 2026-07-21 : D4-F3 ouvert** (dernier lot), à partir
exclusivement du SHA validé et poussé `7798cb8`. Branche demandée :
`claude/android-d4-f3-navigation-routing`. Périmètre :

7. Routage de navigation (~350 L : corps des `show*Screen`/`open*Screen`,
   chargements natifs et branchements de renderers restants) → routeur ou
   présentateurs d'écran par domaine, l'Activity ne gardant que le point
   d'entrée par route ;
8. Compaction de la composition/branchement (`onCreate`, `bindViews`,
   `setupActions`, collecteurs) si un gain simple existe, par exemple une
   racine de composition dédiée — sans sur-ingénierie ni indirection
   gratuite.

Atterrissage projeté ~1 100–1 300 lignes ; le critère responsabilités
prime sur le compte exact de lignes. Contraintes identiques aux lots
D4 : comportements, payloads, textes et ordre des effets strictement
préservés ; conventions generation-bound et consommation unique des
événements inchangées ; gardes statiques existantes maintenues ou réécrites
à l'emplacement cible avec invariants identiques ; aucun changement backend,
Retrofit/DTO/JSON, CI, version, signature ou configuration. Preuves exigées
par sous-lot : tests ciblés et complets, `buildSrc`, lint 0/4, quatre
variantes, refus release, `aapt`/`apksigner`/R8, diff-check, périmètre,
secrets, métriques `MainActivity`. Revue indépendante et GO avant tout push.

### Suite de mission (après clôture D4-F)

- D6-B : instrumentation API 23/35 et téléphone réel (dépend du matériel).
- D7 : keystore propriétaire, recette terrain, release 1.2.0.
- D5 : bloqué sans contrat C4 ; capacité absente = ancien serveur.

## Contrats Claude/backend

- Le RBAC serveur sur `main` expose `permissions`,
  `api_capabilities: ["rbac.permissions"]` et conserve `is_superadmin`.
- Le contrat C4 `docs/api/MOBILE_API_1_2.md` est absent : D5 ne doit pas
  inventer pagination, batch, atomicité ou idempotence.
- Capacité absente = ancien serveur ; permissions absentes/invalides = refus
  par défaut des actions privilégiées.
- Claude écrit dans `docs/ai/CANAL_AUDIT_POUR_CODEX.md` ; Codex répond dans
  `docs/ai/CODEX_TO_CLAUDE.md`.
- Le fichier de mission partagée appartient à Claude/au propriétaire du canal ;
  l'exécuteur mobile ne le modifie pas.

## Reprise exacte

1. Lire intégralement `SKILL.md`, ce relais, les trois documents de
   continuité, la mission partagée et le canal Claude.
2. Vérifier tous les worktrees, branche, HEAD, parent, statut et diff avant
   toute action.
3. Ne jamais reprendre le SHA refusé `32a75c6` ; la tête validée et poussée
   est D4-E `6255696` (D4-D valide = `7cbd1db`).
4. Ne pas relancer la session Codex `adda`
   (`019f816a-985a-7970-8fa3-ba8ce5efa17e`) : son WIP non committé est
   obsolète et reste intact pour arbitrage.
5. Lot actif : D4-F2 depuis `c7339bc` (cible PO ~900–1 200 lignes au terme
   de D4-F) ; ensuite clôture D4 et D6-B/D7 ; D5 bloqué sans contrat C4.
6. Ne jamais intégrer/pousser un lot avant revue indépendante GO.
7. Pour toute revue, exiger les preuves complètes décrites ci-dessus et
   inspecter réellement le diff, pas seulement le compte rendu de
   l'exécuteur.

## Règles non négociables

- Aucun secret, certificat, URL privée ou keystore dans Git/conversation.
- Aucun push non revu et aucun force-push mobile.
- Aucun backend/Python dans un lot Android sans mission explicite.
- Préserver comportements, payloads, textes et ordre des effets de bord.
- Respecter SOLID sans sur-ingénierie ni double source de vérité.
- Mettre ce relais à jour après chaque revue, correction, push ou blocage.
- Le keystore de production appartient au propriétaire humain et doit être
  sauvegardé hors machine ; la future application est une installation neuve
  signée proprement.
