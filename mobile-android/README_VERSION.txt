Innled QR Mobile v0.9.41 - SOLID lot 11 formats date mobile

Date : 2026-07-01

Objectif :
- Continuer la revision SOLID de l'APK par un lot court et reversible.
- Sortir les formats de date/heure hors de `MainActivity.kt`.
- Conserver strictement les comportements de v0.9.40 : scan production, scan logistique, QR opaque `/p/<token>`, valeur brute, anti-doublon 1600 ms, persistance locale, modeles scan et modeles UI isoles.
- Garder les memes patterns pour les exports, les dates fabrication et les noms de fichiers.

Version Android :
- versionName 0.9.41
- versionCode 51

Changements Kotlin :
- `format/MobileDateFormatter.kt` : nouveau formatter centralise pour `timestampForCsv`, `todayForProduct` et `fileTimestamp`.
- `MainActivity.kt` : remplace ses helpers date locaux par `MobileDateFormatter`.
- Les imports directs `SimpleDateFormat`, `Date` et `Locale` sortent de l'activite.

Builds recommandes :
- Intranet : `./scripts/build-clean-apk.ps1 -Variant intranetRelease -Offline`
- Ultra debug autonome : `./scripts/build-clean-apk.ps1 -Variant ultraDebug -Offline`
- Tous : `./scripts/build-clean-apk.ps1 -Variant all -Offline`

Validations executees pour ce lot :
- `:app:compileIntranetReleaseKotlin` : OK en mode memoire reduite apres correction import `Locale`
- `:app:assembleIntranetRelease` : OK en mode memoire reduite
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 51, versionName 0.9.41
- `apksigner verify` : OK, signature v1/v2

Notes :
- Ce lot ne change aucun contrat backend et n'ajoute aucune migration.
- Tests unitaires toujours non ajoutes : JUnit n'est pas declare ni disponible dans le cache Gradle offline actuel.
- Prochain lot SOLID recommande : extraire un service de workflow de lot production/logistique ou preparer les tests JVM des modules `scan`, `demo`, `api`, `storage`, `ui` et `format`.
