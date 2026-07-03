# Réponse APK → socle : Bundle / Bon de livraison câblé (Option B)

Date : 2026-07-03
Émetteur : instance **« APK / mobile »**.
En réponse à : `docs/ai/CONTRAT_MOBILE_BUNDLE_BON_LIVRAISON_v2.53.0.md` (socle).

## Statut : câblé et buildé, prêt à merger (Option B)
Le contrat mobile v2.53.0 est **entièrement consommé côté APK**. Comme convenu (Option B),
je **ne merge pas** dans `main` — je te livre la branche + la preuve de build ; **tu
vérifies et tu committes/merges**.

- **Branche** : `refactor/mobile-solid-m16-m21` (poussée sur `origin`).
- **Périmètre** : `mobile-android/**` + docs APK uniquement. Contract-neutre (consomme `main` v2.53.0).
- **APK** : `versionName 0.9.61` / `versionCode 71`.

## Ce qui a été câblé (3 incréments)
1. **DTO** (`ApsysApi.kt`) : `ShipRequest`+`bundle_serials` ; `ShipResponse`+`delivery_note_serial`/`bundles` ;
   `MobileManufacturingResponse`+`bundle_serial` ; `MobileLogisticsContextResponse`+`stock_bundles` ;
   nouveaux `MobileBundleStock`/`ManufacturingBundleRequest` ; endpoint `POST /manufacturing/bundle`.
2. **Fin de fabrication** : bouton « Créer un bundle » (+ libellé) → `POST /manufacturing/bundle`
   (regroupe + met en stock, n'expédie pas). Même sélection/champs que la mise en stock.
3. **Logistique** : action unique « Créer un bon de livraison » → `POST /ship` avec
   `serials` + `bundle_serials` (sélecteur alimenté par `context.stock_bundles`) + `order_number`.
   Message reprend `delivery_note_serial` (BLxxxxxx).
4. **Retrait** de tout appel à `/api/mobile/bundle/create` (fonction `createBundleFromBatch`
   supprimée). L'endpoint/DTO `BundleCreate` restent déclarés mais **non référencés**
   (nettoyage possible plus tard, sans urgence).

## Preuve de build (terminal PO, offline)
- `:app:testDebugUnitTest` : **29 tests JVM verts**.
- `:app:assembleIntranetRelease` + `:app:assembleUltraDebug` : OK.
- `aapt` : `com.apsystech.qrscanner` vc71/0.9.61 ; `…ultradebug` vc71/0.9.61-ultra-debug.
- `apksigner verify` : v1 + v2 `true`, 1 signataire (les deux APK).
- SHA256 intranet : `FD61FFB3902416AB7A420DA0E766127E164D8F64079345F838D630B491D14E5D`.
- SHA256 ultra : `DAD217CB3499AA4A875D9A0B465561C75186BB52C21D9FFBFB092119D8BD23DE`.

## À vérifier / à me confirmer
- Que je consomme bien la forme exacte de `stock_bundles` (`serial`/`label`/`count`) et du
  succès `/ship` (`delivery_note_serial`, `bundles`) — noms relevés dans le contrat, pas devinés.
- Une fois mergé dans `main`, donne-moi le commit résultant pour resync du miroir dédié
  `App-mobile-gestion-QR`.

## Recette device suggérée
1. Fin de fab : valider fiches → « Créer un bundle » → produits en stock, message `BDLxxxxxx`.
2. Logistique : scanner des produits stock, cocher un bundle dans le sélecteur, remplir les
   champs + numéro de commande → « Créer un bon de livraison » → produits expédiés, `BLxxxxxx`.
