# Pack APK de recette terrain - 2026-07-01

## Objectif

Fournir les APK utiles pour la recette atelier sans changer le code applicatif apres la version Android `0.9.47` / `versionCode 57`.

Ce pack correspond au Lot M1 de `docs/ai/MISSION_PARTAGEE_PROD_APK_CLAUDE_CODEX.md`.

## APK livrees localement

| Usage | Variante | Chemin | Package | Version | Taille | SHA256 |
|---|---|---|---|---|---:|---|
| Recette terrain intranet/NAS | `intranetRelease` | `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk` | `com.apsystech.qrscanner` | `0.9.47` / `57` | 29 220 807 | `727CC614DC3B6F336DC6660D43EB8B1A43AB7B45D80BB54C22FC5DB121D97811` |
| Demo autonome sans NAS/API | `ultraDebug` | `mobile-android/app/build/outputs/apk/ultraDebug/app-ultraDebug.apk` | `com.apsystech.qrscanner.ultradebug` | `0.9.47-ultra-debug` / `57` | 31 023 833 | `8ED4B703E71E6BA4424900C70CD015BAE4195802AAF0D521243BF6DB82A11C07` |

## Validation executee

Commandes Gradle :

```powershell
cd "D:\New project\mobile-android"
.\gradlew.bat --offline --no-daemon --max-workers=1 -Dorg.gradle.jvmargs="-Xmx1024m -Dfile.encoding=UTF-8" -Pkotlin.compiler.execution.strategy=in-process :app:assembleIntranetRelease
.\gradlew.bat --offline --no-daemon --max-workers=1 -Dorg.gradle.jvmargs="-Xmx1024m -Dfile.encoding=UTF-8" -Pkotlin.compiler.execution.strategy=in-process :app:assembleUltraDebug
```

Resultats :

- `:app:assembleIntranetRelease` : OK.
- `:app:assembleUltraDebug` : OK.
- `aapt dump badging` intranet : package `com.apsystech.qrscanner`, versionCode `57`, versionName `0.9.47`.
- `aapt dump badging` ultra-debug : package `com.apsystech.qrscanner.ultradebug`, versionCode `57`, versionName `0.9.47-ultra-debug`.
- `apksigner verify` intranet : `Verifies`, v1 `true`, v2 `true`, 1 signataire.
- `apksigner verify` ultra-debug : `Verifies`, v1 `true`, v2 `true`, 1 signataire.

Warnings connus :

- Gradle signale `kotlinOptions` deprecie avant Gradle 10 : non bloquant pour cette livraison.
- `apksigner` emet les warnings META-INF habituels des dependances Android : non bloquants, deja observes sur les APK precedentes.

## Usage recommande

1. Installer `app-intranetRelease.apk` sur le telephone atelier pour la recette reelle.
2. Verifier dans Android que la version installee est `0.9.47` / `57`.
3. Jouer la checklist `docs/ai/RAPPORT_RECETTE_APK_PROD.md` une fois le backend v2.29.0 deploye par Claude.
4. Installer `app-ultraDebug.apk` seulement pour valider le visuel et les parcours simules sans NAS.

## Limites

- La vraie variante `release` HTTPS n'est pas generee dans ce pack, car elle exige l'URL de production definitive au build.
- Le backend v2.29.0 Option B n'est pas commite/deploye par Codex ; l'avertissement QC reel depend du serveur qui renvoie `warn_quality_overwrite`.
- Aucune recette terrain sur telephone reel n'a ete executee dans cette session.

## Prochaine action

Attendre que Claude annonce le commit backend v2.29.0 dans `docs/ai/CANAL_AUDIT_POUR_CODEX.md`, puis lancer la recette terrain avec `app-intranetRelease.apk`.
