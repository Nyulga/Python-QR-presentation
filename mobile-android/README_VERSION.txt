Innled QR Mobile v0.9.29 - environnement APK propre + audit SOLID

Date : 2026-06-30

Objectif :
- Formaliser un environnement de build APK propre, reproductible et separe du backend Python.
- Documenter l'etat SOLID reel de l'application Android native avant refactor massif.
- Conserver les changements fonctionnels deja presents : visuel maquette, statuts v2.23+, champs specifiques sous-ensemble, modes production/logistique et ultraDebug.
- Preparer les futurs lots de decoupage sans modifier les contrats API ni transformer l'APK en WebView.

Version Android :
- versionName 0.9.29
- versionCode 39

Fichiers de cadrage :
- `docs/ENVIRONNEMENT_APK_PROPRE.md`
- `docs/AUDIT_SOLID_APK_2026-06-30.md`
- `scripts/build-clean-apk.ps1`

Diagnostic SOLID :
- APK fonctionnel mais non conforme SOLID a ce stade.
- Point principal : `MainActivity.kt` concentre environ 4110 lignes et 155 fonctions.
- Priorite suivante : extraire d'abord les regles pures scan/logistique/demo avant de decouper visuellement les ecrans.

Builds recommandes :
- Intranet : `./scripts/build-clean-apk.ps1 -Variant intranetRelease -Offline`
- Ultra debug autonome : `./scripts/build-clean-apk.ps1 -Variant ultraDebug -Offline`
- Tous : `./scripts/build-clean-apk.ps1 -Variant all -Offline`

Validations executees pour ce lot :
- `:app:compileIntranetReleaseKotlin` : OK
- `:app:assembleIntranetRelease` : OK
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 39, versionName 0.9.29
- `apksigner verify` : OK, signature v1/v2

Notes :
- Warning restant : kotlinOptions Gradle deprecie avant Gradle 10, non bloquant pour l'APK genere.
- Les warnings META-INF d'apksigner sont des metadonnees de dependances non bloquantes ; Verifies est retourne.
- Les APK generes restent des artefacts locaux non versionnes.
- Les secrets Android et fichiers locaux Gradle restent exclus du depot.
- Les prochaines modifications de scan tokenise attendent la specification Claude dans `docs/ai/CANAL_AUDIT_POUR_CODEX.md`.
