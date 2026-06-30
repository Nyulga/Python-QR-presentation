Innled QR Mobile v0.9.39 - SOLID lot 9 modeles scan locaux

Date : 2026-07-01

Objectif :
- Continuer la revision SOLID de l'APK par un lot court et reversible.
- Sortir les modeles locaux de scan hors de `MainActivity.kt`.
- Conserver strictement les comportements de v0.9.38 : scan production, scan logistique, QR opaque `/p/<token>`, valeur brute, anti-doublon 1600 ms, persistance locale des scans et preferences isolees.
- Garder dans `MainActivity.kt` uniquement les modeles d'editeurs qui dependent encore de widgets Android.

Version Android :
- versionName 0.9.39
- versionCode 49

Changements Kotlin :
- `scan/ScanModels.kt` : nouveau fichier pour `OfflineScan`, `BatchStage` et `ScannerMode`.
- `MainActivity.kt` : retire ces modeles locaux et les importe depuis le module `scan`.
- `demo/OfflineDemoData.kt`, `demo/OfflineDemoBatchWorkflow.kt` et `storage/OfflineScanStore.kt` : imports ajustes vers les modeles de scan.
- Les data classes d'editeurs UI restent dans `MainActivity.kt` car elles referencent `EditText`, `Spinner` et `CheckBox`.

Builds recommandes :
- Intranet : `./scripts/build-clean-apk.ps1 -Variant intranetRelease -Offline`
- Ultra debug autonome : `./scripts/build-clean-apk.ps1 -Variant ultraDebug -Offline`
- Tous : `./scripts/build-clean-apk.ps1 -Variant all -Offline`

Validations executees pour ce lot :
- `:app:compileIntranetReleaseKotlin` : OK
- `:app:assembleIntranetRelease` : OK
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 49, versionName 0.9.39
- `apksigner verify` : OK, signature v1/v2

Notes :
- Ce lot ne change aucun contrat backend et n'ajoute aucune migration.
- Tests unitaires toujours non ajoutes : JUnit n'est pas declare ni disponible dans le cache Gradle offline actuel.
- Prochain lot SOLID recommande : extraire un service de workflow de lot production/logistique ou preparer les tests JVM des modules `scan`, `demo`, `api` et `storage`.
