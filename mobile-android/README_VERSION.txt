Innled QR Mobile v0.9.45 - Avertissement natif avant reecriture QC

Date : 2026-07-01

Objectif :
- Integrer le contrat backend v2.29.0 `warn_quality_overwrite` / `warn_quality_reason`.
- Prevenir l'operateur avant de rouvrir un controle qualite susceptible d'ecraser un QC deja valide ou un produit avance.
- Conserver strictement les workflows v0.9.44 : scan production, scan par lot, logistique, ultra-debug et payloads inchanges.

Version Android :
- versionName 0.9.45
- versionCode 55

Changements Kotlin :
- `ApsysApi.kt` : `ScanCheckResponse` lit `warn_quality_overwrite` et `warn_quality_reason`, avec valeurs par defaut retrocompatibles.
- `MainActivity.kt` : le scan production simple affiche un dialogue natif avant `showQualityScreen` quand le serveur signale une reecriture QC.
- `MainActivity.kt` : le scan production par lot agrege les avertissements et n'affiche qu'un seul dialogue avant le QC de lot.
- `MainActivity.kt` : les avertissements batch sont vides lors d'une reinitialisation de lot pour eviter tout etat stale.

Builds recommandes :
- Intranet : `./scripts/build-clean-apk.ps1 -Variant intranetRelease -Offline`
- Ultra debug autonome : `./scripts/build-clean-apk.ps1 -Variant ultraDebug -Offline`
- Tous : `./scripts/build-clean-apk.ps1 -Variant all -Offline`

Validations executees pour ce lot :
- `:app:compileIntranetReleaseKotlin` : OK en mode memoire reduite.
- `:app:assembleIntranetRelease` : OK en mode memoire reduite.
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 55, versionName 0.9.45.
- `apksigner verify` : OK, signature v1/v2. Warnings META-INF habituels non bloquants.
- `.venv\Scripts\python.exe -m pytest tests\test_mobile_workflows.py tests\test_quality_overwrite.py -q` : 25 passed, 3 warnings non bloquants.

Notes :
- Le serveur reste la source de verite : l'APK ne recalcule pas la regle de reecriture QC.
- L'avertissement ne bloque pas definitivement : Annuler ferme le dialogue, Confirmer poursuit le flux QC historique.
- Avec un serveur plus ancien qui n'envoie pas les deux champs, le comportement reste celui de v0.9.44 grace aux valeurs par defaut Kotlin.
