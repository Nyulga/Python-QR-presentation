Innled QR Mobile v0.9.36 - SOLID lot 6 lecture reponses API

Date : 2026-07-01

Objectif :
- Continuer la revision SOLID de l'APK par un lot court et reversible.
- Sortir la lecture des corps HTTP Retrofit et le parsing JSON API hors de `MainActivity.kt`.
- Conserver strictement les comportements de v0.9.35 : scan production, scan logistique, QR opaque `/p/<token>`, valeur brute, anti-doublon 1600 ms, donnees demo locales et workflow ultra-debug.
- Garder `MainActivity.kt` responsable de l'orchestration UI/terrain, pas de la traduction technique des reponses API.

Version Android :
- versionName 0.9.36
- versionCode 46

Changements Kotlin :
- `api/MobileApiResponseReader.kt` : nouveau lecteur de reponses Retrofit et parser JSON Gson.
- `MobileApiResponseReader.readResponse` : centralise la lecture body/errorBody et le message HTTP lisible.
- `MobileApiResponseReader.parseJson` : centralise le parsing Gson et l'erreur de reponse invalide.
- `MainActivity.kt` : delegue `readSiteResponse` et `parseJson` au nouveau service d'infrastructure.

Builds recommandes :
- Intranet : `./scripts/build-clean-apk.ps1 -Variant intranetRelease -Offline`
- Ultra debug autonome : `./scripts/build-clean-apk.ps1 -Variant ultraDebug -Offline`
- Tous : `./scripts/build-clean-apk.ps1 -Variant all -Offline`

Validations executees pour ce lot :
- `:app:compileIntranetReleaseKotlin` : OK
- `:app:assembleIntranetRelease` : OK
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 46, versionName 0.9.36
- `apksigner verify` : OK, signature v1/v2

Notes :
- Ce lot ne change aucun contrat backend et n'ajoute aucune migration.
- Tests unitaires toujours non ajoutes : JUnit n'est pas declare ni disponible dans le cache Gradle offline actuel.
- Prochain lot SOLID recommande : extraire progressivement les appels API reels par cas d'usage, ou preparer les tests JVM des modules `scan`, `demo` et `api`.
