Innled QR Mobile v0.9.35 - SOLID lot 5 verification lot ultra-debug

Date : 2026-07-01

Objectif :
- Continuer la revision SOLID de l'APK par un lot court et reversible.
- Sortir les decisions de verification des lots ultra-debug hors de `MainActivity.kt`.
- Conserver strictement les comportements de v0.9.34 : scan production, scan logistique, QR opaque `/p/<token>`, valeur brute, anti-doublon 1600 ms et donnees demo locales.
- Garder `MainActivity.kt` responsable du rendu et des transitions d'ecran demo, pas de la decision d'acceptation/refus des scans demo.

Version Android :
- versionName 0.9.35
- versionCode 45

Changements Kotlin :
- `demo/OfflineDemoBatchWorkflow.kt` : nouveau service de verification des lots ultra-debug.
- `OfflineDemoBatchWorkflow.verifyLogistics` : separe produits acceptes en stock et raisons de refus.
- `OfflineDemoBatchWorkflow.verifyProduction` : separe produits connus et numeros demo a affecter.
- `MainActivity.kt` : applique les resultats du workflow demo et garde seulement l'etat UI/lot.

Builds recommandes :
- Intranet : `./scripts/build-clean-apk.ps1 -Variant intranetRelease -Offline`
- Ultra debug autonome : `./scripts/build-clean-apk.ps1 -Variant ultraDebug -Offline`
- Tous : `./scripts/build-clean-apk.ps1 -Variant all -Offline`

Validations executees pour ce lot :
- `:app:compileIntranetReleaseKotlin` : OK
- `:app:assembleIntranetRelease` : OK
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 45, versionName 0.9.35
- `apksigner verify` : OK, signature v1/v2

Notes :
- Ce lot ne change aucun contrat backend et n'ajoute aucune migration.
- Tests unitaires toujours non ajoutes : JUnit n'est pas declare ni disponible dans le cache Gradle offline actuel.
- Prochain lot SOLID recommande : preparer les tests JVM des modules `scan` et `demo`, ou extraire progressivement les appels API reels par cas d'usage.