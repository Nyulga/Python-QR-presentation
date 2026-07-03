# Pack APK recette terrain - 2026-07-01

## Objectif

Fournir les APK utiles pour la recette atelier sans changer le code applicatif apres la version Android `0.9.49` / `versionCode 59`.

Ce pack correspond au Lot M1 de `docs/ai/MISSION_PARTAGEE_PROD_APK_CLAUDE_CODEX.md` et a ete remis a jour apres le lot SOLID mobile v0.9.49.

## APK disponibles

| Usage | Variante | Chemin | Package | Version | SHA256 |
|---|---|---|---|---|---|
| Recette terrain intranet/NAS | `intranetRelease` | `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk` | `com.apsystech.qrscanner` | `0.9.57` / `67` | `95CE3EA60EACDF3B51738C9EBE7AEABD9890771DDB8DA5995C286CA6ECB987E6` |
| Demo autonome sans NAS/API | `ultraDebug` | `mobile-android/app/build/outputs/apk/ultraDebug/app-ultraDebug.apk` | `com.apsystech.qrscanner.ultradebug` | `0.9.57-ultra-debug` / `67` | `E88CE0E67CC3E3DE2FD4D3AC1C988B909DCE126D5B39F45FCE28F6B560C34C1A` |

> Mise a jour 2026-07-02 : APK regeneres apres les lots M16 (rendu liste scans /
> tableau serials), M17 (payload + decision qualite), M18 (payload fabrication /
> stock), M19 (payload affectation produit) et M22 (lisere tabbar C18). Payloads
> identiques verrouilles par tests. **M20 (2026-07-03) : contrat References / cascade
> Famille-Sous-ensemble-Reference contre backend main v2.40.0.** Version `0.9.57` / `67`.

## Validation executee

Commandes executees cote mobile :

```powershell
.\gradlew.bat :app:compileIntranetReleaseKotlin --offline --no-daemon
.\gradlew.bat :app:assembleIntranetRelease --offline --no-daemon
.\gradlew.bat :app:assembleUltraDebug --offline --no-daemon
```

Resultats :

- `:app:compileIntranetReleaseKotlin` : OK (vert).
- `:app:assembleIntranetRelease` : OK.
- `:app:assembleUltraDebug` : OK.
- `aapt dump badging` intranet : package `com.apsystech.qrscanner`, versionCode `60`, versionName `0.9.50`.
- `aapt dump badging` ultra-debug : package `com.apsystech.qrscanner.ultradebug`, versionCode `60`, versionName `0.9.50-ultra-debug`.
- `apksigner verify` intranet : v1 `true`, v2 `true`, 1 signataire.
- `apksigner verify` ultra-debug : v1 `true`, v2 `true`, 1 signataire.

Warnings connus :
- `apksigner` signale les entrees `META-INF/*` non protegees par signature. Meme warning que les packs precedents ; l'APK verifie bien v1/v2.
- Gradle signale des deprecations compatibles Gradle 9, non bloquantes pour ce lot.
- Un assemblage v0.9.50 a affiche « Gradle build daemon disappeared unexpectedly » : crash du daemon Gradle au shutdown, apres production des APK (flake d'environnement, hors code). APK regeneres verifies valides via `aapt` + `apksigner` ci-dessus.

## Usage recommande

1. Installer `app-intranetRelease.apk` sur le telephone atelier pour la recette reelle.
2. Verifier dans Android que la version installee est `0.9.54` / `64`.
3. Jouer la checklist `docs/ai/RAPPORT_RECETTE_APK_PROD.md` une fois le backend cible deploye par Claude.
4. Installer `app-ultraDebug.apk` seulement pour valider le visuel et les parcours simules sans NAS.

## Perimetre

Ce pack ne change aucun endpoint, payload ou schema backend. Les fichiers backend en cours restent hors commit Codex.