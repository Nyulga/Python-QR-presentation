Innled QR Mobile v0.9.38 - SOLID lot 8 persistance scans hors ligne

Date : 2026-07-01

Objectif :
- Continuer la revision SOLID de l'APK par un lot court et reversible.
- Sortir la persistance JSON des scans hors ligne hors de `MainActivity.kt`.
- Conserver strictement les comportements de v0.9.37 : scan production, scan logistique, QR opaque `/p/<token>`, valeur brute, anti-doublon 1600 ms, donnees demo locales, preferences session/zoom isolees.
- Garder `MainActivity.kt` responsable de l'etat UI/terrain, pas du format JSON local des scans.

Version Android :
- versionName 0.9.38
- versionCode 48

Changements Kotlin :
- `storage/OfflineScanStore.kt` : nouveau store de persistance des scans hors ligne.
- `OfflineScanStore.load` : lit le JSON existant et conserve la deduplication par numero de serie.
- `OfflineScanStore.save` : ecrit le meme format JSON dans la preference `scans`.
- `MainActivity.kt` : delegue `loadScans` et `saveScans`, et ne depend plus de `TypeToken`.

Builds recommandes :
- Intranet : `./scripts/build-clean-apk.ps1 -Variant intranetRelease -Offline`
- Ultra debug autonome : `./scripts/build-clean-apk.ps1 -Variant ultraDebug -Offline`
- Tous : `./scripts/build-clean-apk.ps1 -Variant all -Offline`

Validations executees pour ce lot :
- `:app:compileIntranetReleaseKotlin` : OK
- `:app:assembleIntranetRelease` : OK
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 48, versionName 0.9.38
- `apksigner verify` : OK, signature v1/v2

Notes :
- Ce lot ne change aucun contrat backend et n'ajoute aucune migration.
- Tests unitaires toujours non ajoutes : JUnit n'est pas declare ni disponible dans le cache Gradle offline actuel.
- Prochain lot SOLID recommande : extraire les DTO locaux restants de `MainActivity.kt` ou preparer les tests JVM des modules `scan`, `demo`, `api` et `storage`.
