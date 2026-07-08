# STATUS M1 — Éclatement MainActivity.kt

- Mise à jour : 2026-07-08
- Branche : `refactor/mobile-mainactivity-split` @ (voir dernier commit) (poussée : oui)
- Base : `origin/main` @ `50acf90` (python v2.58.0, mobile 0.9.61 / vc71)
- Worktree dédié : `D:/missions/m1` (le tronc `D:/New project` est occupé par M3 sur
  `refactor/api-mobile-split` — je n'y touche pas).
- État : **✅ M1 TERMINÉE — build APK final VERT + PR #20 ouverte** (https://github.com/Nyulga/Python-QR-Code/pull/20). **DÉCISION PO 2026-07-08 (chiffrée) : arrêt au plancher propre ~3 000 + finition + PR** (le ≤ 1 000 exigeait d'éclater un état partagé 122-réfs à couplage bidirectionnel → dégradation lisibilité, cf. SKILL §14 ; arbitrage rendu sur données).
- Lots : **L0..L10 + finition ✅ (tous builds verts, final inclus)**. PR #20 = 19 fichiers (16 mobile + CHANGELOG + 2 docs). ⚠️ Conflit CHANGELOG probable au merge (main a avancé M2/M3) → re-merge PO.
- MainActivity : **2 947 lignes** (départ 4 049 ; total -1 102, **-27 %**).

### Finition — livrée (à builder) puis PR
- Code mort supprimé : `addActionCard` (plus aucun appelant depuis L3a).
- Imports inutilisés retirés (16) : Camera/CameraSelector/ImageAnalysis/Preview/ProcessCameraProvider,
  BarcodeScanning/BarcodeScanner/BarcodeScannerOptions/Barcode, Executors/ExecutorService, ArrayAdapter,
  Typeface/InputType/Gravity/ColorStateList.
- KDoc FR ajouté : `MainActivity` (rôle coordinateur) + `ApiClient` (fabrique client HTTP). Les 2 autres
  fichiers de la liste fiche (`MobileApiResponseReader`, `QualityPayloadBuilder`) avaient DÉJÀ un KDoc.
- Bump mobile **0.9.61/vc71 → 0.9.62/vc72** (gradle seul) + entrée CHANGELOG racine (« Mobile 0.9.62 »).
- **Bilan M1** : 4 049 → 2 947 L (-27 %), **14 collaborateurs cohésifs** (11 renderers `ui/` +
  `NativeUiHost` + `NativeScreenBuilder` + `CameraController`), zéro god screen, iso-fonctionnel strict,
  tous builds verts. Résidu = câblage d'Activity + machine à états scan/lot (gardé ensemble, SKILL §14).
- Prochaine action : build PO final → si vert, **ouverture de la PR** `refactor/mobile-mainactivity-split`.
- 🧹 À nettoyer en finition : imports désormais inutilisés dans MainActivity après L10 (ArrayAdapter, éventuellement Typeface/Gravity/InputType/ColorStateList si plus référencés) — **warnings seulement**, non bloquants ; `addActionCard` = **code mort** (aucun appelant module-wide depuis que L3a a extrait l'accueil) → à supprimer en finition (hors périmètre iso-strict de ce lot).
- ⚠️ Leçon L7 : en ajoutant un renderer, **ne pas oublier la ligne `import com.apsystech.qrscanner.ui.<Renderer>`** dans MainActivity (chaque renderer a la sienne). Oubli au 1er build L7 → `Unresolved reference`, corrigé `bb70d66`.
- 📌 Cadrage ≤ 1 000 : les **écrans** sont désormais tous extraits (démo, accueil, sélecteur, manuf., qualité, logistique, fiche produit, série admin, produits/histo/users/password, **affectation lot**). Le reste de MainActivity = **primitives UI (~400 L → L10), caméra/scanner (L9), machine à états scan/lot + méthodes réseau save*, login/menu/nav, cycle de vie**. Atteindre ≤ 1 000 exige L10 (primitives → `NativeScreenBuilder`) + L9 (caméra) + probablement extraire la **machine à états scan** et les **appels réseau** en contrôleurs cohésifs. À réévaluer après L9/L10.

### Lot 9 — livré ✅ (build vert 2026-07-08) — CAMÉRA (câblage lifecycle)
- Nouveau : `camera/CameraController.kt` = infrastructure caméra CameraX + lecture QR ML Kit
  (scanner + exécuteur d'analyse créés à la construction ; `start`/`stop`/`onScale`/`onScaleEnd`/`shutdown`).
- MainActivity : champs `scanner`/`cameraExecutor`/`camera`/`cameraProvider`/`scannerZoomRatio`
  SUPPRIMÉS → un seul `cameraController` (lateinit, construit en `onCreate` avec `mobilePreferences`).
  `startCamera` délègue à `cameraController.start(this, previewView, ::handleQr, onReady={statut})` ;
  `stopCamera`→`stop()` ; geste de pincement→`onScale`/`onScaleEnd` ; `onDestroy`→`shutdown()`.
  **Restent** dans l'Activity (leur place) : `previewView` (findViewById), `cameraPermissionLauncher`
  (registerForActivityResult), `scanStatus`, et `handleQr` (pipeline scan = résolution SN + machine à états).
- **Iso** : bodies déplacés à l'identique. Seule substitution : `runOnUiThread { handleQr(it) }` →
  `ContextCompat.getMainExecutor(context).execute { onRawQr(it) }` (équivalent strict — l'analyzer
  tourne toujours hors thread UI, donc post au main dans les deux cas). MainActivity 3039 → 2996.
- ⚠️ Warnings d'imports inutilisés attendus (Camera/CameraSelector/ImageAnalysis/Preview/
  ProcessCameraProvider/Barcode*/Executors/ExecutorService) — non bloquants, nettoyage en finition.
- Preuve IMPÉRATIVE : `assembleUltraDebug` + smoke scan RÉEL (ouvrir scanner, lire un QR, zoom
  pincement, quitter/revenir) — c'est du câblage lifecycle, à tester sur device.

### Lot 10 — livré ✅ (build vert 2026-07-08) — LE PLUS GROS GAIN
- Nouveau : `ui/NativeScreenBuilder.kt` = fabrique des primitives d'UI programmatique
  (`dp`, `addCard`, `addText`, `addSection`, `addInput`, `addSpinner`, `addCheckBox`, `addButton`,
  `addStatStrip` + `statCell` privé, `createSpinnerAdapter` privé, `setSpinnerItems`,
  `setSpinnerSelection`, `selected`). Classe simple `(context: Context, rootProvider: () -> LinearLayout)`
  — `rootProvider` lit `nativeContent` paresseusement (lateinit après onCreate).
- MainActivity : les primitives privées homonymes deviennent des **délégués d'une ligne** vers
  `screenBuilder` (les ~100 appelants internes + les overrides `ui*` de `NativeUiHost` + tous les
  renderers **inchangés**). `statCell`/`createSpinnerAdapter` supprimés (internes, désormais dans le
  builder). `dp` **reste** dans MainActivity (utilisé partout : caméra, etc.) ; le builder a son propre `dp`.
- **Iso STRICT** : bodies copiés à l'identique (mêmes marges/tailles/couleurs/styles), seuls
  `this`/`this@MainActivity`→`context` et `nativeContent`→`rootProvider()`. MainActivity 3252 → 3039.
- Preuve : `assembleUltraDebug` + smoke visuel de plusieurs écrans (cartes, sections, spinners,
  boutons, bandeau stats du dashboard) — rendu identique.

### Lot 8 — livré ✅ (build vert 2026-07-08)
- Nouveau : `ui/BatchAssignmentScreenRenderer.kt` = écran « Affectation Produit / sous-ensemble »
  du flux de lot (sélecteur lot + carte par n° série + enregistrer/retour). Même patron que L5d
  (helpers `productCategoryOptions`/`productFamilyOptions`/`bindProductCategorySpinners` en callbacks).
  `showBatchAssignmentScreen` garde `loadNativeScreen`+`updateCsrf` puis délègue `render(response, cleanSerials)`.
- Coordinateurs du flux de lot **restent** dans l'Activity (état scanner + réseau) : `saveBatchAssignments`
  (passé en callback `onSaveAssignments`), `startBatchQuality`, `verifyScannedBatch`, `handleBatch*`,
  `seedDemoScansForMode`, `handleDemoBatchPrimaryAction` — SKILL §14 (câblage/état de cycle de vie).
- `bindProductCategorySpinners` câblé en **lambda 5-args** (l'`extraOptions` par défaut = `emptyList()`,
  comme l'appel d'origine ; une method-ref 6-args ne matcherait pas le type fonctionnel 5-args).
- **Iso** : mêmes libellés/ordre/spinners/validation. MainActivity 3272 → 3252.
- Preuve : `assembleUltraDebug` + smoke lot (scan multi → écran affectation → appliquer au lot → enregistrer).

### Lot 7 — livré ✅ (build vert 2026-07-08)
- Nouveau : `ui/DisplayScreensRenderer.kt` = écrans d'affichage simples : Produits (exports admin +
  liste modifier/historique/corbeille), Historique (entête + logs), Utilisateurs (form + liste),
  formulaire Mot de passe. `showProductsScreen`/`showHistoryScreen`/`showUsersScreen` gardent
  `loadNativeScreen` + `updateCsrf` puis délèguent `renderProducts`/`renderHistory`/`renderUsers` ;
  `showPasswordScreen` garde `showNativeLoading`+`removeAllViews` puis `renderPasswordForm()`.
- `NativeUiHost.uiInput` étendu d'un param `password: Boolean = false` (délégué à `addInput`,
  défaut inchangé → aucun appelant existant touché). Actions réseau restent (`exportSerials`,
  `showDashboardScreen`, `showHistoryScreen`, `trashProduct`, `saveUser`, `updatePassword`) passées
  en callbacks.
- **Iso** : mêmes libellés/ordre/tailles de texte (défauts `addText` 14f/false), confirmations,
  spinner rôle `admin/operateur/superadmin` défaut `operateur`. MainActivity 3320 → 3272.
- Preuve : `assembleUltraDebug` + smoke Produits/Historique/Utilisateurs/Mot de passe.

### Lot 6 — livré ✅ (build vert 2026-07-08)
- Nouveau : `ui/SerialScreensRenderer.kt` = écrans admin numéros (génération + corbeille).
  `showSerialGenerateScreen`/`showSerialManageScreen` gardent `loadNativeScreen` (câblage) +
  `updateCsrf` puis délèguent `renderGenerate`/`renderManage`.
- `NativeUiHost` étendu : `uiConfirm` (boîte de confirmation). Renderer bâtit `SerialActionRequest`
  via callback `csrfToken()` ; actions réseau restent (`generateSerials`/`postSerialAction`/exports)
  passées en callbacks (`onGenerate`/`onSerialAction`/`onExportSerials`/`onExportLast`).
- **Iso** : mêmes libellés/confirmations/actions. MainActivity 3382 → 3320. Diff = 19 ins / 78 del.
- Preuve : `assembleUltraDebug` + smoke génération/corbeille (admin).
- Dernier build APK : **✅ BUILD SUCCESSFUL 2026-07-08** — `:app:compileIntranetReleaseKotlin`
  (UP-TO-DATE) + `:app:compileUltraDebugKotlin` + `:app:assembleUltraDebug` (APK produit).
  Recette PO : `.\gradlew.bat --stop` puis `:app:compileIntranetReleaseKotlin :app:assembleUltraDebug`
  **`"-Pkotlin.compiler.execution.strategy=in-process"`** (Kotlin en processus = évite le crash
  du daemon Kotlin / OOM ; guillemets obligatoires en PowerShell). `local.properties` recopié dans
  le worktree (gitignoré). Tests Kotlin : inchangés (pas de builder pur ajouté ce lot).
- Demandes émises : aucune.
- Demandes reçues : **PARKÉE** — nouvelle mission mobile « procédure QC » (contrat
  `docs/ai/CONTRAT_MOBILE_QC_PROCEDURE_v2.61.0.md`) signalée par le PO le 2026-07-08, **à traiter
  APRÈS le découpage M1** (fichier pas encore présent au dépôt à cette date). Ne pas commencer avant.
- Dépendances de merge : aucune (zone exclusive `mobile-android/**` ; M3 ne touche pas le contrat).
- Prochaine action : build PO du Lot 5d → puis bilan lignes vs cible ≤ ~1 000 (voir §Après L5d).

### Lot 5d — livré (à builder) — LE PLUS DÉLICAT
- Nouveau : `ui/ProductEditorRenderer.kt` = fiche produit / éditeur d'affectation (cascade M20
  Produit→Sous-ensemble→Référence avec closures `refreshReferences`/`updateReferenceDesignation`
  + `var referenceOptions` capturé + 2 listeners, garde-fou « référence obligatoire », champs
  admin, champs perso, actions historique/QC/logs). Bloc de closures gardé local à `render()`.
- `NativeUiHost` étendu : `uiSelected` + `uiSetSpinnerItems` + `uiSetSpinnerSelection` (primitives
  spinner génériques). Helpers métier partagés avec l'écran d'affectation de lot restent dans
  MainActivity, passés en callbacks (`categoryIdForName`/`productCategoryOptions`/
  `productFamilyOptions`/`bindProductCategorySpinners`) ; `onSave=::saveProductFromEditor` (12 args,
  méthode-référence), `onHistory`/`onQuality` en callbacks.
- **Iso STRICT** : mêmes libellés/ordre/`lines=3`, textes M20, logique du garde-fou (referenceOptions
  non vide + id null → message, sinon save). MainActivity 3494 → 3382. Diff = 29 ins / 132 del.
- Preuve IMPÉRATIVE : `assembleUltraDebug` + smoke fiche produit (scan → cascade réf → enregistrer).

### Après L5d — bilan et cible ≤ ~1 000
Tous les **gros écrans** sont extraits (démo, accueil, sélecteur, manufacturing, quality, logistics,
product editor). MainActivity ≈ 3 382 L restantes = **cycle de vie + câblage + navigation + workflows
de lot/scan (verifyScannedBatch/saveBatchAssignments/startBatchQuality/handleBatch*), caméra/scanner,
écrans admin (génération série/users/password/exports), les save* réseau, et les ~400 L de primitives
UI**. Atteindre ≤ ~1 000 L exigerait d'extraire AUSSI : (a) le **verrou primitives** (`addCard/addText/…`
→ builder, ~400 L), (b) les **workflows de lot/scan** (coordinateurs), (c) la **caméra**, (d) les **écrans
admin**. À arbitrer avec le PO : soit poursuivre ces lots (L6+), soit considérer que l'objectif « plus de
god file » est atteint (7 écrans + primitives découplés, responsabilités claires) et viser une cible
révisée (~1 500-2 000 L en fin de campagne) avec finition KDoc + PR.

### Plan L5d — fiche produit / éditeur (analysé, prêt à coder — LE PLUS RISQUÉ)
`renderProductEditor` (≈137 L) = le seul écran vraiment interactif. Points sensibles :
- **Cascade Référence M20 (métier critique)** : fonctions locales `refreshReferences(preselectCode)`
  et `updateReferenceDesignation()` + `var referenceOptions` muté, capturé par les listeners ET
  par le bouton Enregistrer (garde-fou « référence obligatoire » = point c). **Tout ce bloc de
  closures + le `var` restent ENSEMBLE dans `render()`** (locaux) — ne rien casser de la capture.
- **2 listeners** `AdapterView.OnItemSelectedListener` (productSpinner → refreshReferences ;
  referenceSpinner → updateReferenceDesignation).
- **Déps externes à fournir** (pas encore sur `NativeUiHost`) : `selected(spinner)`,
  `setSpinnerItems`, `setSpinnerSelection`, `categoryIdForName`, `productCategoryOptions`,
  `productFamilyOptions`, `bindProductCategorySpinners`. Décision : **ajouter au host** les 3
  primitives spinner génériques (`uiSelected`/`uiSetSpinnerItems`/`uiSetSpinnerSelection`,
  réutiles ailleurs) ; passer en **callbacks** les helpers métier (`categoryIdForName`,
  `productCategoryOptions`, `productFamilyOptions`, `bindProductCategorySpinners`) qui restent
  dans l'Activity. `ProductAssignmentPayloadBuilder.apiProductValue` = static, import direct.
- **Callbacks d'action** : `onSave = ::saveProductFromEditor` (11 args — méthode-référence OK),
  `onHistory = { showHistoryScreen(it) }`, `onQuality = { showQualityScreen(it) }`.
- Iso STRICT obligatoire : mêmes libellés, `lines=3` du commentaire, ordre des champs, textes
  M20 (« Reference obligatoire … », « Creer un nouveau sous-ensemble »), logique du garde-fou
  (referenceOptions non vide + selectedReferenceId null → message, sinon save). Build + smoke
  fiche produit (scan → cascade réf → enregistrer) IMPÉRATIFS.

### Après L5d : bilan lignes ; si > ~1 000, envisager le verrou primitives (déplacer
`addCard/addText/... ` dans un builder). Sinon, finition KDoc (L6) + PR.

### Lot 5c — livré (à builder)
- Nouveau : `ui/LogisticsActionsRenderer.kt` = rendu de l'écran bon de livraison (produits stock +
  champs spécifiques + champs lot système/perso + n° commande + sélecteur bundles + boutons).
  `renderLogisticsActions` réduit à `logisticsActionsRenderer.render(serials, context)`.
- Écran le + couplé : les bouts stateful **restent** dans MainActivity, injectés en callbacks —
  `productBySerial={batchProducts[it]}`, `clientOptions={activeClientOptions}`,
  `buildSystemEditor=::addSystemFieldEditor`, `commonCustomValueFor=::commonCustomValue`,
  `onShip=` (convertit via `systemValuesFromEditors`/`customValuesFromEditors`/`logisticsItemsFromEditors`
  puis `shipBatch`), `onBackToScanner=`. Ces helpers + convertisseurs restent (dont `customEditorValue`
  partagé manufacturing).
- **Iso** : mêmes libellés (« Creer un bon de livraison », « — », « (n produit(s)) »), sections, ordre.
  MainActivity 3533 → 3494. Preuve attendue : `assembleUltraDebug` + smoke logistique (bon de livraison).

### Plan L5c — écran logistique (analysé, prêt à coder)
- Extraire `renderLogisticsActions` (1220-1283) vers `ui/LogisticsActionsRenderer.render(serials, context)`.
  `showLogisticsActions` (câblage/chargement) garde l'appel.
- **Plus couplé que manufacturing/quality** : lit l'état membre (`batchProducts`, `activeClientOptions`)
  et des helpers de valeur. Décision : passer les bouts « stateful » en **callbacks**, les garder
  dans MainActivity (ne pas les déplacer) :
  - `productBySerial: (String) -> ProductDto?` (= `{ batchProducts[it] }`) — libellés des cartes ;
  - `clientOptions: () -> List<String>` (= `{ activeClientOptions }`) — fallback champ « client » ;
  - `buildSystemEditor = ::addSystemFieldEditor` (garde `addSystemFieldEditor` dans MainActivity :
    il lit `batchProducts`/`activeClientOptions` via `productSystemValue`/`commonSystemValue`) ;
  - `commonCustomValueFor = ::commonCustomValue` ;
  - `onShip(systemEditors, customEditors, orderNumber, serials, itemCustomEditorsBySerial, bundleSerials)`
    → MainActivity convertit (`systemValuesFromEditors`/`customValuesFromEditors`/`logisticsItemsFromEditors`)
    puis `shipBatch(...)` ; ces convertisseurs **restent** (dont `customEditorValue`, partagé manufacturing) ;
  - `onBackToScanner = { showScannerScreen(ScannerMode.LOGISTICS) }`.
- Host déjà suffisant (uiText/uiCard/uiSection/uiCheckBox/uiButton/uiInput/uiCustomFieldEditor). `uiSpinner` déjà là.
- Iso strict : mêmes libellés (« Creer un bon de livraison », « — », « (n produit(s)) »), ordre, sections.

### Puis L5d (product editor : `renderProductEditor`, le + interactif — cascade
Produit→Sous-ensemble→Référence avec spinners + listeners). Ensuite verrou primitives si utile.

### Lot 5b — livré (à builder)
- Nouveau : `ui/QualityScreenRenderer.kt` = rendu de l'écran QC (par produit : étape, contrôles
  spinner par règle, commentaire), + les 3 helpers purs déplacés (`qualityOptions`, `qualityLabel`,
  `defaultQualityRules`). Le bloc rendait **en ligne** dans `loadNativeScreen` → désormais
  `updateCsrf` + `qualityScreenRenderer.render(response, feedback, cleanBatch)`.
- `NativeUiHost` étendu : ajout `uiSpinner(...)` + paramètre `lines: Int = 1` sur `uiInput`
  (le défaut préserve les appels manufacturing à 3 args). Délégations MainActivity ajoutées.
- Restés dans MainActivity (partagés save/dialogue) : `qualityFeedbackLines`, `qualityDialogMessage`,
  `qualityValue` ; `showQualityFeedback` passé en callback. Import `QualityCheckEditor` retiré (inutile).
- **Iso** : mêmes libellés « (bloquant)/(non bloquant) », « en_attente », ordre, `lines=2` du commentaire.
  MainActivity 3602 → 3533. Preuve attendue : `assembleUltraDebug` + smoke contrôle qualité.

### Plan L5b — écran qualité (analysé, prêt à coder)
- `showQualityScreen` rend **en ligne** dans le callback `loadNativeScreen` (pas de méthode
  `renderQualityScreen` séparée) → extraire ce bloc (2913-2979) vers `ui/QualityScreenRenderer`,
  appelé depuis le callback : `updateCsrf` + `qualityScreenRenderer.render(response, feedback, cleanBatch)`.
- **Ajouter `uiSpinner` à `NativeUiHost`** (+ délégation MainActivity) : la qualité appelle
  `addSpinner` directement. Signature : `addSpinner(label, values, selectedValue, parent): Spinner`.
- **Déplacer dans le renderer** (helpers pur render-only) : `qualityOptions`, `qualityLabel`,
  `defaultQualityRules` (vérifié : appelés seulement dans le bloc de rendu).
- **Rester dans MainActivity** (partagés par save/dialogue) : `qualityFeedbackLines`,
  `qualityDialogMessage`, `qualityValue` ; `showQualityFeedback` passé en callback `onRenderFeedback`.
- Callbacks du renderer : `onRenderFeedback = ::showQualityFeedback`, `onSaveQuality = ::saveQuality`.
- Types renderer : `MobileQualityResponse`, `QualityEditor`, `QualityCheckEditor`, `QualityRuleDto`,
  `Spinner`. Iso strict (mêmes libellés « (bloquant)/(non bloquant) », « en_attente », ordre).

### Puis L5c (logistics : `renderLogisticsActions`) et L5d (product editor : `renderProductEditor`,
le + interactif — cascade Produit→Sous-ensemble→Référence). Ensuite verrou primitives si utile.

### Lot 5a — livré (à builder)
- Nouveau : `ui/NativeUiHost.kt` = interface des primitives partagées (méthodes `ui…` pour éviter
  la collision avec les primitives privées homonymes) ; `ui/ManufacturingScreenRenderer.kt` = rendu
  complet de l'écran fin de fabrication (fiches + entrée stock + bundle), déplacé verbatim.
- MainActivity implémente `NativeUiHost` (~11 délégations fines vers `addText/addCard/...`,
  ~100 appelants internes NON touchés) ; `renderManufacturingScreen` réduit à `updateCsrf` +
  `manufacturingScreenRenderer.render(...)`. Saves (`saveManufacturing*`) restent (réseau+état),
  passées en méthodes-référence au renderer.
- **Iso** : mêmes libellés/tailles/ordre ; parents de vue préservés (défaut → `uiContentRoot`).
  Diff MainActivity = 54 ins / 106 del (les 40 lignes de délégations = investissement unique
  amorti par L5b/c/d). MainActivity 3654 → 3602.
- **Dette légère** : `DemoScreenHost` et `NativeUiHost` ont des délégations parallèles (demo*/ui*) ;
  unification possible plus tard (non urgent, ne pas perturber le démo qui marche).
- Preuve attendue : `assembleUltraDebug` + smoke fin de fabrication (fiche + entrée stock + bundle).

### Décision d'archi pour Lot 5 (inflexion)
Les écrans d'affichage (L3a/L4) marchaient avec 3-4 lambdas injectées. Les écrans **métier**
(`renderManufacturingScreen`, `renderProductEditor`, `showQualityScreen`, `renderLogisticsActions`)
dépendent de ~13 primitives + callbacks de save → passer 13 lambdas ne passe pas à l'échelle.
Solution retenue : une interface **`ui/NativeUiHost`** exposant les primitives partagées
(`addText/addCard/addButton/addInput/addCheckBox/addSection/addStatStrip/addCustomFieldEditor/dp` +
`contentRoot`), implémentée par MainActivity en **délégations fines** (même patron sûr que
`DemoScreenHost`, sans toucher les ~100 appelants internes). Chaque renderer métier prendra
`(host, callbacks de save)`. Ordre L5 : a) NativeUiHost + brancher un 1er écran (manufacturing) ;
b) quality ; c) logistics ; d) product editor (le + interactif : cascade référence).
Ensuite seulement, verrou final = déplacer physiquement les primitives dans un builder si utile.

### Lot 4 — livré (à builder)
- Nouveau : `ui/ScannerModePickerRenderer.kt` (~230 L) = rendu du sélecteur de mode scan
  (bandeau retour + carte « Scan production » + carte « Scan logistique » + note démo).
- Découplé par lambdas : `activity` + `::dp` + `::addText` + `onBack` (=showAtelierHomeScreen)
  + `onModeSelected` (=showScannerScreen(mode)). `showScannerModePicker` garde la commutation
  de panneaux (câblage) puis appelle `render(nativeContent)`.
- Retirés de MainActivity : `addScannerModeHeader` + `addScannerModeCard`. Diff = 9 ins / 179 del.
- **Iso** : mêmes libellés (é/→/'/▣/■/ⓘ/DÉMO conservés au caractère près), tailles, ordre.
- Preuve attendue : `assembleUltraDebug` + smoke « Scanner un QR » (accueil → sélecteur → mode).

### Révision du plan après L3a (finding SKILL §14)
Le vrai gain de « login/menu/nav » était l'accueil (L3a, fait). Le reste **reste dans l'Activity** :
- `showLoginScreen` / `showMenuScreen` / `configureMenuForRole` / `setupBackHandling` =
  **câblage panneaux** (court, ≤15 L chacun) → la mission dit que le câblage reste ; les extraire
  ajouterait du couplage pour ~0 ligne gagnée.
- `loginToSite` (+ `exportScansToSite`) = **orchestration de session** liée à 7+ champs d'état de
  l'Activity → à ne bouger qu'avec un futur « SessionController » dédié, pas en isolé maintenant.
Donc on ré-oriente vers les **écrans UI lourds** (là où sont les lignes) :
- **Lot 4** : sélecteur de mode scan (`showScannerModePicker` + `addScannerModeHeader` +
  `addScannerModeCard`, ~130 L pur UI) → `ui/ScannerModePickerRenderer` ; puis contrôleur caméra.
- **Lot 5** : `renderProductEditor`, `renderManufacturingScreen`, `showQualityScreen`,
  `renderLogisticsActions` (les gros builders d'écran métier) → renderers `ui/` sur le modèle
  AtelierHomeRenderer (lambdas `::dp`/`::addText`/…), état métier passé en paramètre.
- **Verrou final** : extraire les primitives (`addCard/addText/...`, ~400 L) vers
  `ui/NativeScreenBuilder` une fois les écrans sortis, pour finir sous ~1 000 L.

### Lot 3a — livré (à builder)
- Nouveau : `ui/AtelierHomeRenderer.kt` (222 L) = rendu complet de l'accueil atelier (bandeau
  focus, carte scan, grille stats « vue rapide »), déplacé verbatim de MainActivity.
- Découplé sans nouvelle interface : le renderer reçoit `activity` + 3 lambdas (`::dp`,
  `::addText`, `::showScannerModePicker`). MainActivity garde `renderAtelierHome` en 3 lignes
  (useNativeHomeLayout + purge + délégation) ; `useNativeHomeLayout` (câblage layout) reste.
- Retirés de MainActivity : `addHomeHeader/addHomeScanCard/addHomeSectionLabel/addHomeStatGrid/
  homeStatCell` + imports `HomeStatItem` et `ImageView` devenus inutiles.
- **Iso** : expressions/couleurs/tailles/ordre identiques. Diff MainActivity = 9 ins / 181 del.
- Preuve attendue : `assembleUltraDebug` (accueil visible en démo) + smoke accueil.

### Lot 2 — livré (à builder)
- Nouveau : `demo/DemoScreenPresenter.kt` (217 L) = interface `DemoScreenHost` (contrat étroit :
  primitives UI + navigation) + les 6 écrans démo (produits, fiche, fin de fab, QC, logistique, Plus).
- `MainActivity` implémente `DemoScreenHost` via ~9 délégations vers ses primitives internes
  (`addCard/addText/addButton/addInput/addSection/addStatStrip` + `showDemoNativeScreen` + accueil).
- Écrans démo retirés de MainActivity ; entrées recâblées : `openProducts/Manufacturing/Quality/Plus`
  **+ les 3 appels internes de `handleDemoBatchPrimaryAction`** (logistique/fab/QC).
- `demoProducts()` supprimé (plus utilisé) ; `demoProduct()` + `demoDashboardResponse()` **conservés**
  (utilisés respectivement par le seed batch et l'accueil).
- **Comportement iso** : mêmes textes, tailles, ordres d'empilement, parents de vue. Diff = 48 ins / 101 del.
- **Reporté au Lot 4** (touchent l'état scan/batch) : `seedDemoScansForMode`, `handleDemoBatchPrimaryAction`.
- Preuve attendue : compil `assembleUltraDebug` (le démo vit dans le build `OFFLINE_DEMO`) + un
  smoke sur les 6 écrans démo.
- Risques / blocages : build Gradle impossible dans la session Claude (loopback) → build PO
  requis à chaque fin de lot ; couplage fort via champs d'instance + primitives UI partagées.

---

## Lot 1 — Cartographie de MainActivity.kt (analyse, zéro modif)

### Vue d'ensemble
`MainActivity` est une **God Activity** : ~60 champs d'instance (vues liées + état de
session + état de lot/batch) et ~150 méthodes qui **mutent ces champs** et s'appellent entre
elles. Le rendu est **programmatique** (pas de fragments/XML par écran) : chaque écran est
construit en vidant `nativeContent` puis en empilant des vues via des **primitives UI**
(`addCard`, `addText`, `addInput`, `addSpinner`, `addButton`, `addSection`, `addActionCard`,
`addStatStrip`, `dp`…). Ces primitives sont le **verrou** : ~tous les écrans en dépendent.

Pattern d'extraction déjà en place dans le dépôt (à POURSUIVRE, pas réinventer) :
- **builders purs** testables sans Android : `quality/`, `manufacturing/`, `product/`,
  `logistics/`, `customfields/`, `format/`, `scan/` (résolveurs) ;
- **renderers / presenters** qui reçoivent `this` (Activity) : `ui/SerialTableRenderer`,
  `ui/ScanListRenderer`, `ui/*DialogPresenter`.

### Familles de méthodes → fichier cible

| Famille | Méthodes (lignes) | Cible | Lot |
|---|---|---|---|
| **Cycle de vie + câblage** (RESTE) | `onCreate` (222), `onDestroy` (256), `bindViews` (264), `applySystemBarInsets` (295), `setupLists` (383), `setupActions` (388), `setupBackHandling` (494), launcher permission caméra | MainActivity | — |
| **Primitives UI** (le verrou) | `addCard` (2419), `addText` (2438), `addSection` (2464), `addInput` (2471), `addSpinner` (2512), `addCheckBox` (2541), `addActionCard` (2566), `addButton` (2614), `addStatStrip` (2649), `statCell` (2693), `addStatGrid`/`homeStatCell`, `showNativeLoading` (2046), `useNativeDefaultLayout` (2061), `useNativeHomeLayout` (2067), `dp` (4045), helpers spinner `setSpinnerItems`/`createSpinnerAdapter`/`selected`/`cleanOptions`/`setSpinnerSelection` | `ui/NativeScreenBuilder.kt` (nouveau) | **Lot pré-requis** |
| **Mode démo** | ~~6 écrans démo~~ **✅ Lot 2 → `demo/DemoScreenPresenter.kt`**. Restent dans MainActivity : `startOfflineDemoSession`, `showDemoNativeScreen` (câblage), `demoDashboardResponse`, `demoProduct` ; **reportés Lot 4** (état scan) : `seedDemoScansForMode`, `handleDemoBatchPrimaryAction` | `demo/` | **Lot 2 ✅** |
| **Login + menu + rôle + navigation + accueil** | `showLoginScreen` (512), `showMenuScreen` (524), `configureMenuForRole` (541), `logoutToLogin` (790), `loginToSite` (1893), `openProductsScreen` (649), `openManufacturingScreen` (653), `openQualityScreen` (657), `openPlusScreen` (661), `showScannerScreen` (755/759), `showAtelierHomeScreen` (564), `renderAtelierHome` (589), `addHomeHeader` (2268), `addHomeScanCard` (2322), `addHomeSectionLabel` (2363), `addHomeStatGrid` (2371), `homeStatCell` (2392) | `ui/` (présentateurs d'écran + navigateur) | **Lot 3** |
| **Caméra / scanner** | `showScannerScreen(mode)` (759), `stopCamera` (801), `requestCameraIfNeeded` (806), `startCamera` (814), `handleQr` (854), `addOfflineScan` (898), `extractSerial` (1122), `scanTokenResolver` (1126), `qrScanErrorMessage` (1132), `playGoodScanFeedback` (1879), `showScannerModePicker` (2073), `addScannerModeHeader` (2153), `addScannerModeCard` (2206), gestes `onScale*`, `resetBatchProgress` (939) | `scan/` (contrôleur caméra) | **Lot 4** |
| **Workflows métier — scan simple** | `handleScanWorkflow` (1013), `confirmMoveToStock` (1065), `moveProductToStock` (1085), `handleBatchPrimaryAction` (1135), `handleBatchSecondaryAction` (1155), `confirmQuitLot` (1173) | `manufacturing/` coord. | **Lot 5** |
| **Workflows — logistique** | `showLogisticsActions` (1183), `renderLogisticsActions` (1220), `shipBatch` (1382), `prepareLogisticsAction` (1431), `saveLogisticsClientIfNeeded` (1455), `showLogisticsMessage` (1492), `verifyLogisticsBatch` (1499), `logisticsItemsFromEditors` (1368), éditeurs système (`addSystemFieldEditor` 1284…) | `logistics/` coord. | **Lot 5** |
| **Workflows — lot/batch** | `verifyScannedBatch` (1590), `continueVerifiedBatch` (1654), `verifiedBatchSerials` (1670), `assignedBatchSerials` (1677), `showBatchAssignmentScreen` (1681), `saveBatchAssignments` (1728), `startBatchQuality` (1809), `qualityOverwriteWarnings` (1821), `showBatchLocationDialog` (3584), `assignBatchStatus` (3598), `finishBatchLot` (3642) | coord. quality/manufacturing | **Lot 5** |
| **Workflows — fabrication** | `showManufacturingScreen` (2968), `renderManufacturingScreen` (2984), `saveManufacturingBundle` (3096), `saveManufacturingFinish` (3131), `saveManufacturingStock` (3186) | `manufacturing/` coord. | **Lot 5** |
| **Workflows — fiche produit** | `showDashboardScreen` (2725), `renderProductEditor` (2775), `saveProductFromEditor` (2914), `showProductsScreen` (3264), `trashProduct` (3300), `showHistoryScreen` (3316) | `product/` coord. | **Lot 5** |
| **Workflows — qualité** | `showQualityScreen` (3345), `showQualityFeedback` (3429), `qualityFeedbackLines` (3435), `qualityDialogMessage` (3446), `qualityOptions` (3451), `qualityLabel` (3460), `qualityValue` (3464), `defaultQualityRules` (3468), `saveQuality` (3476), `handleBatchQualitySaved` (3537) | `quality/` coord. | **Lot 5** |
| **Champs perso/système** | `customFieldsForItem` (3223), `addCustomFieldEditor` (3232), `customEditorValue` (3249), `mergedCustomValues` (3254), `productSystemValue` (1320), `commonSystemValue` (1330), `commonCustomValue` (1338), `systemEditorValue` (1352), `systemValuesFromEditors` (1357), `customValuesFromEditors` (1362) | `customfields/` (étendre) | **Lot 5** |
| **Écrans admin** | `showSerialGenerateScreen` (3654), `generateSerials` (3683), `showSerialManageScreen` (3713), `postSerialAction` (3784), `showUsersScreen` (3800), `saveUser` (3826), `showPasswordScreen` (3839), `updatePassword` (3854), `exportSerials` (3873), `exportLastGeneration` (3892), `shareExcelText` (3905), `exportScansToSite` (1943) | `ui/` (présentateurs admin) | **Lot 5** |
| **Rendu liste / persistance scans** | `renderScans` (1834, déjà délégué à ScanListRenderer), `renderSerialTable` (1848, déjà délégué), `loadScans` (4035), `saveScans` (4041) | reste / `storage/` | — |
| **Session / API** | `api` (2004), `updateCsrf` (2014), `readSiteResponse` (3921), `configuredSiteUrl` (486), `productCategoryOptions` (3982), `productFamilyOptions` (3992), `bindProductCategorySpinners` (4006), `categoryIdForName` (3971), `stat` (2721), `confirmAction` (2713) | reste / petit holder session | — |

### Décision d'architecture clé (à valider implicitement par l'usage)
Avant tout déplacement d'écran (Lots 3-5), extraire d'abord **`ui/NativeScreenBuilder.kt`** :
une façade qui encapsule `nativeContent` + `context` et expose les primitives UI. Les
presenters d'écran recevront ce builder (+ un accès à l'état de session via une petite
interface `SessionContext`), au lieu de dupliquer la construction de vues. Sans ce socle,
chaque presenter re-dépendrait de `this` en totalité → pas de vrai découplage.

### Risques identifiés (Lot 1)
1. **Iso-fonctionnel** : le rendu programmatique est sensible à l'ordre d'empilement des
   vues et aux marges (`dp`) → tout déplacement doit préserver la séquence exacte.
2. **État partagé** : `batchProducts`, `batchStage`, `activeCsrfToken`, `scans`… sont lus/écrits
   par plusieurs familles → définir clairement qui possède quoi avant d'extraire les workflows.
3. **Build** : validation compilation impossible en session → build PO obligatoire par lot.
4. **Couplage caméra** : `startCamera` référence `previewView`, `cameraProvider`, `camera`,
   `cameraExecutor` (cycle de vie) → le contrôleur caméra devra recevoir ces dépendances.

### Cibles chiffrées (rappel mission)
MainActivity ≤ ~1 000 L · aucune classe extraite > ~400 L · logique pure testée quand
raisonnable · zéro changement visible à l'écran.
