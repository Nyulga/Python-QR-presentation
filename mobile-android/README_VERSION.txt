Innled QR Mobile v0.9.54 - Lisere superieur de la barre d'onglets (M22)

Date : 2026-07-02

Objectif :
- Lot M22 : appliquer la spec visuelle C18 sur la barre d'onglets basse.
- Purement visuel : aucune navigation, aucun endpoint, aucun workflow modifie.

Version Android :
- versionName 0.9.54
- versionCode 64

Changements :
- Nouveau `res/drawable/mobile_tabbar_background.xml` : surface blanche (`apsys_surface`) + lisere superieur 1dp `apsys_line`, pour separer la tabbar du contenu comme sur la maquette.
- `res/layout/activity_main.xml` : le fond de `mobileTabBar` passe de `#FFFFFF` en dur au drawable ci-dessus.
- Les couleurs actif (`apsys_orange`) / inactif (`apsys_muted`) des onglets etaient deja conformes C18 (palette Lot D) : rien change de ce cote. Aucun onglet renomme (arbitrage du jeu canonique laisse au PO).

Reste C18 (optionnel, non bloquant, a faire avec les retours visuels device) :
- convergence des cartes vers 18dp + bordure ;
- pastilles pastel semantiques sur logistique / bundle / stock.

Validations executees pour ce lot :
- `:app:testDebugUnitTest` : OK (28 tests verts, inchanges).
- `:app:assembleIntranetRelease` + `:app:assembleUltraDebug` : OK.
- `aapt dump badging` intranet : package `com.apsystech.qrscanner`, versionCode 64, versionName 0.9.54.
- `aapt dump badging` ultra-debug : package `com.apsystech.qrscanner.ultradebug`, versionCode 64, versionName 0.9.54-ultra-debug.
- `apksigner verify --verbose` : OK v1 + v2 sur les deux APK, 1 signataire.

Notes :
- Aucun endpoint ni payload modifie.
- Aucun fichier backend modifie.
- Verification visuelle sur device recommandee (rendu du lisere sur ecran reel).

Pack de recette terrain :
- Manifest : `docs/ai/PACK_APK_RECETTE_TERRAIN_2026-07-01.md`.
- Intranet : `app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- Ultra debug : `app/build/outputs/apk/ultraDebug/app-ultraDebug.apk`.
- SHA256 intranet : `4C590DA5A491906D20825D275D66B6C9A3814BB013225D1050D2FB1ECD1CD84C`.
- SHA256 ultra-debug : `9BDD6BF2B375F62816B67E77CA0A76BCD64B45F5A8A4C5AAB5FA5C8E3AC2B493`.
