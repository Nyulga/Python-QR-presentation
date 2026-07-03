Innled QR Mobile v0.9.59 - Reste C18 : convergence cartes + pastilles semantiques

Date : 2026-07-03

Objectif :
- Terminer le volet visuel C18 non bloquant : rayon des cartes + jeu de pastilles semantiques.

Version Android :
- versionName 0.9.59
- versionCode 69

Changements :
- `res/drawable/atelier_card_background.xml` : rayon 14dp -> 18dp (convergence avec
  atelier_mode_card_background / atelier_home_stat_card, deja en 18dp). La carte generique
  garde sa bordure apsys_line.
- `res/drawable/atelier_stat_badge_blue.xml` : nouvelle pastille semantique « info »
  (#DCE6F0), complete gold (#F2E8CF, neutre) / green (#DBEFE2, succes) / red (#F6E1DB, alerte).
  Le jeu pastel des 4 statuts est desormais complet.

A faire avec les retours device (design-sensible, non bloquant) :
- Appliquer les pastilles sur les statuts logistique / bundle / stock (remplacer la couleur
  de texte par un fond pastel) : a valider sur ecran reel avant de generaliser.

Validations executees pour ce lot :
- `:app:testDebugUnitTest` : OK (29 tests verts).
- `:app:assembleIntranetRelease` + `:app:assembleUltraDebug` : OK.
- `aapt dump badging` intranet : package `com.apsystech.qrscanner`, versionCode 69, versionName 0.9.59.
- `aapt dump badging` ultra-debug : package `com.apsystech.qrscanner.ultradebug`, versionCode 69, versionName 0.9.59-ultra-debug.
- `apksigner verify --verbose` : OK v1 + v2 sur les deux APK, 1 signataire.

Notes :
- Purement visuel : aucun endpoint, payload, workflow ni navigation modifie.
- Verification device recommandee.

Pack de recette terrain :
- Manifest : `docs/ai/PACK_APK_RECETTE_TERRAIN_2026-07-01.md`.
- Intranet : `app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- Ultra debug : `app/build/outputs/apk/ultraDebug/app-ultraDebug.apk`.
- SHA256 intranet : `0A187D33064D8EC9E94323C752306212C9BDD857356DBF6F09223AF02CA1E935`.
- SHA256 ultra-debug : `EBD4C8D15ECAB513CDBD9DE8B23751DB2DDE393AA46D99C288F65E2B1C8C2DFC`.
