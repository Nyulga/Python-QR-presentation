Innled QR Mobile v0.9.46 - Alignement visuel accueil Lot D

Date : 2026-07-01

Objectif :
- Appliquer les ecarts P0/P1 signales par Claude dans l'audit visuel Lot D.
- Rapprocher l'accueil APK natif de la maquette sans transformer l'app en WebView.
- Conserver strictement les workflows v0.9.45 et l'avertissement QC v2.29.0.

Version Android :
- versionName 0.9.46
- versionCode 56

Changements visuels :
- `atelier_home_header_background.xml` : header accueil en navy uni `@color/apsys_blue`, plus de degrade.
- `atelier_home_scan_background.xml` : CTA `Scanner un QR` en or uni `@color/apsys_orange`, rayon 18dp.
- `atelier_home_stat_card.xml` : cartes KPI avec bordure `apsys_line` et rayon 18dp.
- `MainActivity.kt` / `HomeStatItem` : badges KPI 38dp avec icones dediees, chiffre en navy uniforme.
- Nouveaux drawables : badges pastel KPI et icones `ic_home_*`.

Validations executees pour ce lot :
- `:app:compileIntranetReleaseKotlin` : OK en mode memoire reduite.
- `:app:assembleIntranetRelease` : OK en mode memoire reduite.
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 56, versionName 0.9.46.
- `apksigner verify` : OK, signature v1/v2. Warnings META-INF habituels non bloquants.

Notes :
- Aucun endpoint ni payload modifie.
- Pas de test sur telephone reel dans ce lot ; la verification visuelle terrain reste recommandee.
- Les fichiers backend v2.29.0 prepares par Claude restent hors de ce commit APK.

Pack de recette terrain :
- Manifest : `docs/ai/PACK_APK_RECETTE_TERRAIN_2026-07-01.md`.
- Intranet : `app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- Ultra debug : `app/build/outputs/apk/ultraDebug/app-ultraDebug.apk`.
- Les deux APK ont ete verifiees par `aapt` et `apksigner verify`.
