Innled QR Mobile v0.9.32 - SOLID lot 2 resolution token QR

Date : 2026-06-30

Objectif :
- Continuer la revision SOLID de l'APK par un lot court et reversible.
- Sortir la coordination de resolution `/p/<token>` hors de `MainActivity.kt`.
- Conserver strictement les comportements de v0.9.31 : `?sn=<serial>`, `/p/<token>` via API mobile authentifiee, et valeur brute traitee comme numero de serie.
- Garder `MainActivity.kt` responsable de l'interface et de l'injection de l'appel API, pas de la logique de resolution du scan.

Version Android :
- versionName 0.9.32
- versionCode 42

Changements Kotlin :
- `scan/ScanTokenResolver.kt` : nouveau service applicatif de scan.
- `ScanTokenResolver` : combine `ScanInputResolver` et la resolution de token injectee par fonction suspendue.
- `ScanSerialResolution` : deplace dans le module `scan` pour ne plus etre defini dans `MainActivity.kt`.
- `MainActivity.kt` : fournit seulement l'appel `api().resolveToken(...)` et delegue le reste au resolver.
- `ScanInputResolver.kt` : conserve le parsing pur Kotlin/JVM, sans dependance Android UI.

Builds recommandes :
- Intranet : `./scripts/build-clean-apk.ps1 -Variant intranetRelease -Offline`
- Ultra debug autonome : `./scripts/build-clean-apk.ps1 -Variant ultraDebug -Offline`
- Tous : `./scripts/build-clean-apk.ps1 -Variant all -Offline`

Validations executees pour ce lot :
- `:app:compileIntranetReleaseKotlin` : OK
- `:app:assembleIntranetRelease` : OK apres relance avec timeout plus large
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 42, versionName 0.9.32
- `apksigner verify` : OK, signature v1/v2

Notes :
- Le token QR est sensible a la casse ; seul le serial final est normalise en majuscules.
- Ce lot ne change aucun contrat backend et n'ajoute aucune migration.
- Tests unitaires non ajoutes dans ce lot : le projet Android n'a pas encore JUnit en cache/dependance et les builds sont executes en `--offline`.
- Prochain lot SOLID recommande : ajouter une dependance de test preparee, puis couvrir `ScanInputResolver` et `ScanTokenResolver` par tests JVM.