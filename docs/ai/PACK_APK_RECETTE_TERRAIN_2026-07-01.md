# Pack APK recette terrain - 2026-07-01

## Objectif

Fournir les APK utiles pour la recette atelier sans changer le code applicatif apres la version Android `0.9.48` / `versionCode 58`.

Ce pack correspond au Lot M1 de `docs/ai/MISSION_PARTAGEE_PROD_APK_CLAUDE_CODEX.md` et a ete remis a jour apres le lot SOLID mobile v0.9.48.

## APK disponibles

| Usage | Variante | Chemin | Package | Version | Taille | SHA256 |
|---|---|---|---|---|---:|---|
| Recette terrain intranet/NAS | `intranetRelease` | `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk` | `com.apsystech.qrscanner` | `0.9.48` / `58` | 29 220 800 | `D91D46DED96E7A1ADB151FB3D513DEB4077B5FC6CDCF55C87F1497DC8B964B0C` |
| Demo autonome sans NAS/API | `ultraDebug` | `mobile-android/app/build/outputs/apk/ultraDebug/app-ultraDebug.apk` | `com.apsystech.qrscanner.ultradebug` | `0.9.48-ultra-debug` / `58` | 31 040 195 | `E9C7B7779A2B3FAD4CEADDD4A70764EBA935746394EC52CF11CC1EEB10BF6DB1` |

## Validation executee

Commandes executees cote mobile :

```powershell
.\gradlew.bat :app:compileIntranetReleaseKotlin --offline --no-daemon
.\gradlew.bat :app:assembleIntranetRelease --offline --no-daemon
.\gradlew.bat :app:assembleUltraDebug --offline --no-daemon
```

Resultats :

- `:app:compileIntranetReleaseKotlin` : OK.
- `:app:assembleIntranetRelease` : OK.
- `:app:assembleUltraDebug` : OK.
- `aapt dump badging` intranet : package `com.apsystech.qrscanner`, versionCode `58`, versionName `0.9.48`.
- `aapt dump badging` ultra-debug : package `com.apsystech.qrscanner.ultradebug`, versionCode `58`, versionName `0.9.48-ultra-debug`.
- `apksigner verify` intranet : `Verifies`, v1 `true`, v2 `true`, 1 signataire.
- `apksigner verify` ultra-debug : `Verifies`, v1 `true`, v2 `true`, 1 signataire.

Warnings connus :
- `apksigner` signale les entrees `META-INF/*` non protegees par signature. Meme warning que les packs precedents ; l'APK verifie bien v1/v2.
- Gradle signale des deprecations compatibles Gradle 9, non bloquantes pour ce lot.

## Usage recommande

1. Installer `app-intranetRelease.apk` sur le telephone atelier pour la recette reelle.
2. Verifier dans Android que la version installee est `0.9.48` / `58`.
3. Jouer la checklist `docs/ai/RAPPORT_RECETTE_APK_PROD.md` une fois le backend v2.29.0 deploye par Claude.
4. Installer `app-ultraDebug.apk` seulement pour valider le visuel et les parcours simules sans NAS.

## Perimetre

Ce pack ne change aucun endpoint, payload ou schema backend. Les fichiers backend en cours restent hors commit Codex.