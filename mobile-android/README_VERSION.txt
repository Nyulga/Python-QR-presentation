Innled QR Mobile v0.9.48 - Dialogues action UI centralises

Date : 2026-07-01

Objectif :
- Continuer le refactor SOLID mobile sans toucher au backend.
- Extraire la presentation des confirmations et choix simples hors de `MainActivity.kt`.
- Conserver strictement les workflows v0.9.47, les endpoints et les payloads.

Version Android :
- versionName 0.9.48
- versionCode 58

Changements Kotlin :
- Nouveau fichier `ui/ActionDialogPresenter.kt`.
- Nouveau modele UI `ActionChoice` pour les listes d'actions simples.
- `MainActivity.kt` delegue maintenant les confirmations suivantes au presenter : passage en stock apres QC OK, action secondaire de lot, quitter le lot, helper `confirmAction`, vider la liste de scans.
- Les textes, libelles de boutons, callbacks et regles de workflow restent inchanges.

Validations executees pour ce lot :
- `:app:compileIntranetReleaseKotlin` : OK.
- `:app:assembleIntranetRelease` : OK.
- `:app:assembleUltraDebug` : OK.
- `aapt dump badging` intranet : OK, package `com.apsystech.qrscanner`, versionCode 58, versionName 0.9.48.
- `aapt dump badging` ultra-debug : OK, package `com.apsystech.qrscanner.ultradebug`, versionCode 58, versionName 0.9.48-ultra-debug.
- `apksigner verify` : OK v1/v2 sur les deux APK. Warnings META-INF habituels non bloquants.

Notes :
- Aucun endpoint ni payload modifie.
- Aucun fichier backend modifie par Codex.
- Pas de test sur telephone reel dans ce lot ; la verification terrain reste necessaire.

Pack de recette terrain :
- Manifest : `docs/ai/PACK_APK_RECETTE_TERRAIN_2026-07-01.md`.
- Intranet : `app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- Ultra debug : `app/build/outputs/apk/ultraDebug/app-ultraDebug.apk`.
- SHA256 intranet : `D91D46DED96E7A1ADB151FB3D513DEB4077B5FC6CDCF55C87F1497DC8B964B0C`.
- SHA256 ultra-debug : `E9C7B7779A2B3FAD4CEADDD4A70764EBA935746394EC52CF11CC1EEB10BF6DB1`.