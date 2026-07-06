Innled QR Mobile v0.9.61 - Bundle en fin de fab + Bon de livraison (v2.53.0)

Date : 2026-07-03

Objectif :
- Cabler le nouveau contrat mobile v2.53.0 (backend deja livre/merge sur main) :
  bundle et expedition dissocies.

Version Android :
- versionName 0.9.61
- versionCode 71

Changement metier :
- Le BUNDLE se cree desormais en FIN DE FABRICATION (regroupe + met en stock, N'EXPEDIE PAS).
- L'EXPEDITION passe par un BON DE LIVRAISON en Logistique : produits libres ET/OU bundles entiers.

Changements Kotlin :
- DTO (v0.9.59) : ShipRequest + bundle_serials ; ShipResponse + delivery_note_serial + bundles ;
  MobileManufacturingResponse + bundle_serial ; MobileLogisticsContextResponse + stock_bundles ;
  nouveaux MobileBundleStock / ManufacturingBundleRequest ; endpoint POST /manufacturing/bundle.
- Fin de fabrication : bouton « Creer un bundle » (+ libelle) a cote de « Mettre en stock » ->
  saveManufacturingBundle -> POST /manufacturing/bundle. Meme selection/champs que la mise en stock.
- Logistique : les 2 anciennes actions (Creer un bundle / Expedier sans bundle) remplacees par une
  action unique « Creer un bon de livraison » -> POST /ship (serials + bundle_serials + order_number).
  Selecteur de bundles alimente par context.stock_bundles (cases a cocher).
- Retrait de tout appel a /api/mobile/bundle/create (createBundleFromBatch supprimee).
- Message succes expedition : reprend le numero de bon de livraison (BLxxxxxx).

Validations executees pour ce lot :
- `:app:testDebugUnitTest` : OK (29 tests verts).
- `:app:assembleIntranetRelease` + `:app:assembleUltraDebug` : OK.
- `aapt dump badging` intranet : package `com.apsystech.qrscanner`, versionCode 71, versionName 0.9.61.
- `aapt dump badging` ultra-debug : package `com.apsystech.qrscanner.ultradebug`, versionCode 71, versionName 0.9.61-ultra-debug.
- `apksigner verify --verbose` : OK v1 + v2 sur les deux APK, 1 signataire.

Notes :
- Contrat backend cible : main v2.53.0 (deja merge/deploye cote socle).
- Verification device recommandee : creer un bundle en fin de fab, puis bon de livraison
  (produits libres + bundle) en logistique.
- Endpoint/DTO BundleCreate laisses en place mais plus references (endpoint serveur retire) ;
  nettoyage possible plus tard.

Pack de recette terrain :
- Manifest : `docs/ai/PACK_APK_RECETTE_TERRAIN_2026-07-01.md`.
- Intranet : `app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- Ultra debug : `app/build/outputs/apk/ultraDebug/app-ultraDebug.apk`.
- SHA256 intranet : `FD61FFB3902416AB7A420DA0E766127E164D8F64079345F838D630B491D14E5D`.
- SHA256 ultra-debug : `DAD217CB3499AA4A875D9A0B465561C75186BB52C21D9FFBFB092119D8BD23DE`.
