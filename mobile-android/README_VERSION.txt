Innled QR Mobile v0.9.37 - SOLID lot 7 preferences session et zoom

Date : 2026-07-01

Objectif :
- Continuer la revision SOLID de l'APK par un lot court et reversible.
- Sortir les cles SharedPreferences de session locale et zoom hors de `MainActivity.kt`.
- Conserver strictement les comportements de v0.9.36 : scan production, scan logistique, QR opaque `/p/<token>`, valeur brute, anti-doublon 1600 ms, donnees demo locales et lecture API isolee.
- Garder `MainActivity.kt` responsable de l'orchestration UI/terrain, pas des cles persistantes de configuration mobile.

Version Android :
- versionName 0.9.37
- versionCode 47

Changements Kotlin :
- `storage/MobilePreferences.kt` : nouveau wrapper des preferences locales session/zoom.
- `MobilePreferences.scannerZoomRatio` et `saveScannerZoomRatio` : centralisent la preference de zoom camera.
- `MobilePreferences.loginSiteUrl`, `loginUsername`, `clearSiteUrl` et `saveLoginIdentity` : centralisent URL/identifiant de login local.
- `MainActivity.kt` : garde `SharedPreferences` uniquement pour la liste de scans hors ligne, qui sera extraite dans un lot separe.

Builds recommandes :
- Intranet : `./scripts/build-clean-apk.ps1 -Variant intranetRelease -Offline`
- Ultra debug autonome : `./scripts/build-clean-apk.ps1 -Variant ultraDebug -Offline`
- Tous : `./scripts/build-clean-apk.ps1 -Variant all -Offline`

Validations executees pour ce lot :
- `:app:compileIntranetReleaseKotlin` : OK
- `:app:assembleIntranetRelease` : OK
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 47, versionName 0.9.37
- `apksigner verify` : OK, signature v1/v2

Notes :
- Ce lot ne change aucun contrat backend et n'ajoute aucune migration.
- Tests unitaires toujours non ajoutes : JUnit n'est pas declare ni disponible dans le cache Gradle offline actuel.
- Prochain lot SOLID recommande : extraire la persistance des scans hors ligne ou preparer les tests JVM des modules `scan`, `demo`, `api` et `storage`.
