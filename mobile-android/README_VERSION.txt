Innled QR Mobile v0.9.31 - SOLID lot 1 scan QR

Date : 2026-06-30

Objectif :
- Demarrer la revision SOLID de l'APK par un lot court et reversible.
- Extraire la resolution locale des lectures QR hors de `MainActivity.kt`.
- Conserver strictement les comportements de v0.9.30 : `?sn=<serial>`, `/p/<token>` via API mobile authentifiee, et valeur brute traitee comme numero de serie.
- Conserver les acquis 0.9.29/0.9.30 : environnement APK propre, audit SOLID, visuel maquette, statuts v2.23+, champs specifiques sous-ensemble.

Version Android :
- versionName 0.9.31
- versionCode 41

Changements Kotlin :
- `scan/ScanInputResolver.kt` : nouveau parseur QR pur Kotlin/JVM, sans dependance Android UI.
- `ScanInputResolver` : distingue `Serial`, `ProductToken` et `Blank`.
- `MainActivity.kt` : delegue le parsing QR au resolver et garde seulement l'orchestration UI/API.
- `MainActivity.kt` : l'appel `resolve-token` reste dans l'activite pour eviter un changement reseau trop large dans ce lot.
- `ApsysApi.kt` : endpoint `GET /api/mobile/resolve-token` conserve depuis v0.9.30.

Builds recommandes :
- Intranet : `./scripts/build-clean-apk.ps1 -Variant intranetRelease -Offline`
- Ultra debug autonome : `./scripts/build-clean-apk.ps1 -Variant ultraDebug -Offline`
- Tous : `./scripts/build-clean-apk.ps1 -Variant all -Offline`

Validations executees pour ce lot :
- `:app:compileIntranetReleaseKotlin` : OK
- `:app:assembleIntranetRelease` : OK
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 41, versionName 0.9.31
- `apksigner verify` : OK, signature v1/v2

Notes :
- Le token QR est sensible a la casse ; seul le serial final est normalise en majuscules.
- En ultra-debug, un QR `/p/<token>` ne peut pas etre resolu sans serveur et affiche un message dedie.
- Ce lot ne change aucun contrat backend et n'ajoute aucune migration.
- Prochain lot SOLID recommande : extraire le client d'application de scan (`resolve-token` + erreurs reseau) hors de `MainActivity.kt`.
