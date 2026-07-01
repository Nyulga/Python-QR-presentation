Innled QR Mobile v0.9.47 - Presentation avertissement QC extraite

Date : 2026-07-01

Objectif :
- Continuer le refactor SOLID mobile sans toucher au backend.
- Extraire l'affichage de l'avertissement avant reecriture QC hors de `MainActivity.kt`.
- Conserver strictement les workflows v0.9.46, les endpoints et les payloads.

Version Android :
- versionName 0.9.47
- versionCode 57

Changements Kotlin :
- Nouveau fichier `ui/QualityOverwriteWarningPresenter.kt`.
- Nouveau modele UI `QualityOverwriteWarning`.
- `MainActivity.kt` construit encore les avertissements depuis le flag serveur, mais delegue l'affichage du dialogue au presenter.
- Le texte, les boutons Annuler/Confirmer et la regle serveur-source-de-verite restent inchanges.

Validations executees pour ce lot :
- `:app:compileIntranetReleaseKotlin` : OK en mode memoire reduite.
- `:app:assembleIntranetRelease` : OK en mode memoire reduite.
- `:app:assembleUltraDebug` : OK en mode memoire reduite.
- `aapt dump badging` intranet : OK, package `com.apsystech.qrscanner`, versionCode 57, versionName 0.9.47.
- `aapt dump badging` ultra-debug : OK, package `com.apsystech.qrscanner.ultradebug`, versionCode 57, versionName 0.9.47-ultra-debug.
- `apksigner verify` : OK v1/v2 sur les deux APK. Warnings META-INF habituels non bloquants.

Notes :
- Aucun endpoint ni payload modifie.
- Aucun fichier backend modifie par Codex.
- Pas de test sur telephone reel dans ce lot ; la verification terrain reste necessaire.

Pack de recette terrain :
- Manifest : `docs/ai/PACK_APK_RECETTE_TERRAIN_2026-07-01.md`.
- Intranet : `app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- Ultra debug : `app/build/outputs/apk/ultraDebug/app-ultraDebug.apk`.
- Les deux APK ont ete verifiees par `aapt` et `apksigner verify`.
