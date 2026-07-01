Innled QR Mobile v0.9.42 - SOLID lot 12 payloads champs/logistique

Date : 2026-07-01

Objectif :
- Continuer la revision SOLID de l'APK par un lot court et reversible.
- Sortir la construction des payloads de champs personnalises/logistique hors de `MainActivity.kt`.
- Conserver strictement les comportements de v0.9.41 : scan production, scan logistique, QR opaque `/p/<token>`, champs specifiques par serial, anti-doublon 1600 ms, persistance locale, modeles scan/UI et formats date isoles.
- Garder les memes contrats JSON pour `manufacturing/save`, `manufacturing/stock`, `bundle/create` et `ship`.

Version Android :
- versionName 0.9.42
- versionCode 52

Changements Kotlin :
- `customfields/CustomFieldPayloadBuilder.kt` : nouveau builder pur pour nettoyer les champs non vides et fusionner champs de lot + champs de carte produit.
- `logistics/LogisticsPayloadBuilder.kt` : nouveau builder pur pour creer les `MobileLogisticsItem` envoyes aux actions bundle/expedition.
- `MainActivity.kt` : garde la lecture des widgets Android, mais delegue les regles de payload aux builders.

Builds recommandes :
- Intranet : `./scripts/build-clean-apk.ps1 -Variant intranetRelease -Offline`
- Ultra debug autonome : `./scripts/build-clean-apk.ps1 -Variant ultraDebug -Offline`
- Tous : `./scripts/build-clean-apk.ps1 -Variant all -Offline`

Validations executees pour ce lot :
- `:app:compileIntranetReleaseKotlin` : OK en mode memoire reduite.
- `:app:assembleIntranetRelease` : OK en mode memoire reduite.
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 52, versionName 0.9.42.
- `apksigner verify` : OK, signature v1/v2. Warnings META-INF habituels non bloquants.

Notes :
- Ce lot ne change aucun contrat backend et n'ajoute aucune migration.
- Tests unitaires toujours non ajoutes : JUnit n'est pas declare ni disponible dans le cache Gradle offline actuel.
- Prochain lot SOLID recommande : extraire un workflow de lot production/logistique ou preparer les tests JVM des modules purs (`scan`, `demo`, `api`, `storage`, `format`, `customfields`, `logistics`).