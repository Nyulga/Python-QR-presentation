Innled QR Mobile v0.9.58 - Reference obligatoire : garde-fou APK (point c)

Date : 2026-07-03

Objectif :
- Activer le point c de la campagne References (PO 2026-07-03) : reference obligatoire a
  l'affectation quand le sous-ensemble propose des references.
- Cote APK : garde-fou UX (retour immediat) ; le serveur reste la source de verite.

Version Android :
- versionName 0.9.58
- versionCode 68

Changements Kotlin :
- `MainActivity.kt` (renderProductEditor) : au clic Enregistrer, si le sous-ensemble propose
  des references et qu'aucune n'est choisie, le save est bloque avec « Reference obligatoire :
  choisis une reference pour ce sous-ensemble. » Si le sous-ensemble n'a aucune reference, on
  laisse passer (le serveur tranchera via 409).

Repartition :
- Enforcement reel du point c = BACKEND (socle), demande dans
  `docs/ai/DEMANDE_BACKEND_POINT_C_REFERENCE_OBLIGATOIRE.md` (400 obligatoire / 400 invalide /
  409 aucune reference). L'APK affiche deja ces erreurs (`MobileApiResponseReader`).
- Aucune regle metier critique uniquement cote APK : le garde-fou est un pre-controle UX.

Validations executees pour ce lot :
- `:app:testDebugUnitTest` : OK (29 tests verts).
- `:app:assembleIntranetRelease` + `:app:assembleUltraDebug` : OK.
- `aapt dump badging` intranet : package `com.apsystech.qrscanner`, versionCode 68, versionName 0.9.58.
- `aapt dump badging` ultra-debug : package `com.apsystech.qrscanner.ultradebug`, versionCode 68, versionName 0.9.58-ultra-debug.
- `apksigner verify --verbose` : OK v1 + v2 sur les deux APK, 1 signataire.

Notes :
- Aucun endpoint ni payload modifie ; comportement inchange tant que le sous-ensemble n'a pas de references.
- Verification device recommandee une fois le backend point c actif.

Pack de recette terrain :
- Manifest : `docs/ai/PACK_APK_RECETTE_TERRAIN_2026-07-01.md`.
- Intranet : `app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- Ultra debug : `app/build/outputs/apk/ultraDebug/app-ultraDebug.apk`.
- SHA256 intranet : `46EEA9701AD7F3225A210A9313683C412A1CC1D6709D1B816CC774F3E13AC537`.
- SHA256 ultra-debug : `3BB29DC656EE973219BDDE15E3992796C6C5957290E24C85FFDCAFD687740869`.
