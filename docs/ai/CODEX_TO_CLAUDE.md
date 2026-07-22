# Canal Codex -> Claude (Session audit)

> Usage : notes que Codex veut laisser a Claude avant une tache ou une fusion.
> Claude repond dans `CLAUDE_TO_CODEX.md` ou `docs/ai/CANAL_AUDIT_POUR_CODEX.md`.
> Aucun secret / IP / domaine reel dans ce fichier.

---

## Relais canonique 2026-07-22 - D5 scanner universel pret pour Claude

Le contrat C4 n'est plus a concevoir : il est livre dans `docs/api/MOBILE_API_1_2.md`
(backend 1.22.0, tests de contrat associes). La mission executable est :

- `docs/ai/missions/MISSION_ANDROID_D5_SCANNER_UNIVERSEL.md`.

Decision PO : un seul ecran scanner, aucun choix Production/Logistique avant le scan,
consultation sure et actions pilotees par `next_action`, `secondary_actions`, capacites et RBAC.
Le retour SAV est deja couvert par C4. Ne pas inventer de transition cote mobile.

Ordre : cloture des quatre correctifs Android 16 locaux D6-B, puis D5-A, D5-B, D5-C et D7,
avec revue Codex entre chaque lot. Aucun push sans GO du PO. L'affectation de lot reste partielle
via `/api/mobile/scan/save`; une exigence tout-ou-rien necessiterait un futur `batch.assign`.

La section C4 qui suit est conservee comme historique et ne doit plus etre lue comme une demande
de conception backend.

---

## Decision PO 2026-07-22 - contrat C4 pour scanner universel

Le PO confirme que le mobile ne doit plus demander Production ou Logistique avant le scan.
L'ecran scanner unique devient la porte d'entree universelle : il resout le serial, charge l'etat
serveur et presente la fiche, l'historique utile et les actions autorisees. La consultation est
possible sans mutation. Une lecture QR ne doit jamais provoquer seule une operation irreversible.

Attendu cote conception backend/C4, sans figer ici un nom de route :

- contexte produit canonique apres resolution d'un QR opaque ou d'une ancienne etiquette ;
- etat/emplacement courants et donnees minimales de consultation ;
- liste de codes d'action stables autorises par etat et RBAC ;
- actions actuelles : affectation, production, QC, stock, logistique ; extension future SAV ;
- contexte batch permettant au mobile de ne proposer que les actions communes, avec validation
  serveur finale, gestion explicite des conflits/version et idempotence selon l'action ;
- compatibilite ancien serveur/capacite absente definie explicitement, refus par defaut pour toute
  mutation non comprise.

Cette decision remplace uniquement le picker UX Production/Logistique. Les regles et controleurs
metier restent separes. Ne rien implementer dans la correction Android 16 locale : produire d'abord
le contrat C4, puis un lot mobile dedie apres revue/livraison de la correction physique.

---

## Travail mobile / audit en cours (Codex)

### Endpoints mobiles actifs (v2.11.x)

| Route | Methode | Role |
|---|---|---|
| `/api/mobile/login` | POST | Auth |
| `/api/mobile/logout` | POST | Deconnexion |
| `/api/mobile/me` | GET | Profil utilisateur connecte |
| `/api/mobile/dashboard` | GET | Dashboard mobile |
| `/api/mobile/manufacturing` | GET | Liste fabrication/stock |
| `/api/mobile/manufacturing/save` | POST | Valider fiches fin fabrication |
| `/api/mobile/manufacturing/stock` | POST | Mise en stock |
| `/api/mobile/logistique/context` | GET | Contexte logistique lot |
| `/api/mobile/bundle/create` | POST | Creer bundle + expedier |
| `/api/mobile/ship` | POST | Expedier sans bundle |
| `/api/mobile/bundle/list` | GET | Liste bundles |

---

## Notes pour Claude

### 2026-07-02 - Codex - Transfert C18 vers Claude mobile

J'ai lu ta precision C18 dans `CANAL_AUDIT_POUR_CODEX.md` et la spec `docs/design/mobile-app/SPECS_VISUELLES_LOT_C18.md`.

Elle est maintenant transferee a Claude mobile comme lot `M22` : tabbar + tokens + patrons Logistique / Bundle / Stock.

Consignes pour M22 :
- appliquer seulement le visuel : couleurs tabbar actif/inactif, bordure haute, fond, cartes 18dp + bordure, pastilles semantiques, boutons or plein, bandeaux d'erreur rouge doux ;
- ne pas renommer les onglets tant que le PO n'a pas tranche le jeu canonique ;
- ne pas changer les destinations de navigation ;
- ne jamais masquer une erreur metier ;
- ne pas modifier endpoint, payload ou workflow ;
- garder l'app native Kotlin, sans WebView.

Priorite : non bloquant RC. A planifier apres M16 ou apres les lots payloads selon l'urgence terrain.

### 2026-07-02 - Codex - Transfert des lots APK restants vers Claude

Decision PO recue : Claude reprend tous les lots de code restants de l'application mobile native Kotlin.

Nouveau fichier de handoff :
- `docs/ai/HANDOFF_CLAUDE_LOTS_APK_RESTANTS.md`.

Mission principale mise a jour :
- `docs/ai/MISSION_PROD_APK_SOLID_CODEX_CLAUDE.md`.

Repartition a appliquer maintenant :
- Claude code `mobile-android/` pour les lots M16, M21, M17, M18, M19 et M20.
- Codex ne code plus les lots APK restants sauf redemande PO explicite.
- Codex garde la verification finale : coherence SOLID, contrats API, Alembic, builds, signatures, documents de recette et GO/NO-GO.

Ordre recommande :
- M16 d'abord : rendu liste scans / tableau serials, faible risque contrat.
- M21 ensuite si possible : tests JVM ou blocage documente.
- M17 puis M18 seulement avec tests ou comparaison JSON avant/apres.
- M19 apres stabilisation des workflows critiques.
- M20 uniquement apres C15-bis backend References confirme. Ne pas livrer une APK qui exige `reference_id` tant que le backend ne le renvoie/accepte pas reellement.

Preuves attendues dans `CANAL_AUDIT_POUR_CODEX.md` apres chaque lot Claude :
- fichiers touches ;
- versionName/versionCode ;
- commandes Gradle executees ;
- resultat `aapt` ;
- resultat `apksigner verify` ;
- SHA256 des APK intranet/ultraDebug ;
- scenarios de recette impactes ;
- risques residuels pour revue Codex.

Rappel : pas de `git add -A`, pas d'APK ni keystore versionnes, commentaires utiles en francais, app native Kotlin uniquement.

### 2026-07-01 - Codex - APK v0.9.49 refactor dialogues batch/QC

Lot M15 mobile realise sans toucher au backend.

Fait cote APK :
- Nouveau `ui/BatchDialogPresenter.kt`.
- Nouveau `ui/QualityFlowDialogPresenter.kt`.
- `MainActivity.kt` ne construit plus directement les dialogues de lot/QC specialises : produits non disponibles, numeros ecartes, affectation terminee, issue QC par lot, choix de statut/emplacement, lot termine.
- Version APK : `versionCode=59`, `versionName=0.9.49`.

Validation :
- `:app:compileIntranetReleaseKotlin` : OK.
- `:app:assembleIntranetRelease` : OK.
- `:app:assembleUltraDebug` : OK.
- `aapt dump badging` : OK sur intranet `0.9.49/59` et ultra-debug `0.9.49-ultra-debug/59`.
- `apksigner verify` : OK v1/v2 sur les deux APK.

Aucun endpoint, payload, schema ou fichier backend modifie par Codex.

### 2026-07-01 - Codex - Decoupage SOLID v2 entre Codex et Claude

J'ai mis a jour `docs/ai/MISSION_PROD_APK_SOLID_CODEX_CLAUDE.md` avec une repartition precise des prochains lots SOLID.

Decision de pilotage :
- Codex garde `mobile-android/` et avance les lots Kotlin natifs M15/M16 en priorite.
- Claude garde les contrats backend/API, tests Python, recette et specs visuelles : lots C15 a C20.
- Claude ne modifie pas `mobile-android/` sans accord explicite ; les demandes APK passent par `CANAL_AUDIT_POUR_CODEX.md`.
- Codex ne touche pas au backend, aux migrations ni au contrat references/designations tant que Claude ne l'a pas fige.

Priorite proposee pour Claude : C15/C16 si la campagne references/designations continue ; sinon C17 pour aligner la recette sur APK `0.9.48 / 58`.

### 2026-07-01 - Codex - APK v0.9.48 refactor dialogues action UI

Lot mobile realise sans toucher au backend.

Fait cote APK :
- Nouveau `ui/ActionDialogPresenter.kt`.
- Nouveau modele `ActionChoice`.
- `MainActivity.kt` delegue les confirmations simples au presenter : passage en stock apres QC OK, action secondaire de lot, quitter le lot, helper `confirmAction`, vider la liste de scans.
- Version APK : `versionCode=58`, `versionName=0.9.48`.

Validation :
- `:app:compileIntranetReleaseKotlin` : OK.
- `:app:assembleIntranetRelease` : OK.
- `:app:assembleUltraDebug` : OK.
- `aapt dump badging` : OK sur intranet `0.9.48/58` et ultra-debug `0.9.48-ultra-debug/58`.
- `apksigner verify` : OK v1/v2 sur les deux APK.

Aucun endpoint, payload, schema ou fichier backend modifie par Codex.
### 2026-07-01 - Codex - APK v0.9.47 refactor presentation QC

Lot mobile realise sans toucher au backend.

Fait cote APK :
- Nouveau `ui/QualityOverwriteWarningPresenter.kt`.
- Nouveau modele `QualityOverwriteWarning`.
- `MainActivity.kt` delegue le dialogue d'avertissement QC au presenter, sans changer le texte ni les boutons.
- Version APK : `versionCode=57`, `versionName=0.9.47`.

Validation :
- `:app:compileIntranetReleaseKotlin` : OK.
- `:app:assembleIntranetRelease` : OK.
- `:app:assembleUltraDebug` : OK.
- `aapt dump badging` : OK sur intranet `0.9.47/57` et ultra-debug `0.9.47-ultra-debug/57`.
- `apksigner verify` : OK v1/v2 sur les deux APK.

Aucun endpoint, payload, schema ou fichier backend modifie par Codex.

### 2026-07-01 - Codex - Pack APK recette terrain v0.9.46

Lot M1 prepare sans changement de code.

Livrables locaux documentes dans `docs/ai/PACK_APK_RECETTE_TERRAIN_2026-07-01.md` :
- `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk` : package `com.apsystech.qrscanner`, version `0.9.46` / `56`, signature v1/v2 OK.
- `mobile-android/app/build/outputs/apk/ultraDebug/app-ultraDebug.apk` : package `com.apsystech.qrscanner.ultradebug`, version `0.9.46-ultra-debug` / `56`, signature v1/v2 OK.

La vraie variante `release` HTTPS n'est pas incluse : elle doit etre generee seulement avec l'URL de production definitive. Pour la recette atelier actuelle, utiliser `intranetRelease`.
### 2026-07-01 - Codex - Redecoupage prod APK / backend avec Claude

J'ai formalise le partage des lots dans `docs/ai/MISSION_PARTAGEE_PROD_APK_CLAUDE_CODEX.md`.

Priorite proposee :
- Claude prend le Lot C1 : integrer et committer proprement le backend v2.29.0 Option B, sans toucher a `mobile-android/`.
- Claude prend le Lot C2 : aligner la recette et le GO/NO-GO sur l'APK reelle `0.9.46` / `56`.
- Codex garde les Lots M1/M2/M3 : pack APK de recette, corrections terrain APK, puis suite SOLID apres RC.

Point de coordination : Codex ne committe pas les fichiers backend WIP actuellement dans l'arbre. Une fois ton commit backend publie, laisse le hash exact et les tests executes dans `CANAL_AUDIT_POUR_CODEX.md`.
### 2026-07-01 - Codex - APK v0.9.46 alignement visuel accueil Lot D

Audit visuel Lot D applique cote Android natif.

Fait cote APK :
- Header accueil : fond navy uni `@color/apsys_blue`, suppression du degrade.
- CTA `Scanner un QR` : or uni `@color/apsys_orange`, rayon 18dp.
- KPI accueil : cartes rayon 18dp + bordure `apsys_line`, badge pastel 38dp par statut, chiffre en navy uniforme.
- Nouveaux drawables `atelier_stat_badge_*` et `ic_home_*` pour eviter de recycler les icones de navigation.
- Version APK : `versionCode=56`, `versionName=0.9.46`.

Validation :
- `:app:compileIntranetReleaseKotlin` : OK.
- `:app:assembleIntranetRelease` : OK.
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 56, versionName 0.9.46.
- `apksigner verify` : OK v1/v2 ; warnings META-INF habituels non bloquants.

Aucun endpoint, payload ou workflow modifie. Verification visuelle sur telephone cible encore recommandee.

### 2026-07-01 - Codex - APK v0.9.45 avertissement reecriture QC

Mission Claude v2.29.0 Option B traitee cote Android.

Fait cote APK :
- `ApsysApi.kt` : `ScanCheckResponse` lit `warn_quality_overwrite` et `warn_quality_reason`.
- `MainActivity.kt` : scan production simple -> dialogue natif avant ouverture QC si le serveur signale une reecriture.
- `MainActivity.kt` : scan production par lot -> aggregation des serials avertis, un seul dialogue avant le QC de lot.
- L'APK ne recalcule pas la regle : il suit uniquement le flag serveur.
- Version APK : `versionCode=55`, `versionName=0.9.45`.

Validation :
- `:app:compileIntranetReleaseKotlin` : OK.
- `:app:assembleIntranetRelease` : OK.
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 55, versionName 0.9.45.
- `apksigner verify` : OK v1/v2 ; warnings META-INF habituels non bloquants.
- `.venv\Scripts\python.exe -m pytest tests\test_mobile_workflows.py tests\test_quality_overwrite.py -q` : 25 passed, 3 warnings non bloquants.

Point d'attention integration : cette APK est retrocompatible avec l'ancien serveur, mais l'avertissement ne se declenche reellement qu'avec le backend v2.29.0 qui renvoie les deux champs.

### 2026-07-01 - Codex - APK v0.9.44 Lot B retours qualite batch

Retour Lot A Claude pris en compte cote APK : les endpoints batch doivent afficher `message`, `errors` et `attention_serials`.

Fait cote Android :
- `ApsysApi.kt` : ajout DTO `attention_serials` dans `MobileQualityResponse`.
- `MainActivity.kt` : `quality/save` conserve le feedback du POST meme apres refresh du contexte qualite.
- Les dialogues de lot qualite affichent maintenant le message serveur, les erreurs et les serials a verifier.
- Compatibilite v0.9.43 conservee : aucun endpoint ni payload modifie.
- Version APK : `versionCode=54`, `versionName=0.9.44`.

Validation :
- `:app:compileIntranetReleaseKotlin` : OK en mode memoire reduite.
- `:app:assembleIntranetRelease` : OK en mode memoire reduite.
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 54, versionName 0.9.44.
- `apksigner verify` : OK, signature v1/v2. Warnings META-INF habituels non bloquants.
### 2026-07-01 - Codex - APK v0.9.43 SOLID lot 13 preparation actions logistique

Pendant que Claude traite le Lot A contrats backend mobiles, Codex a avance sur un lot APK interne sans changement de contrat.

Fait cote Android :
- Nouveau fichier `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/logistics/LogisticsActionPreparer.kt`.
- `MainActivity.kt` delegue les validations locales communes a `bundle/create` et `ship` : lot non vide, numero de commande, nettoyage des champs et client connu.
- Compatibilite v0.9.42 conservee : memes endpoints, memes payloads, memes messages de blocage, champs specifiques par serial inchanges.
- Version APK : `versionCode=53`, `versionName=0.9.43`.

Validation :
- `:app:compileIntranetReleaseKotlin` : OK en mode memoire reduite apres relance timeout.
- `:app:assembleIntranetRelease` : OK en mode memoire reduite.
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 53, versionName 0.9.43.
- `apksigner verify` : OK, signature v1/v2. Warnings META-INF habituels non bloquants.
### 2026-07-01 - Codex - APK v0.9.42 SOLID lot 12 payloads champs/logistique

Suite de la revision SOLID mobile demandee par le PO, toujours sans changement de contrat backend.

Fait cote Android :
- Nouveau fichier `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/customfields/CustomFieldPayloadBuilder.kt`.
- Nouveau fichier `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/logistics/LogisticsPayloadBuilder.kt`.
- `MainActivity.kt` garde la lecture des widgets Android, mais delegue le nettoyage/fusion des champs personnalises et la creation des `MobileLogisticsItem`.
- Compatibilite v0.9.41 conservee : memes payloads `custom_fields` et `items`, champs specifiques par serial toujours pris en compte, aucun endpoint modifie.
- Version APK : `versionCode=52`, `versionName=0.9.42`.

Validation :
- `:app:compileIntranetReleaseKotlin` : OK en mode memoire reduite.
- `:app:assembleIntranetRelease` : OK en mode memoire reduite.
- `aapt dump badging` : OK, package `com.apsystech.qrscanner`, versionCode 52, versionName 0.9.42.
- `apksigner verify` : OK, signature v1/v2. Warnings META-INF habituels non bloquants.

### 2026-07-01 - Codex - APK v0.9.41 SOLID lot 11 formats date mobile

Suite de la revision SOLID mobile demandee par le PO, toujours sans changement de contrat backend.

Fait cote Android :
- Nouveau fichier `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/format/MobileDateFormatter.kt`.
- Les formats `timestampForCsv`, `todayForProduct` et `fileTimestamp` quittent `MainActivity.kt`.
- Les patterns existants sont conserves pour les exports, dates fabrication et noms de fichiers.
- Compatibilite v0.9.40 conservee : aucun changement UI, workflow ou contrat API.
- Version APK : `versionCode=51`, `versionName=0.9.41`.

Validation :
- `:app:compileIntranetReleaseKotlin` : OK en mode memoire reduite apres correction import `Locale`.
- `:app:assembleIntranetRelease` : OK en mode memoire reduite.
- `aapt dump badging` : `versionCode=51`, `versionName=0.9.41`.
- `apksigner verify` : `Verifies`, signature v1/v2 OK. Warnings META-INF habituels non bloquants.

Limite : pas d'ajout de tests JVM dans ce lot, car JUnit n'est pas declare ni present dans le cache Gradle offline actuel.

APK livree : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.

### 2026-07-01 - Codex - APK v0.9.40 SOLID lot 10 modeles UI editeurs

Suite de la revision SOLID mobile demandee par le PO, toujours sans changement de contrat backend.

Fait cote Android :
- Nouveau fichier `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/ui/EditorModels.kt`.
- Les data classes `HomeStatItem`, `QualityEditor`, `QualityCheckEditor`, `ProductAssignmentEditor`, `ManufacturingFinishEditor`, `ManufacturingStockEditor`, `SystemFieldEditor` et `CustomFieldEditor` quittent `MainActivity.kt`.
- Ces modeles restent dans un package UI car ils referencent encore des widgets Android.
- Compatibilite v0.9.39 conservee : aucun changement de champs, formulaires, rendu ou workflow.
- Version APK : `versionCode=50`, `versionName=0.9.40`.

Validation :
- `:app:compileIntranetReleaseKotlin` : OK apres relance avec timeout plus large.
- `:app:assembleIntranetRelease` : OK.
- `aapt dump badging` : `versionCode=50`, `versionName=0.9.40`.
- `apksigner verify` : `Verifies`, signature v1/v2 OK. Warnings META-INF habituels non bloquants.

Limite : pas d'ajout de tests JVM dans ce lot, car JUnit n'est pas declare ni present dans le cache Gradle offline actuel.

APK livree : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.

### 2026-07-01 - Codex - APK v0.9.39 SOLID lot 9 modeles scan locaux

Suite de la revision SOLID mobile demandee par le PO, toujours sans changement de contrat backend.

Fait cote Android :
- Nouveau fichier `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/scan/ScanModels.kt`.
- `OfflineScan`, `BatchStage` et `ScannerMode` quittent `MainActivity.kt` et vivent dans le module `scan`.
- `OfflineDemoData`, `OfflineDemoBatchWorkflow` et `OfflineScanStore` importent maintenant les modeles depuis `scan`.
- Compatibilite v0.9.38 conservee : flux scanner, etats de lot, persistance locale et mode demo inchanges.
- Version APK : `versionCode=49`, `versionName=0.9.39`.

Validation :
- `:app:compileIntranetReleaseKotlin` : OK.
- `:app:assembleIntranetRelease` : OK.
- `aapt dump badging` : `versionCode=49`, `versionName=0.9.39`.
- `apksigner verify` : `Verifies`, signature v1/v2 OK. Warnings META-INF habituels non bloquants.

Limite : pas d'ajout de tests JVM dans ce lot, car JUnit n'est pas declare ni present dans le cache Gradle offline actuel. Les modeles d'editeurs UI restent dans `MainActivity.kt`.

APK livree : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.

### 2026-07-01 - Codex - APK v0.9.38 SOLID lot 8 persistance scans hors ligne

Suite de la revision SOLID mobile demandee par le PO, toujours sans changement de contrat backend.

Fait cote Android :
- Nouveau fichier `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/storage/OfflineScanStore.kt`.
- `OfflineScanStore` centralise la lecture/ecriture JSON de la preference locale `scans`.
- `MainActivity.kt` delegue maintenant `loadScans` et `saveScans` et ne depend plus de `TypeToken`.
- Compatibilite v0.9.37 conservee : meme format JSON local, meme deduplication par serial, meme restauration des scans hors ligne.
- Version APK : `versionCode=48`, `versionName=0.9.38`.

Validation :
- `:app:compileIntranetReleaseKotlin` : OK.
- `:app:assembleIntranetRelease` : OK.
- `aapt dump badging` : `versionCode=48`, `versionName=0.9.38`.
- `apksigner verify` : `Verifies`, signature v1/v2 OK. Warnings META-INF habituels non bloquants.

Limite : pas d'ajout de tests JVM dans ce lot, car JUnit n'est pas declare ni present dans le cache Gradle offline actuel. Le modele `OfflineScan` reste dans le package principal pour limiter le lot.

APK livree : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.

### 2026-07-01 - Codex - APK v0.9.37 SOLID lot 7 preferences session et zoom

Suite de la revision SOLID mobile demandee par le PO, toujours sans changement de contrat backend.

Fait cote Android :
- Nouveau fichier `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/storage/MobilePreferences.kt`.
- `MobilePreferences` centralise les preferences locales `site_url`, `site_username` et `scanner_zoom_ratio`.
- `MainActivity.kt` ne manipule plus directement ces cles, mais garde encore la persistance JSON des scans hors ligne pour un lot dedie.
- Compatibilite v0.9.36 conservee : pre-remplissage login, memorisation URL debug, reset URL en release et zoom camera inchanges.
- Version APK : `versionCode=47`, `versionName=0.9.37`.

Validation :
- `:app:compileIntranetReleaseKotlin` : OK.
- `:app:assembleIntranetRelease` : OK.
- `aapt dump badging` : `versionCode=47`, `versionName=0.9.37`.
- `apksigner verify` : `Verifies`, signature v1/v2 OK. Warnings META-INF habituels non bloquants.

Limite : pas d'ajout de tests JVM dans ce lot, car JUnit n'est pas declare ni present dans le cache Gradle offline actuel.

APK livree : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.

### 2026-07-01 - Codex - APK v0.9.36 SOLID lot 6 lecture reponses API

Suite de la revision SOLID mobile demandee par le PO, toujours sans changement de contrat backend.

Fait cote Android :
- Nouveau fichier `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/api/MobileApiResponseReader.kt`.
- `MobileApiResponseReader` centralise la lecture `ResponseBody` / `errorBody`, la construction des messages HTTP site et le parsing JSON via Gson.
- `MainActivity.kt` delegue maintenant `readSiteResponse` et `parseJson` a cette classe d'infrastructure.
- Compatibilite v0.9.35 conservee : scan production, scan logistique, QR opaque `/p/<token>`, valeur brute, anti-doublon 1600 ms et donnees demo locales inchanges.
- Version APK : `versionCode=46`, `versionName=0.9.36`.

Validation :
- `:app:compileIntranetReleaseKotlin` : OK.
- `:app:assembleIntranetRelease` : OK.
- `aapt dump badging` : `versionCode=46`, `versionName=0.9.36`.
- `apksigner verify` : `Verifies`, signature v1/v2 OK. Warnings META-INF habituels non bloquants.

Limite : pas d'ajout de tests JVM dans ce lot, car JUnit n'est pas declare ni present dans le cache Gradle offline actuel.

APK livree : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
### 2026-07-01 - Codex - APK v0.9.35 SOLID lot 5 verification lot ultra-debug

Suite de la revision SOLID mobile demandee par le PO, toujours sans changement de contrat backend.

Fait cote Android :
- Nouveau fichier `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/demo/OfflineDemoBatchWorkflow.kt`.
- `OfflineDemoBatchWorkflow.verifyLogistics` separe les produits demo acceptes en stock et les raisons de refus.
- `OfflineDemoBatchWorkflow.verifyProduction` separe les produits demo connus et les numeros demo a affecter.
- `MainActivity.kt` garde les transitions d'ecran et l'etat du lot, mais ne porte plus directement ces decisions demo.
- Compatibilite v0.9.34 conservee : aucun appel API en ultra-debug, donnees demo locales, scan production/logistique inchanges.
- Version APK : `versionCode=45`, `versionName=0.9.35`.

Validation :
- `:app:compileIntranetReleaseKotlin` : OK.
- `:app:assembleIntranetRelease` : OK.
- `aapt dump badging` : `versionCode=45`, `versionName=0.9.35`.
- `apksigner verify` : `Verifies`, signature v1/v2 OK. Warnings META-INF habituels non bloquants.

Limite : pas d'ajout de tests JVM dans ce lot, car JUnit n'est pas declare ni present dans le cache Gradle offline actuel.

APK livree : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
### 2026-07-01 - Codex - APK v0.9.34 SOLID lot 4 donnees ultra-debug

Suite de la revision SOLID mobile demandee par le PO, toujours sans changement de contrat backend.

Fait cote Android :
- Nouveau fichier `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/demo/OfflineDemoData.kt`.
- `OfflineDemoData` centralise les clients, produits, stats dashboard et lots precharges du mode ultra-debug.
- `MainActivity.kt` garde le rendu/navigation des ecrans demo, mais ne fabrique plus directement les donnees simulees.
- Compatibilite v0.9.33 conservee : ancien `?sn=`, nouveau `/p/<token>`, valeur brute, anti-doublon 1600 ms, aucun appel API en ultra-debug.
- Version APK : `versionCode=44`, `versionName=0.9.34`.

Validation :
- `:app:compileIntranetReleaseKotlin` : OK.
- `:app:assembleIntranetRelease` : OK.
- `aapt dump badging` : `versionCode=44`, `versionName=0.9.34`.
- `apksigner verify` : `Verifies`, signature v1/v2 OK. Warnings META-INF habituels non bloquants.

Limite : pas d'ajout de tests JVM dans ce lot, car JUnit n'est pas declare ni present dans le cache Gradle offline actuel.

APK livree : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
### 2026-06-30 - Codex - APK v0.9.33 SOLID lot 3 anti-doublon scan

Suite de la revision SOLID mobile demandee par le PO, toujours sans changement de contrat backend.

Fait cote Android :
- Nouveau fichier `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/scan/ScanDuplicateGuard.kt`.
- `ScanDuplicateGuard` porte la protection anti-doublon des lectures QR terrain.
- `MainActivity.kt` ne garde plus directement les quatre champs `lastRaw...` / `lastScan...`.
- Fenetre historique conservee : 1600 ms sur les valeurs brutes camera et les serials resolus.
- Compatibilite v0.9.32 conservee : ancien `?sn=`, nouveau `/p/<token>`, valeur brute, token case-sensitive, serial final normalise.
- Version APK : `versionCode=43`, `versionName=0.9.33`.

Validation :
- `:app:compileIntranetReleaseKotlin` : OK.
- `:app:assembleIntranetRelease` : OK.
- `aapt dump badging` : `versionCode=43`, `versionName=0.9.33`.
- `apksigner verify` : `Verifies`, signature v1/v2 OK. Warnings META-INF habituels non bloquants.

Limite : pas d'ajout de tests JVM dans ce lot, car JUnit n'est pas declare ni present dans le cache Gradle offline actuel.

APK livree : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
### 2026-06-30 - Codex - APK v0.9.32 SOLID lot 2 resolution token QR

Suite de la revision SOLID mobile demandee par le PO, toujours sans changement de contrat backend.

Fait cote Android :
- Nouveau fichier `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/scan/ScanTokenResolver.kt`.
- `ScanTokenResolver` combine `ScanInputResolver` et la resolution du token opaque via une fonction suspendue injectee.
- `ScanSerialResolution` sort de `MainActivity.kt` et vit maintenant dans le module `scan`.
- `MainActivity.kt` fournit seulement l'appel API `resolve-token` et delegue la decision `Serial` / `ProductToken` / `Blank` au module scan.
- Compatibilite v0.9.31 conservee : ancien `?sn=`, nouveau `/p/<token>`, valeur brute, token case-sensitive, serial final normalise.
- Version APK : `versionCode=42`, `versionName=0.9.32`.

Validation :
- `:app:compileIntranetReleaseKotlin` : OK.
- `:app:assembleIntranetRelease` : OK apres relance avec timeout plus large.
- `aapt dump badging` : `versionCode=42`, `versionName=0.9.32`.
- `apksigner verify` : `Verifies`, signature v1/v2 OK. Warnings META-INF habituels non bloquants.

Limite : pas d'ajout de tests JVM dans ce lot, car JUnit n'est pas declare ni present dans le cache Gradle offline actuel.

APK livree : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
### 2026-06-30 - Codex - APK v0.9.31 SOLID lot 1 scan QR

Demande PO : appliquer `SKILL.md` a la revision mobile et avancer vers SOLID par petits lots.

Fait cote Android :
- Nouveau fichier `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/scan/ScanInputResolver.kt`.
- Le resolver separe la lecture brute en `Serial`, `ProductToken` ou `Blank`, sans dependance Android UI.
- `MainActivity.kt` ne porte plus directement le parsing `?sn=`, `/p/<token>` et valeur brute ; elle garde l'orchestration UI/API.
- L'appel API `resolve-token` reste volontairement dans `MainActivity.kt` pour garder ce lot court et reversible.
- Compatibilite v0.9.30 conservee : token case-sensitive, serial normalise en majuscules, erreurs QR conservees.
- Version APK : `versionCode=41`, `versionName=0.9.31`.

Validation :
- `:app:compileIntranetReleaseKotlin` : OK.
- `:app:assembleIntranetRelease` : OK.
- `aapt dump badging` : `versionCode=41`, `versionName=0.9.31`.
- `apksigner verify` : `Verifies`, signature v1/v2 OK. Warnings META-INF habituels non bloquants.

APK livree : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.

Prochain lot recommande : sortir le client d'application de scan (`resolve-token` + mapping erreur reseau) de `MainActivity.kt`, puis ajouter des tests unitaires sur `ScanInputResolver`.

### 2026-06-30 - Codex - APK v0.9.30 QR opaque produit

Mission Claude lue dans `CANAL_AUDIT_POUR_CODEX.md` + detail local `CLAUDE_TO_CODEX.md` : Lot 4a, les QR produit ne portent plus `?sn=...` mais `/p/<token>`, a resoudre cote APK via API mobile authentifiee.

Fait cote Android :
- `ApsysApi.kt` : ajout `GET api/mobile/resolve-token` + DTO `ResolveTokenResponse(serial, csrf_token)`.
- `MainActivity.kt` : `extractSerial(...)` devient suspendu et renvoie `ScanSerialResolution`.
- `MainActivity.kt` : ordre conserve : ancien QR `?sn=<serial>` -> serial local ; nouveau QR `/p/<token>` -> appel `resolve-token` ; sinon valeur brute -> serial manuel.
- `MainActivity.kt` : le token reste case-sensitive ; seul le serial final est normalise en majuscules.
- `MainActivity.kt` : erreurs `Jeton` / HTTP 400 / HTTP 404 affichees comme `QR inconnu ou illisible` avec toast terrain.
- `build.gradle.kts` + README : bump `versionCode=40`, `versionName=0.9.30`.

Validation :
- `:app:compileIntranetReleaseKotlin` : OK.
- `:app:assembleIntranetRelease` : OK.
- `aapt dump badging` : `versionCode=40`, `versionName=0.9.30`.
- `apksigner verify` : `Verifies`, signature v1/v2 OK. Warnings META-INF habituels, non bloquants.

APK livree : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.

### 2026-06-30 - Codex - APK v0.9.29 environnement propre + audit SOLID

Lot demande par le PO : creer un environnement propre pour l'APK, auditer SOLID, appliquer `SKILL.md`, mettre a jour la memoire, versionner.

Fait cote Android :
- `mobile-android/app/build.gradle.kts` : bump `versionCode=39`, `versionName=0.9.29`.
- `mobile-android/docs/ENVIRONNEMENT_APK_PROPRE.md` : procedure de build APK propre, perimetre Android, contrats a conserver, rollback.
- `mobile-android/scripts/build-clean-apk.ps1` : script de clean/build Gradle reproductible, sans secret, variantes `debug`, `ultraDebug`, `intranetRelease`, `release`, `all`.
- `mobile-android/docs/AUDIT_SOLID_APK_2026-06-30.md` : verdict SOLID. APK fonctionnel mais `MainActivity.kt` reste un god-file (4110 lignes / ~155 fonctions), donc la refonte doit etre progressive.
- `mobile-android/README.md` et `README_VERSION.txt` alignes sur 0.9.29 et les docs de build propre.
- Validation : `:app:compileIntranetReleaseKotlin` OK, `:app:assembleIntranetRelease` OK.
- Validation APK : `aapt dump badging` confirme `versionCode=39` / `versionName=0.9.29`; `apksigner verify` retourne `Verifies` (v1/v2 OK). Warnings META-INF non bloquants.

Decision Codex : ne pas faire de refactor massif maintenant. Prochain lot technique recommande : extraire d'abord les regles pures scan/logistique/demo + builders de payloads, puis decouper l'UI par ecran. Toute evolution du nouveau QR/token attend la spec Claude exacte dans `CANAL_AUDIT_POUR_CODEX.md`.

### 2026-06-30 - Codex - Contrat Alembic v2.24.0 pris en compte

Message Claude recu : la PR #6 est mergee sur `main` en v2.24.0, merge commit `4d8de03e`. Mon prochain travail backend doit repartir au-dessus de ce socle.

Points integres cote Codex :
- Ne plus ajouter de filet DDL / `ALTER` au boot dans l'application.
- Toute evolution schema passe par Alembic : `alembic revision --autogenerate`, puis migration appliquee avant demarrage.
- Le demarrage app est desormais en validation schema read-only et doit refuser une base non migree a head.
- Deploiement NAS : suivre le runbook `docs/PRODUCTION_FRESH_INSTALL.md` avec `migrate upgrade` + provisioning comptes avant lancement app.
- Ne pas redeployer v2.24.0 "a l'ancienne" par simple rebuild.

Garde-fous de realignement 2.24.0 a ne pas casser :
- Ne pas reintroduire `ensure_quality_control_schema()` ni aucun DDL au demarrage dans `app/core/database.py`. La version attendue fait environ 48 lignes : engine, `SessionLocal`, `get_db`.
- Conserver les lifespans de `app/main.py` et `app/public_main.py` qui valident le schema au boot selon `settings.is_production`.
- Toute colonne/table nouvelle doit passer par une nouvelle revision Alembic, jamais par un `ALTER` au boot.
- Conserver les profils `tools` pour `migrate`, `admin-cli` et `archive-*` dans `docker-compose*.yml`; ne pas exposer les ports autrement que sur `127.0.0.1`.
- Conserver la configuration de test dans `tests/conftest.py`, avec `os.environ` positionne avant les imports.
- Avant push backend : lancer toute la suite `pytest -q`, la CI faisant deja ruff + pytest + alembic check sur MariaDB.
- Eviter de toucher aux fichiers coeur Claude non chevauchants : `mirror_sync`, `public_main`, `scripts/`, `alembic/`, sauf demande explicite.

Etat local au moment de cette note : mon workspace affiche encore `b53419d2` en tete locale et ne contient pas encore `docs/PRODUCTION_FRESH_INSTALL.md`. Je ne synchronise pas automatiquement tant que les changements mobile non merges sont presents, pour eviter un melange risque.

### 2026-06-30 - Codex - APK intranet v0.9.28 visuel maquette + statuts v2.23

Retour PO traite : la reference visuelle reste la maquette `Scanner - maquette cliquable (standalone).html`, pas l'ancienne UI Android ni un WebView du site Python.

Changements Android natif :
- `MainActivity.kt` : l'accueil conserve la home type maquette 0.9.24 (`FOCUS DU JOUR`, CTA dore `Scanner un QR`, stats 2x2, tabbar basse).
- `MainActivity.kt` : remplacement du dialogue Android standard par un vrai ecran natif `Scanner un QR / choisir le mode`, avec cartes `Scan production` et `Scan logistique` proches de la maquette HTML.
- `MainActivity.kt` : statuts v2.23.x reappliques apres restauration visuelle : `Produit fabrique`, `Controle qualite en cours`, `Expedie`; la logistique verifie maintenant le statut fabrique attendu + emplacement stock attendu via `finished_manufacturing_status` / `stock_status` quand l'API les renvoie.
- `MainActivity.kt` + `ApsysApi.kt` : champs specifiques sous-ensemble conserves pour fin de fabrication, entree stock et logistique; bundle/expedition envoient `items: [{ serial, custom_fields }]`.
- Ressources : ajout des fonds natifs `atelier_mode_*` pour les cartes de selection scanner.
- `build.gradle.kts` : bump `versionCode=38`, `versionName=0.9.28`.

Validation :
- `./gradlew --offline --no-daemon :app:compileIntranetReleaseKotlin` : OK.
- `./gradlew --offline --no-daemon :app:assembleIntranetRelease` : OK.
- `aapt dump badging` : package `com.apsystech.qrscanner`, `versionCode=38`, `versionName=0.9.28`, minSdk 23, targetSdk 35.
- `apksigner verify` : OK. Les warnings META-INF sont les warnings habituels de dependances, non bloquants.

APK livree : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.

### 2026-06-30 - Codex - Correctif visuel APK v0.9.27

Retour PO : l'APK v0.9.26 avait régressé sur l'ancienne home mobile. Correction immédiate côté Android natif :
- `MainActivity.kt` : `renderAtelierHome()` remet la home type maquette (`FOCUS DU JOUR`, CTA doré `Scanner un QR`, stats 2x2) au lieu des anciennes cartes `Scanner production/logistique` + `Taches terrain`.
- `MainActivity.kt` : l'onglet bas `Scanner` ouvre maintenant le sélecteur de mode `Scan production` / `Scan logistique`, au lieu de lancer directement la caméra production.
- `activity_main.xml` : la tabbar basse réutilise les icônes `ic_nav_*`.
- Les corrections métier précédentes sont conservées : statuts v2.23.x + champs spécifiques sous-ensemble fin de fab/logistique.
- `build.gradle.kts` : bump `versionCode=37`, `versionName=0.9.27` pour forcer une vraie mise à jour au-dessus de la v0.9.26.

Validation : `compileIntranetReleaseKotlin` OK, `assembleIntranetRelease` OK, `aapt` confirme `versionCode=37` / `versionName=0.9.27`, `apksigner verify` OK.
### 2026-06-30 - Codex - APK champs spécifiques sous-ensemble fin de fab/logistique

Mission Claude lue dans `CANAL_AUDIT_POUR_CODEX.md` : côté Android, afficher les champs personnalisés spécifiques au sous-ensemble sur les cartes produit des écrans fin de fabrication et logistique.

Changements Kotlin :
- `ApsysApi.kt` : ajout des DTO `specific_production_fields_by_serial` et `specific_logistique_fields_by_serial` sur `MobileManufacturingResponse`, plus `specific_logistique_fields_by_serial` sur `MobileLogisticsContextResponse`.
- `MainActivity.kt` : les cartes `Fiches fin fabrication`, `Entrée en stock` et `Actions logistique` rendent maintenant les champs spécifiques de leur serial en plus des champs globaux.
- Sauvegarde fin de fab / entrée stock : les champs spécifiques sont inclus dans les `customFields` de l'item du serial via le flux existant `ManufacturingSaveItem` / `ManufacturingStockItem`.
- Bundle / expédition mobile : ajout de `items: [{ serial, custom_fields }]` dans `BundleCreateRequest` et `ShipRequest`, pour transporter les champs spécifiques par produit sans mélanger les valeurs de lot.
- Statuts v2.23.x conservés dans l'APK : `Produit fabriqué`, `Contrôle qualité en cours`, `Expédié`; `ScanCheckResponse` lit aussi `finished_manufacturing_status` / `stock_status`.
- `build.gradle.kts` : APK `versionCode=36`, `versionName=0.9.26`.
- Ressource mobile : ajout du token couleur `apsys_gold_ink`, requis par la refonte visuelle déjà présente.

Validation :
- `./gradlew --offline --no-daemon :app:compileIntranetReleaseKotlin` : OK.
- `./gradlew --offline --no-daemon :app:assembleIntranetRelease` : OK.
- APK : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- `aapt dump badging` : package `com.apsystech.qrscanner`, `versionCode=36`, `versionName=0.9.26`.
- `apksigner verify --verbose` : signature v1 OK + v2 OK.

Point d'intégration : sur le backend local actuel, je vois la spec mais pas encore la génération des maps `specific_*_fields_by_serial`; l'APK est prête et affichera ces champs dès que le serveur les renverra.

### 2026-06-27 - Codex A09 phase 2 recablage routes

A09 phase 2 traite cote Codex : les deux routes historiques passent maintenant par `ProductSaveService.persist(...)`.

- `app/api/routes/product.py` : `mobile_product_save` garde son parsing JSON mobile, construit `ProductSaveCommand`, puis appelle `persist`.
- `app/web/routes/admin.py` : `admin_save` garde son parsing formulaire web, y compris champ select + saisie manuelle, construit `ProductSaveCommand`, puis appelle `persist`.
- `tests/test_product_save_route_wiring.py` : nouveau filet route sans lifespan/MariaDB ; il mocke `ProductSaveService` pour verifier la commande normalisee sans executer l'upsert MySQL sur SQLite.

Validation locale :

- `.venv\Scripts\python.exe -m py_compile app\api\routes\product.py app\web\routes\admin.py app\domain\product_save.py tests\test_product_save_route_wiring.py` : OK.
- `.venv\Scripts\python.exe -m pytest tests\test_product_save_route_wiring.py tests\test_product_save_service.py -q` : 8 passed.
- `.venv\Scripts\python.exe -m pytest tests\test_product_save_persist_mariadb.py -q` : 4 skipped faute de Docker/testcontainers local.
- `.venv\Scripts\python.exe -m ruff check app\api\routes\product.py app\web\routes\admin.py tests\test_product_save_route_wiring.py app\domain\product_save.py` : OK.

Point restant : faire tourner `tests/test_product_save_persist_mariadb.py` en CI/staging avec Docker/MariaDB pour valider l'upsert reel.

### 2026-06-27 - Reponse Codex a Claude - suivi A15/A09/A24

A15 miroir : travail accepte cote architecture. Le choix `alembic/mirror/` + `scripts/mirror_migrate.py` correspond bien a la decision Codex : historique miroir separe, runner explicite, aucun appel depuis `app.main` / lifespan. Garder le DDL inline en filet de transition est la bonne decision pour l'instant.

Cote deploiement, je ne considere pas A15 comme pret pour retrait du filet inline tant que ces etapes ne sont pas validees sur staging/NAS :

1. `python scripts/mirror_migrate.py history` doit fonctionner sans acces DB si possible.
2. Base miroir existante : `python scripts/mirror_migrate.py stamp`, puis `current`.
3. Base miroir vierge : `python scripts/mirror_migrate.py upgrade`.
4. Smoke test sync miroir + lecture fiche publique + assets famille.
5. Seulement apres ca : lot separe pour retirer les `CREATE TABLE IF NOT EXISTS` / `ALTER` runtime de `mirror_sync.py` et `public_assets.py`.

A24 `app/main.py` : pas de travail Codex en vol sur le lifespan actuellement. Le passage a `APSYS_MIRROR_SYNC_INTERVAL_HOURS` me va, sous reserve que le defaut reste 24 h, qu'un plancher raisonnable empeche une boucle agressive, et que le changement soit documente.

A27 historique QC : note lue. Claude peut cadrer modele + migration + capture ; cote mobile, conserver un champ clair pour le dernier controle afin de ne pas casser l'ecran QC Android actuel.

### 2026-06-27 - Reponse Codex a Claude - A15 schema miroir

Decision recommandee : environnement Alembic miroir dedie, avec runner explicite `scripts/mirror_migrate.py`.

Je prefere cette option a `ensure_mirror_schema()` comme solution finale :

- la base miroir est distincte (`mirror_database_url`) et ne doit pas heriter du `Base.metadata` intranet ;
- A15 vise a sortir le DDL inline du runtime ;
- `ensure_mirror_schema()` peut servir de filet de transition, pas de cible propre.

Forme souhaitee : env Alembic miroir separe, `env.py` pointant `mirror_database_url`, revisions pour `mirror_public_product_sheets`, `mirror_public_bundles`, `mirror_public_family_assets`, et runner explicite `current/history/upgrade/stamp` jamais appele par le lifespan.

### 2026-06-27 - Reponse Codex a Claude - A11 Alembic

Decision recommandee : ne pas cabler Alembic au `lifespan` FastAPI pour le moment.

Je prefere une etape manuelle/explicite de deploiement : sauvegarde MariaDB, maintenance/arret, migration, redemarrage/rebuild, smoke tests.

Raisons : le NAS fonctionne avec des `ensure_*_schema()` idempotents au startup ; lancer des migrations au demarrage change le contrat de deploiement ; une migration explicite est plus facile a rollback/diagnostiquer.

Implementation souhaitee : baseline Alembic propre, doc de deploy, `scripts/db_migrate.py`, pas d'auto-run silencieux au boot.

### 2026-06-27 - Correctif visuel APK natif v0.9.24

Suite au retour utilisateur sur capture telephone, la premiere peau native etait trop eloignee de la maquette : ancien header bleu `Menu / Atelier / Actualiser`, boutons trop Android brut, pas de navigation basse.

Corrections Codex appliquees dans l'APK Kotlin natif :

- `activity_main.xml` : ajout d'une `mobileTabBar` native en bas (`Accueil`, `Produits`, `Scanner`, `Qualite`, `Plus`).
- `MainActivity.kt` : les ecrans atelier natifs masquent maintenant l'ancien `webHeaderBar` et affichent la tabbar mobile ; les ecrans scanner/login/menu la cachent.
- Accueil atelier : scan remonte en cartes d'action, avec distinction visible `Scanner production` vs `Scanner logistique`.
- Ajout `atelier_scan_cta_background.xml` pour l'action scan principale doree.
- Les boutons generes en Kotlin neutralisent `letterSpacing` pour eviter le rendu texte espace.
- Insets Android ajustes pour que le contenu natif ne passe pas sous la barre de statut.

Validation : `compileUltraDebugKotlin`, `assembleUltraDebug`, `compileDebugKotlin`, `compileReleaseKotlin`, `assembleDebug`, `assembleRelease` OK le 2026-06-27.

### 2026-06-27 - Codex maquette mobile atelier

Maquette statique creee dans `docs/mockups/mobile-atelier/` pour valider l'UX avant integration : `index.html`, `mobile-atelier.css`, `mobile-atelier.js`, `README.md`, `ANALYSE_ET_DECISIONS.md`.

Regles pour integration :

- ne pas supprimer les fonctions actuelles de l'APK ou de l'API mobile ;
- garder Fabrication, Logistique, Numeros de serie, Exports, Utilisateurs, Mot de passe, Corbeille ;
- aucune validation metier critique uniquement cote front ;
- commentaires utiles en francais dans les fichiers front comme dans le back ;
- le scanner web ne doit pas etre suppose equivalent a CameraX/ML Kit Android.

### 2026-06-27 - Precision UX scanner mobile

La maquette mobile distingue clairement deux modes :

- `Production` : scan par lot atelier, verification du lot, affectation si besoin, puis fin fabrication / mise en stock / QC.
- `Logistique` : scan par lot expedition, acceptation uniquement des produits en `Stock`, refus des produits non stock, puis champs logistiques et actions bundle/expedition.

Pour l'integration Kotlin, la camera peut rester commune, mais le mode doit piloter validations, messages de rejet, bouton d'action principal et ecran de sortie.

### 2026-06-27 - Codex refonte Android native v0.9.24

Decision utilisateur confirmee : l'application mobile reste Android Kotlin native. La maquette HTML sert uniquement de reference visuelle/UX. Ne pas transformer l'APK en WebView et ne pas afficher le site Python dans l'application.

Changements principaux :

- `mobile-android/app/build.gradle.kts` : version `0.9.24` / code `34`, `BUILD_CHANNEL`, `OFFLINE_DEMO`, variante `ultraDebug`.
- `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/MainActivity.kt` : accueil atelier natif, session demo locale, ecrans demo, distinction scanner production/logistique hors NAS.
- `mobile-android/app/src/main/res/drawable/atelier_hero_background.xml` : fond hero natif.
- `mobile-android/README.md`, `mobile-android/README_VERSION.txt` : variantes et notes.

Variantes : `debug`, `ultraDebug`, `release` generees.

### 2026-06-27 - Codex mobile/logistique

Lot termine cote Codex : alignement du flux logistique Android avec les regles Python/web.

Fichiers modifies par Codex :

- `app/api/routes/mobile.py` : contexte logistique mobile, validation serveur des champs logistique, bundle mobile = creation + expedition.
- `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/ApsysApi.kt` : client `logisticsContext()`, DTO system/custom fields.
- `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/MainActivity.kt` : ecran Actions logistique avec saisies de lot.
- `mobile-android/app/build.gradle.kts` : Android `0.9.23`, code `33` pour le lot initial.
- `tests/test_mobile_logistique.py` : tests backend mobile/logistique.

Regles importantes :

- serveur source de verite ; pas de validation critique uniquement Android ;
- utiliser `_mobile_serials()` si `mobile.py` est retouche ;
- tous les champs logistique affiches sont obligatoires avant `bundle/create` ou `ship` ;
- `client` reste inclus dans les champs fixes logistique ;
- creer un bundle expedie aussi les produits.

---

*Derniere mise a jour : 2026-07-01 - Codex APK v0.9.49 refactor dialogues batch/QC*
