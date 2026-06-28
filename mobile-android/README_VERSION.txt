Innled QR Mobile v0.9.24 - refonte native atelier + ultra debug

Date : 2026-06-27

Objectif :
- Conserver l'application Android Kotlin native, sans WebView ni affichage du site Python dans l'APK.
- Utiliser le back-end Python/FastAPI uniquement comme API metier via `/api/mobile/...`.
- Introduire un accueil atelier natif inspire de la maquette : hero Innled QR, KPI, scanner production/logistique, taches terrain et entree Plus.
- Distinguer clairement les deux intentions scanner :
  - Production : lot atelier, verification, affectation si besoin, fin fabrication, stock, QC.
  - Logistique : lot expedition, acceptation des produits en Stock, puis client/BL/bundle/expedition.
- Ajouter une variante `ultraDebug` autonome : session locale `demo`, donnees simulees, aucun login NAS, aucun appel reseau pour les ecrans demo.
- Conserver les variantes `debug`, `release` et `intranetRelease`.

Version Android :
- versionName 0.9.24
- versionCode 34

Builds :
- Debug NAS : `./gradlew.bat assembleDebug`
- Ultra debug autonome : `./gradlew.bat assembleUltraDebug`
- Release HTTPS : `./gradlew.bat assembleRelease -PAPSYS_RELEASE_API_BASE_URL=https://votre-domaine.example/`
- Intranet non debug HTTP NAS : `./gradlew.bat assembleIntranetRelease`

APKs generes pendant validation :
- `app/build/outputs/apk/debug/app-debug.apk`
- `app/build/outputs/apk/ultraDebug/app-ultraDebug.apk`
- `app/build/outputs/apk/release/app-release-unsigned.apk`

Validations :
- `:app:compileUltraDebugKotlin` OK
- `:app:compileDebugKotlin` OK
- `:app:compileReleaseKotlin` OK
- `:app:assembleUltraDebug` OK
- `:app:assembleDebug` OK
- `:app:assembleRelease` OK

Notes :
- L'ultra debug sert a tester le rendu et les parcours natifs sur telephone sans NAS.
- Les validations metier critiques restent a conserver cote serveur dans les variantes connectees.
