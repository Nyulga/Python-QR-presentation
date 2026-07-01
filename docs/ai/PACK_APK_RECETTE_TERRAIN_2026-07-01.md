# Pack APK de recette terrain - 2026-07-01

## Objectif

Fournir les APK utiles pour la recette atelier sans changer le code applicatif apres la version Android `0.9.46` / `versionCode 56`.

Ce pack correspond au Lot M1 de `docs/ai/MISSION_PARTAGEE_PROD_APK_CLAUDE_CODEX.md`.

## APK livrees localement

| Usage | Variante | Chemin | Package | Version | Taille | SHA256 |
|---|---|---|---|---|---:|---|
| Recette terrain intranet/NAS | `intranetRelease` | `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk` | `com.apsystech.qrscanner` | `0.9.46` / `56` | 29 220 793 | `F0FDB1C1EFA30EE46A318E7F649B47807BBD1CE5E24EDE4D36AD74B7D71C9859` |
| Demo autonome sans NAS/API | `ultraDebug` | `mobile-android/app/build/outputs/apk/ultraDebug/app-ultraDebug.apk` | `com.apsystech.qrscanner.ultradebug` | `0.9.46-ultra-debug` / `56` | 31 023 826 | `2C90367E59DE716FF0B584E3B9689D1CCFF93649ECD30A5BDB817B01E4E8AE4F` |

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
- `aapt dump badging` intranet : package `com.apsystech.qrscanner`, versionCode `56`, versionName `0.9.46`.
- `aapt dump badging` ultra-debug : package `com.apsystech.qrscanner.ultradebug`, versionCode `56`, versionName `0.9.46-ultra-debug`.
- `apksigner verify` intranet : `Verifies`, v1 `true`, v2 `true`, 1 signataire.
- `apksigner verify` ultra-debug : `Verifies`, v1 `true`, v2 `true`, 1 signataire.

Warnings connus :

- Gradle signale `kotlinOptions` deprecie avant Gradle 10 : non bloquant pour cette livraison.
- `apksigner` emet les warnings META-INF habituels des dependances Android : non bloquants, deja observes sur les APK precedentes.

## Usage recommande

1. Installer `app-intranetRelease.apk` sur le telephone atelier pour la recette reelle.
2. Verifier dans Android que la version installee est `0.9.46` / `56`.
3. Jouer la checklist `docs/ai/RAPPORT_RECETTE_APK_PROD.md` une fois le backend v2.29.0 deploye par Claude.
4. Installer `app-ultraDebug.apk` seulement pour valider le visuel et les parcours simules sans NAS.

## Limites

- La vraie variante `release` HTTPS n'est pas generee dans ce pack, car elle exige l'URL de production definitive au build.
- Le backend v2.29.0 Option B n'est pas commite/deploye par Codex ; l'avertissement QC reel depend du serveur qui renvoie `warn_quality_overwrite`.
- Aucune recette terrain sur telephone reel n'a ete executee dans cette session.

## Prochaine action

Attendre que Claude annonce le commit backend v2.29.0 dans `docs/ai/CANAL_AUDIT_POUR_CODEX.md`, puis lancer la recette terrain avec `app-intranetRelease.apk`.
