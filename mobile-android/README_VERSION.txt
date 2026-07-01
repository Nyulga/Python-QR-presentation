Innled QR Mobile v0.9.43 - SOLID lot 13 preparation actions logistique

Date : 2026-07-01

Objectif :
- Avancer pendant que Claude traite le Lot A contrats backend mobiles.
- Sortir les validations locales communes bundle/expedition hors de `MainActivity.kt`.
- Conserver strictement les comportements de v0.9.42 : memes endpoints, memes payloads, memes messages de blocage, memes champs specifiques par serial.
- Ne pas modifier le backend ni les contrats pendant l'audit Claude.

Version Android :
- versionName 0.9.43
- versionCode 53

Changements Kotlin :
- `logistics/LogisticsActionPreparer.kt` : nouveau preparateur pur pour les actions logistique de lot.
- `MainActivity.kt` : delegue la presence du lot, le numero de commande, le nettoyage des champs et la verification client au preparateur.
- `bundle/create` et `ship` continuent d'envoyer les memes `serials`, `order_number`, `system_fields`, `custom_fields` et `items`.

Builds recommandes :
- Intranet : `./scripts/build-clean-apk.ps1 -Variant intranetRelease -Offline`
- Ultra debug autonome : `./scripts/build-clean-apk.ps1 -Variant ultraDebug -Offline`
- Tous : `./scripts/build-clean-apk.ps1 -Variant all -Offline`

Validations executees pour ce lot :
- `:app:compileIntranetReleaseKotlin` : OK en mode memoire reduite apres relance timeout.
- `:app:assembleIntranetRelease` : OK en mode memoire reduite.
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 53, versionName 0.9.43.
- `apksigner verify` : OK, signature v1/v2. Warnings META-INF habituels non bloquants.

Notes :
- Ce lot ne change aucun contrat backend et n'ajoute aucune migration.
- Claude garde le Lot A contrats backend mobiles ; Codex n'a pas modifie `CANAL_AUDIT_POUR_CODEX.md`.
- Tests unitaires toujours non ajoutes : JUnit n'est pas declare ni disponible dans le cache Gradle offline actuel.
- Prochain lot SOLID recommande : extraire un workflow de scan/logistique plus large apres retour Claude sur les contrats, ou preparer les tests JVM des modules purs.