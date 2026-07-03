Innled QR Mobile v0.9.57 - Contrat References / cascade (M20)

Date : 2026-07-03

Objectif :
- Lot M20 : integrer le 3e niveau catalogue Reference (Famille -> Sous-ensemble -> Reference).
- Consommer le contrat mobile References expose par le backend (main, v2.40.0) : session
  `references`/`reference_tree`, `scan/check` `reference_id`/`reference_code`/`reference_designation`,
  `product/save` `reference_id` (facultatif). Point c (reference obligatoire) differe par le PO.

Version Android :
- versionName 0.9.57
- versionCode 67

Changements Kotlin :
- `ApsysApi.kt` : nouveau `MobileReferenceDto` ; `references`/`reference_tree` sur SessionResponse
  et MobileDashboardResponse ; `reference_id`/`reference_code`/`reference_designation` sur
  ScanCheckResponse et ProductDto ; `reference_id` facultatif sur SaveProductRequest.
- `product/ProductAssignmentPayloadBuilder.kt` : parametre `referenceId` (facultatif) transmis au payload.
- `MainActivity.kt` (renderProductEditor) : cascade Reference — spinner Reference alimente depuis
  `reference_tree[sous_ensemble_id]`, designation en lecture seule, repopulee au changement de
  sous-ensemble, pre-selection de la reference courante du produit. `reference_id` envoye au save.
- `MainActivity.kt` (handleScanWorkflow) : affichage de la reference (code + designation) sur le scan.

Regles respectees :
- L'operateur ne cree jamais de reference ; designation en lecture seule.
- `reference_id` facultatif : si aucune reference choisie -> null -> le serveur conserve l'ancienne
  (backward-safe, point c differe). Pas de gestion d'erreur 400/409.
- Degradation propre : si le backend ne renvoie pas de references (ancien serveur), la cascade reste
  vide et le flux 2 niveaux fonctionne comme avant. Aucune regression.

Filet de tests (M21, JVM, offline) :
- `product/ProductAssignmentPayloadBuilderTest.kt` : + `reference_id` fourni / null par defaut.
- Total suite : 29 tests, `:app:testDebugUnitTest` BUILD SUCCESSFUL.

Validations executees pour ce lot :
- `:app:testDebugUnitTest` : OK (29 tests verts).
- `:app:assembleIntranetRelease` + `:app:assembleUltraDebug` : OK.
- `aapt dump badging` intranet : package `com.apsystech.qrscanner`, versionCode 67, versionName 0.9.57.
- `aapt dump badging` ultra-debug : package `com.apsystech.qrscanner.ultradebug`, versionCode 67, versionName 0.9.57-ultra-debug.
- `apksigner verify --verbose` : OK v1 + v2 sur les deux APK, 1 signataire.

Notes :
- Contrat backend cible : `main` v2.40.0 (branche `feat/mobile-references-contract` mergee).
- Verification bout-en-bout sur device recommandee une fois le backend References deploye.

Pack de recette terrain :
- Manifest : `docs/ai/PACK_APK_RECETTE_TERRAIN_2026-07-01.md`.
- Intranet : `app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- Ultra debug : `app/build/outputs/apk/ultraDebug/app-ultraDebug.apk`.
- SHA256 intranet : `95CE3EA60EACDF3B51738C9EBE7AEABD9890771DDB8DA5995C286CA6ECB987E6`.
- SHA256 ultra-debug : `E88CE0E67CC3E3DE2FD4D3AC1C988B909DCE126D5B39F45FCE28F6B560C34C1A`.
