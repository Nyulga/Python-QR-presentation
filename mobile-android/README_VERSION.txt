Innled QR Mobile v0.9.44 - Lot B affichage retours qualite batch

Date : 2026-07-01

Objectif :
- Integrer le retour du Lot A Claude sur les endpoints batch.
- Ne plus perdre `message`, `errors` et `attention_serials` apres `quality/save`.
- Conserver strictement les comportements de v0.9.43 : memes endpoints, memes payloads, memes workflows atelier.

Version Android :
- versionName 0.9.44
- versionCode 54

Changements Kotlin :
- `ApsysApi.kt` : `MobileQualityResponse` lit maintenant `attention_serials`.
- `MainActivity.kt` : l'ecran qualite accepte un feedback de sauvegarde et l'affiche apres refresh.
- Les dialogues de lot qualite ajoutent le message serveur, les erreurs et les serials a verifier.
- Le refresh post-save conserve le payload qualite recalcule tout en recollant les retours batch du POST.

Builds recommandes :
- Intranet : `./scripts/build-clean-apk.ps1 -Variant intranetRelease -Offline`
- Ultra debug autonome : `./scripts/build-clean-apk.ps1 -Variant ultraDebug -Offline`
- Tous : `./scripts/build-clean-apk.ps1 -Variant all -Offline`

Validations executees pour ce lot :
- `:app:compileIntranetReleaseKotlin` : OK en mode memoire reduite.
- `:app:assembleIntranetRelease` : OK en mode memoire reduite.
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 54, versionName 0.9.44.
- `apksigner verify` : OK, signature v1/v2. Warnings META-INF habituels non bloquants.

Notes :
- Ce lot ne change aucun contrat backend et n'ajoute aucune migration.
- Il applique une exigence du Lot A Claude : afficher les retours batch `message` + `errors` + `attention_serials`.
- Tests unitaires Android toujours non ajoutes : JUnit n'est pas declare ni disponible dans le cache Gradle offline actuel.