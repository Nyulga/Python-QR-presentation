Innled QR Mobile v0.9.53 - Payload affectation produit extrait (M19)

Date : 2026-07-02

Objectif :
- Lot M19 du refactor SOLID mobile (Claude) : isoler la logique de l'ecran produit.
- Sortir la construction du payload `product/save` et la traduction du choix de sous-ensemble hors de `MainActivity.kt`.
- Conserver strictement le payload, les actions et les endpoints admin.

Version Android :
- versionName 0.9.53
- versionCode 63

Changements Kotlin :
- Nouveau `product/ProductAssignmentPayloadBuilder.kt` : construit `SaveProductRequest`. Regles identiques a l'ancien code inline : traduction du choix UI « Creer un nouveau sous-ensemble » vers la valeur API « Creer un nouvel article », emplacement derive du statut (« produit fabrique » -> stock, sinon vide), aucun champ perdu. C'est aussi le point d'insertion prevu pour `reference_id` (lot M20).
- `MainActivity.kt` : `saveProductFromEditor` delegue la construction du payload ; `renderProductEditor` delegue la traduction du choix produit. Aucune action renommee, aucun endpoint modifie.

Perimetre volontairement limite :
- La construction de vues des ecrans produit / serial admin (renderProductEditor, showSerialManageScreen) reste dans MainActivity : c'est de la glue Android (addInput/addButton/...) sans logique metier a proteger. La deplacer sans compilateur local presente un risque eleve pour un gain SOLID faible ; a arbitrer avec Codex si le view-shuffle est souhaite plus tard.

Filet de tests (M21, JVM, offline) :
- `product/ProductAssignmentPayloadBuilderTest.kt` (4 cas : mapping choix, passthrough, emplacement stock, emplacement vide).
- Total suite : 28 tests, `:app:testDebugUnitTest` BUILD SUCCESSFUL.

Comparaison payload avant/apres :
- Le builder reproduit exactement le meme mapping que l'ancien code inline -> JSON `product/save` identique a l'octet. Verrouille par les tests unitaires.

Validations executees pour ce lot :
- `:app:testDebugUnitTest` : OK (28 tests verts).
- `:app:assembleIntranetRelease` + `:app:assembleUltraDebug` : OK.
- `aapt dump badging` intranet : package `com.apsystech.qrscanner`, versionCode 63, versionName 0.9.53.
- `aapt dump badging` ultra-debug : package `com.apsystech.qrscanner.ultradebug`, versionCode 63, versionName 0.9.53-ultra-debug.
- `apksigner verify --verbose` : OK v1 + v2 sur les deux APK, 1 signataire.

Notes :
- Aucun endpoint ni payload modifie (payload identique, verrouille par tests).
- Aucun fichier backend modifie.
- Recette recommandee : edition/affectation produit (scenario 5) + actions corbeille serial admin.

Pack de recette terrain :
- Manifest : `docs/ai/PACK_APK_RECETTE_TERRAIN_2026-07-01.md`.
- Intranet : `app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- Ultra debug : `app/build/outputs/apk/ultraDebug/app-ultraDebug.apk`.
- SHA256 intranet : `E313CACEB662981BACE57DD51E9F52281008E7B1C6DBDA7573EDBA76E37F9E68`.
- SHA256 ultra-debug : `C292F6246C06EA047171E1F83BFACFE4732D47AF901178E7567464156087B7F0`.
