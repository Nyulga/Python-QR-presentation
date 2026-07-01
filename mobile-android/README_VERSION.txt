Innled QR Mobile v0.9.49 - Dialogues batch et qualite extraits

Date : 2026-07-01

Objectif :
- Continuer le lot M15 du refactor SOLID mobile sans toucher au backend.
- Extraire la presentation des dialogues de lot et de controle qualite hors de `MainActivity.kt`.
- Conserver strictement les workflows v0.9.48, les endpoints et les payloads.

Version Android :
- versionName 0.9.49
- versionCode 59

Changements Kotlin :
- Nouveau fichier `ui/BatchDialogPresenter.kt`.
- Nouveau fichier `ui/QualityFlowDialogPresenter.kt`.
- `MainActivity.kt` ne construit plus directement les dialogues suivants : produits non disponibles, numeros ecartes, affectation terminee, issue de controle qualite par lot, choix de statut/emplacement du lot, lot termine.
- Les textes, libelles de boutons, callbacks et regles de workflow restent inchanges.

Validations executees pour ce lot :
- `:app:compileIntranetReleaseKotlin` : OK.
- `:app:assembleIntranetRelease` : OK.
- `:app:assembleUltraDebug` : OK.
- `aapt dump badging` intranet : OK, package `com.apsystech.qrscanner`, versionCode 59, versionName 0.9.49.
- `aapt dump badging` ultra-debug : OK, package `com.apsystech.qrscanner.ultradebug`, versionCode 59, versionName 0.9.49-ultra-debug.
- `apksigner verify` : OK v1/v2 sur les deux APK. Warnings META-INF habituels non bloquants.

Notes :
- Aucun endpoint ni payload modifie.
- Aucun fichier backend modifie par Codex.
- Pas de test sur telephone reel dans ce lot ; la verification terrain reste necessaire.

Pack de recette terrain :
- Manifest : `docs/ai/PACK_APK_RECETTE_TERRAIN_2026-07-01.md`.
- Intranet : `app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- Ultra debug : `app/build/outputs/apk/ultraDebug/app-ultraDebug.apk`.
- SHA256 intranet : `5D25BE619258BDBA0139100CF41BD15A197340037EA07F309D5C486335462493`.
- SHA256 ultra-debug : `3D3332E43A8EAE1AB8B5772E8E19881D490B2891BFF245986CFA394A0B73EA58`.