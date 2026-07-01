Innled QR Mobile v0.9.40 - SOLID lot 10 modeles UI editeurs

Date : 2026-07-01

Objectif :
- Continuer la revision SOLID de l'APK par un lot court et reversible.
- Sortir les modeles d'ecran Android restants hors de `MainActivity.kt`.
- Conserver strictement les comportements de v0.9.39 : scan production, scan logistique, QR opaque `/p/<token>`, valeur brute, anti-doublon 1600 ms, persistance locale et modeles scan isoles.
- Garder les modeles d'editeurs dans un module UI, car ils referencent encore `EditText`, `Spinner` et `CheckBox`.

Version Android :
- versionName 0.9.40
- versionCode 50

Changements Kotlin :
- `ui/EditorModels.kt` : nouveau fichier pour `HomeStatItem`, `QualityEditor`, `QualityCheckEditor`, `ProductAssignmentEditor`, `ManufacturingFinishEditor`, `ManufacturingStockEditor`, `SystemFieldEditor` et `CustomFieldEditor`.
- `MainActivity.kt` : retire les data classes UI de fin de fichier et les importe depuis le module `ui`.
- Aucun workflow ni rendu n'est modifie ; les objets gardent les memes champs.

Builds recommandes :
- Intranet : `./scripts/build-clean-apk.ps1 -Variant intranetRelease -Offline`
- Ultra debug autonome : `./scripts/build-clean-apk.ps1 -Variant ultraDebug -Offline`
- Tous : `./scripts/build-clean-apk.ps1 -Variant all -Offline`

Validations executees pour ce lot :
- `:app:compileIntranetReleaseKotlin` : OK apres relance avec timeout plus large
- `:app:assembleIntranetRelease` : OK
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 50, versionName 0.9.40
- `apksigner verify` : OK, signature v1/v2

Notes :
- Ce lot ne change aucun contrat backend et n'ajoute aucune migration.
- Tests unitaires toujours non ajoutes : JUnit n'est pas declare ni disponible dans le cache Gradle offline actuel.
- Prochain lot SOLID recommande : extraire un service de workflow de lot production/logistique ou preparer les tests JVM des modules `scan`, `demo`, `api`, `storage` et `ui`.
