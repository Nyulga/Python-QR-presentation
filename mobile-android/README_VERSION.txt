Innled QR Mobile v0.9.30 - QR opaque produit + resolve-token

Date : 2026-06-30

Objectif :
- Adapter l'APK au cutover serveur v2.26.0 : les nouveaux QR produit encodent `/p/<token>` au lieu de `?sn=<serial>`.
- Conserver la retrocompat des anciennes etiquettes `?sn=<serial>` et la saisie brute d'un numero de serie.
- Resoudre les jetons via l'endpoint mobile authentifie `GET /api/mobile/resolve-token?token=...` avant de poursuivre le flux scanner habituel.
- Conserver les acquis 0.9.29 : environnement APK propre, audit SOLID, visuel maquette, statuts v2.23+, champs specifiques sous-ensemble.

Version Android :
- versionName 0.9.30
- versionCode 40

Changements Kotlin :
- `ApsysApi.kt` : ajout de `resolveToken(token)` et du DTO `ResolveTokenResponse`.
- `MainActivity.kt` : `extractSerial` devient suspendu et renvoie `ScanSerialResolution`.
- `MainActivity.kt` : `/p/<token>` est resolu par API, `?sn=` reste lu localement, les valeurs brutes restent traitees comme numeros de serie.
- `MainActivity.kt` : erreurs 400/404/jeton invalide affichees comme `QR inconnu ou illisible` avec toast terrain.

Builds recommandes :
- Intranet : `./scripts/build-clean-apk.ps1 -Variant intranetRelease -Offline`
- Ultra debug autonome : `./scripts/build-clean-apk.ps1 -Variant ultraDebug -Offline`
- Tous : `./scripts/build-clean-apk.ps1 -Variant all -Offline`

Validations executees pour ce lot :
- `:app:compileIntranetReleaseKotlin` : OK
- `:app:assembleIntranetRelease` : OK
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 40, versionName 0.9.30
- `apksigner verify` : OK, signature v1/v2

Notes :
- Warnings restants : Gradle deprecated features / `kotlinOptions`, et warnings META-INF apksigner non bloquants (`Verifies`).
- Le token QR est sensible a la casse ; seul le serial final est normalise en majuscules.
- En ultra-debug, un QR `/p/<token>` ne peut pas etre resolu sans serveur et affiche un message dedie.
- Les bundles ne sont pas concernes par ce lot 4a ; lot 4b a venir cote serveur.