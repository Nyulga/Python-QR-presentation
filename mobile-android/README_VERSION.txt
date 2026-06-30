Innled QR Mobile v0.9.34 - SOLID lot 4 donnees ultra-debug

Date : 2026-07-01

Objectif :
- Continuer la revision SOLID de l'APK par un lot court et reversible.
- Sortir les fixtures du mode ultra-debug hors de `MainActivity.kt`.
- Conserver strictement les comportements de v0.9.33 : scan production, scan logistique, QR opaque `/p/<token>`, valeur brute et anti-doublon 1600 ms.
- Garder `MainActivity.kt` responsable du rendu et de la navigation demo, mais plus de la fabrication des donnees simulees.

Version Android :
- versionName 0.9.34
- versionCode 44

Changements Kotlin :
- `demo/OfflineDemoData.kt` : nouveau fournisseur de donnees ultra-debug.
- `OfflineDemoData` : centralise clients demo, produits demo, dashboard demo et lots de scans precharges.
- `MainActivity.kt` : utilise `OfflineDemoData` pour les donnees de demo et garde uniquement les ecrans natifs.
- `scan/*` : comportements conserves.

Builds recommandes :
- Intranet : `./scripts/build-clean-apk.ps1 -Variant intranetRelease -Offline`
- Ultra debug autonome : `./scripts/build-clean-apk.ps1 -Variant ultraDebug -Offline`
- Tous : `./scripts/build-clean-apk.ps1 -Variant all -Offline`

Validations executees pour ce lot :
- `:app:compileIntranetReleaseKotlin` : OK
- `:app:assembleIntranetRelease` : OK
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 44, versionName 0.9.34
- `apksigner verify` : OK, signature v1/v2

Notes :
- Ce lot ne change aucun contrat backend et n'ajoute aucune migration.
- Tests unitaires toujours non ajoutes : JUnit n'est pas declare ni disponible dans le cache Gradle offline actuel.
- Prochain lot SOLID recommande : extraire les actions demo de verification lot, ou preparer les tests JVM du module `scan` et `demo`.