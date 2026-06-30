Innled QR Mobile v0.9.33 - SOLID lot 3 anti-doublon scan

Date : 2026-06-30

Objectif :
- Continuer la revision SOLID de l'APK par un lot court et reversible.
- Sortir la regle anti-doublon des lectures QR hors de `MainActivity.kt`.
- Conserver strictement les comportements de v0.9.32 : `?sn=<serial>`, `/p/<token>` via API mobile authentifiee, valeur brute traitee comme numero de serie.
- Garder la fenetre anti-doublon historique de 1600 ms pour les scans bruts et les serials resolus.

Version Android :
- versionName 0.9.33
- versionCode 43

Changements Kotlin :
- `scan/ScanDuplicateGuard.kt` : nouveau garde anti-doublon du module scanner.
- `ScanDuplicateGuard` : filtre separement les valeurs brutes lues par la camera et les numeros de serie resolus.
- `MainActivity.kt` : remplace quatre variables `last...` par un `ScanDuplicateGuard` dedie.
- `ScanInputResolver.kt` et `ScanTokenResolver.kt` : comportements conserves.

Builds recommandes :
- Intranet : `./scripts/build-clean-apk.ps1 -Variant intranetRelease -Offline`
- Ultra debug autonome : `./scripts/build-clean-apk.ps1 -Variant ultraDebug -Offline`
- Tous : `./scripts/build-clean-apk.ps1 -Variant all -Offline`

Validations executees pour ce lot :
- `:app:compileIntranetReleaseKotlin` : OK
- `:app:assembleIntranetRelease` : OK
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 43, versionName 0.9.33
- `apksigner verify` : OK, signature v1/v2

Notes :
- Ce lot ne change aucun contrat backend et n'ajoute aucune migration.
- Le token QR reste sensible a la casse ; seul le serial final est normalise en majuscules.
- Tests unitaires toujours non ajoutes : JUnit n'est pas declare ni disponible dans le cache Gradle offline actuel.
- Prochain lot SOLID recommande : preparer les tests JVM du module `scan`, ou extraire les actions logistique/demo vers des services applicatifs.