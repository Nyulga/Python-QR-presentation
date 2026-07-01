# Audit SOLID APK Android - Innled QR Mobile

Date : 2026-06-30
Version auditee : 0.9.29 / versionCode 39
Perimetre : `mobile-android/`
Source principale : `app/src/main/kotlin/com/apsystech/qrscanner/`

## Revision appliquee - 2026-07-01 - v0.9.49

Lot SOLID mobile realise sans backend : extraction de la presentation des dialogues batch/QC specialises dans `ui/BatchDialogPresenter.kt` et `ui/QualityFlowDialogPresenter.kt`.

Effet architectural : `MainActivity.kt` ne construit plus directement les dialogues de lot complexes. Elle garde l'orchestration et delegue le rendu Android aux presenters UI.

Dialogues couverts : produits non disponibles, numeros ecartes, affectation terminee, issue de controle qualite par lot, choix de statut/emplacement du lot, lot termine.

Comportement attendu inchange : memes textes, memes boutons, memes callbacks, aucun endpoint ni payload modifie.

Validation : compile/assemble intranetRelease OK, assembleUltraDebug OK, `aapt` confirme 59 / 0.9.49, `apksigner` OK v1/v2 sur les deux APK de recette.
## Revision appliquee - 2026-07-01 - v0.9.48

Lot SOLID mobile realise sans backend : extraction de la presentation des confirmations et choix simples dans `ui/ActionDialogPresenter.kt`.

Effet architectural : `MainActivity.kt` ne construit plus directement plusieurs `AlertDialog` generiques. Elle garde l'orchestration metier et delegue le rendu Android au presenter.

Dialogues couverts : passage en stock apres QC OK, action secondaire de lot, quitter le lot, helper `confirmAction`, vider la liste de scans.

Comportement attendu inchange : memes textes, memes boutons, memes callbacks, aucun endpoint ni payload modifie.

Validation : compile/assemble intranetRelease OK, assembleUltraDebug OK, `aapt` confirme 58 / 0.9.48, `apksigner` OK v1/v2 sur les deux APK de recette.
## Revision appliquee - 2026-07-01 - v0.9.47

Lot SOLID mobile realise sans backend : extraction de la presentation de l'avertissement de reecriture QC dans `ui/QualityOverwriteWarningPresenter.kt`.

Effet architectural : `MainActivity.kt` ne construit plus directement l'`AlertDialog` QC. Elle garde seulement l'orchestration et la transformation du flag serveur en modele UI `QualityOverwriteWarning`.

Comportement attendu inchange : meme texte, memes boutons Annuler/Confirmer, meme source de verite serveur `warn_quality_overwrite` / `warn_quality_reason`, aucun endpoint ni payload modifie.

Validation : compile/assemble intranetRelease OK, assembleUltraDebug OK, `aapt` confirme 57 / 0.9.47, `apksigner` OK v1/v2 sur les deux APK de recette.

## Revision appliquee - 2026-07-01 - v0.9.46

Lot visuel Lot D realise : application des ecarts P0/P1 signales par Claude sur l'accueil atelier natif.

Effet visuel : header accueil navy uni, CTA scan or uni, cartes KPI en rayon 18dp avec bordure et badge pastel par statut. Les chiffres KPI restent en texte navy uniforme, comme dans la maquette.

Effet fonctionnel : aucun changement d'endpoint, de payload, de workflow scan ou de regle metier. L'application reste Kotlin native et ne charge pas le site Python en WebView.

Validation : compile/assemble intranetRelease OK, `aapt` confirme 56 / 0.9.46, `apksigner` OK v1/v2. Verification visuelle sur telephone cible encore recommandee.
## Revision appliquee - 2026-07-01 - v0.9.45

Lot contrat v2.29.0 realise : l'APK lit `warn_quality_overwrite` / `warn_quality_reason` depuis `scan/check` et affiche un dialogue natif avant d'ouvrir l'ecran QC lorsqu'une reecriture est possible.

Effet fonctionnel : en scan production simple et par lot, l'operateur doit confirmer avant de modifier des controles qualite deja enregistres ou des produits avances. Annuler conserve le lot et n'ouvre pas le QC.

Effet architectural : pas de recalcul metier cote Kotlin. Le serveur reste la source de verite ; l'APK se limite a l'affichage et a l'orchestration UI.

Validation : compile/assemble intranetRelease OK, `aapt` confirme 55 / 0.9.45, `apksigner` OK v1/v2, tests Python ciblant le contrat QC et mobile : 25 passed.
## Revision appliquee - 2026-07-01 - v0.9.44

Lot B prod realise apres audit Claude Lot A : affichage complet des retours `quality/save`.

Effet fonctionnel : l'APK conserve et affiche `message`, `errors` et `attention_serials` renvoyes par le serveur, meme lorsque l'ecran qualite recharge le contexte du lot apres sauvegarde.

Comportement attendu inchange : aucun endpoint, payload ou workflow modifie. Les dialogues de lot qualite affichent simplement le feedback serveur en plus du message d'orientation existant.

Limite assumee : pas encore de tests JVM Android faute de dependance JUnit dans le cache offline.
## Revision appliquee - 2026-07-01 - v0.9.43

Lot 13 SOLID realise : extraction de la preparation locale des actions logistique dans `logistics/LogisticsActionPreparer.kt`.

Effet architectural : `MainActivity.kt` ne porte plus en double les controles communs bundle/expedition (lot non vide, numero de commande, nettoyage des champs, client connu). L'activite orchestre l'UI et l'appel API.

Comportement attendu inchange : memes messages de blocage, memes champs `system_fields` / `custom_fields`, memes `serials`, aucun endpoint modifie. Le serveur reste source de verite pour les regles metier finales.

Limite assumee : pas encore de tests JVM faute de dependance JUnit dans le cache offline.
## Revision appliquee - 2026-07-01 - v0.9.42

Lot 12 SOLID realise : extraction des builders de payloads de champs personnalises et logistique dans `customfields/CustomFieldPayloadBuilder.kt` et `logistics/LogisticsPayloadBuilder.kt`.

Effet architectural : `MainActivity.kt` lit encore les widgets Android, mais ne porte plus la regle de nettoyage/fusion des champs ni la creation des `MobileLogisticsItem` par serial.

Comportement attendu inchange : memes maps `custom_fields`, memes `items`, meme priorite champ produit > champ lot pour la logistique, et conservation des champs de fabrication vides pour laisser la validation serveur repondre.

Limite assumee : pas encore de tests JVM faute de dependance JUnit dans le cache offline.
## Revision appliquee - 2026-07-01 - v0.9.41

Lot 11 SOLID realise : extraction des formats de date dans `format/MobileDateFormatter.kt`.

Effet architectural : `MainActivity.kt` ne depend plus directement de `SimpleDateFormat`, `Date` et `Locale`. Les formats utilises par les exports, les dates fabrication et les noms de fichiers sont centralises.

Comportement attendu inchange : memes patterns `yyyy-MM-dd HH:mm:ss`, `yyyy-MM-dd` et `yyyyMMdd_HHmmss`.

Limite assumee : pas encore de tests JVM faute de dependance JUnit dans le cache offline.

## Revision appliquee - 2026-07-01 - v0.9.40

Lot 10 SOLID realise : extraction des modeles d'ecran Android dans `ui/EditorModels.kt`.

Effet architectural : `MainActivity.kt` ne porte plus les data classes d'editeurs UI en fin de fichier. Elles restent dans un package UI explicite, car elles dependent encore de widgets Android (`EditText`, `Spinner`, `CheckBox`).

Comportement attendu inchange : memes champs, memes formulaires, meme rendu et memes workflows atelier.

Limite assumee : ces modeles ne sont pas encore purs JVM ; leur extraction sert d'abord a nettoyer le god-file et clarifier les responsabilites.

## Revision appliquee - 2026-07-01 - v0.9.39

Lot 9 SOLID realise : extraction des modeles locaux de scan dans `scan/ScanModels.kt`.

Effet architectural : `OfflineScan`, `BatchStage` et `ScannerMode` ne vivent plus dans `MainActivity.kt`. Les modules `demo` et `storage` dependent maintenant du module `scan`, ce qui clarifie leur role et prepare des tests JVM.

Comportement attendu inchange : aucune modification du flux scanner, des statuts de lot, du mode demo ou du format de persistance.

Limite assumee : les modeles d'editeurs UI restent dans `MainActivity.kt` car ils dependent directement de widgets Android.

## Revision appliquee - 2026-07-01 - v0.9.38

Lot 8 SOLID realise : extraction de la persistance JSON des scans hors ligne dans `storage/OfflineScanStore.kt`.

Effet architectural : `MainActivity.kt` ne lit/ecrit plus directement la preference `scans` et ne porte plus le `TypeToken` Gson. Elle garde seulement la liste en memoire et delegue le chargement/sauvegarde au store local.

Comportement attendu inchange : meme format JSON local, meme deduplication par numero de serie, meme restauration de l'index courant apres chargement.

Limite assumee : le modele `OfflineScan` reste dans le package principal pour eviter un deplacement trop large dans ce lot.

## Revision appliquee - 2026-07-01 - v0.9.37

Lot 7 SOLID realise : extraction des preferences locales de session et de zoom dans `storage/MobilePreferences.kt`.

Effet architectural : `MainActivity.kt` ne connait plus directement les cles `site_url`, `site_username` et `scanner_zoom_ratio`. Elle garde encore la persistance JSON des scans hors ligne pour un lot separe, afin de ne pas melanger plusieurs refactors.

Comportement attendu inchange : meme memorisation de l'URL debug, meme identifiant pre-rempli, meme reset URL en release, meme conservation du zoom camera.

Limite assumee : les tests unitaires JVM restent a preparer lorsque la dependance JUnit sera disponible hors mode offline.

## Revision appliquee - 2026-07-01 - v0.9.36

Lot 6 SOLID realise : extraction de la lecture des reponses HTTP et du parsing JSON API dans `api/MobileApiResponseReader.kt`.

Effet architectural : `MainActivity.kt` garde l'orchestration UI et les cas d'usage terrain, mais ne lit plus directement les corps Retrofit ni les erreurs JSON du site. La traduction technique `ResponseBody` / `Gson` / message HTTP est isolee dans une classe d'infrastructure reutilisable.

Comportement attendu inchange : memes endpoints mobiles, memes messages d'erreur issus du site, aucun changement de contrat backend, aucune migration et aucune modification visuelle.

Limite assumee : les tests unitaires JVM restent a preparer lorsque la dependance JUnit sera disponible hors mode offline.
## Revision appliquee - 2026-07-01 - v0.9.35

Lot 5 SOLID realise : extraction de la verification des lots ultra-debug dans `demo/OfflineDemoBatchWorkflow.kt`.

Effet architectural : `MainActivity.kt` garde les transitions d'ecran et l'etat du lot, mais ne decide plus directement quels scans demo logistique sont acceptes/refuses ni quels scans demo production doivent etre affectes.

Limite assumee : les tests unitaires JVM restent a preparer lorsque la dependance JUnit sera disponible hors mode offline.

## Revision appliquee - 2026-07-01 - v0.9.34

Lot 4 SOLID realise : extraction des donnees ultra-debug dans `demo/OfflineDemoData.kt`.

Effet architectural : `MainActivity.kt` garde le rendu des ecrans demo, mais ne fabrique plus directement les produits, clients, stats et lots precharges. Le mode demo reste local, sans NAS ni API.

Limite assumee : les tests unitaires JVM restent a preparer lorsque la dependance JUnit sera disponible hors mode offline.

## Revision appliquee - 2026-06-30 - v0.9.33

Lot 3 SOLID realise : extraction de la protection anti-doublon dans `scan/ScanDuplicateGuard.kt`.

Effet architectural : `MainActivity.kt` ne stocke plus directement les quatre valeurs `last...` liees aux lectures QR. La fenetre historique de 1600 ms reste conservee pour les scans bruts et les serials resolus.

Limite assumee : les tests unitaires JVM restent a preparer lorsque la dependance JUnit sera disponible hors mode offline.

## Revision appliquee - 2026-06-30 - v0.9.32

Lot 2 SOLID realise : extraction de la coordination de resolution token dans `scan/ScanTokenResolver.kt`.

Effet architectural : `MainActivity.kt` injecte l'appel API mobile `resolve-token`, mais ne porte plus la decision `Serial` / `ProductToken` / `Blank` ni la normalisation finale du serial resolu. Le module `scan` porte maintenant le resultat `ScanSerialResolution`.

Limite assumee : les tests unitaires JVM ne sont pas ajoutes tant que la dependance JUnit n'est pas disponible en cache Gradle offline.
## Revision appliquee - 2026-06-30 - v0.9.31

Lot 1 SOLID realise : extraction de la resolution locale des lectures QR dans `scan/ScanInputResolver.kt`.

Effet architectural : `MainActivity.kt` garde l'orchestration UI/API, mais ne porte plus directement le parsing `?sn=`, `/p/<token>` et valeur brute. Le nouveau resolver reste pur Kotlin/JVM pour faciliter l'ajout de tests unitaires sans demarrer Android.

Comportement attendu inchange : ancien QR `?sn=<serial>`, nouveau QR opaque `/p/<token>` resolu ensuite via API mobile, et saisie brute de numero de serie.

## Evaluation demandee par SKILL.md

Modele ou agent utilise : Codex
Version reellement connue : non exposee par le runtime local
Niveau d'effort estime : moyen pour l'audit, eleve pour une refonte SOLID complete
Comprehension actuelle du projet mobile : environ 75 %
Confiance dans ce premier lot : environ 85 %
Capacites pertinentes : fortes pour audit, build, decoupage progressif Kotlin/API
Risques principaux : casser les flux atelier si refactor massif sans tests Android automatises
Hypotheses prises : conserver l'APK Kotlin natif, ne pas modifier le backend, ne pas changer les contrats API
Questions bloquantes : aucune pour l'audit ; la refonte du scan tokenise attendra la spec Claude exacte

## Verdict court

L'APK fonctionne comme application terrain native, mais il ne respecte pas encore proprement les principes SOLID.
Le probleme principal est un god-file Android : `MainActivity.kt` concentre l'interface, la navigation, les appels API, la demo locale, les regles de scan, les formulaires et une partie des validations de flux.

Conformite globale estimee : environ 35 %.
Ce chiffre n'est pas une mesure mathematique ; il indique surtout que le code est encore tres couple malgre des contrats API explicites.

## Mesures observees

- `MainActivity.kt` : 4110 lignes.
- Fonctions detectees dans `MainActivity.kt` : environ 155.
- Plus gros blocs approximatifs :
  - `renderManufacturingScreen` : environ 102 lignes.
  - `setupActions` : environ 98 lignes.
  - `verifyLogisticsBatch` : environ 97 lignes.
  - `renderProductEditor` : environ 89 lignes.
  - `saveBatchAssignments` : environ 88 lignes.
  - `showQualityScreen` : environ 81 lignes.
  - `showScannerModePicker` : environ 80 lignes.
- `ApsysApi.kt` : interface Retrofit + tous les DTOs dans un seul fichier.
- `ApiClient.kt` et `QrAnalyzer.kt` sont petits et plutot bien isoles.

## Analyse SOLID

### S - Responsabilite unique

Etat : non respecte pour `MainActivity.kt`.

Responsabilites melangees :

- rendu UI natif ;
- navigation entre ecrans ;
- configuration API ;
- lancement camera ;
- parsing QR ;
- stockage local des scans ;
- mode demo ;
- orchestration production/logistique/QC ;
- construction de payloads API ;
- affichage des erreurs.

Impact : toute evolution visuelle ou metier expose un risque de regression large.

### O - Ouvert / ferme

Etat : partiel.

Les variantes Gradle (`debug`, `ultraDebug`, `intranetRelease`, `release`) sont extensibles.
En revanche, les nouveaux modes ou nouvelles regles de scan imposent de modifier directement `MainActivity.kt`.

### L - Substitution

Etat : peu applicable aujourd'hui.

Il n'y a presque pas d'abstractions substituables. Les appels API et le mode demo ne passent pas par un contrat commun, donc on ne peut pas tester/remplacer facilement les sources de donnees.

### I - Interfaces ciblees

Etat : partiel.

`ApsysApi` est ciblee sur Retrofit, mais trop large : elle regroupe login, produits, fabrication, logistique, QC, users, serials et exports.
Les DTOs sont explicites, ce qui est positif, mais ils devraient etre classes par domaine.

### D - Inversion des dependances

Etat : faible.

`MainActivity` depend directement de Retrofit, CameraX, vues Android, BuildConfig, SharedPreferences et de la logique de workflow.
Les cas d'usage mobiles ne sont pas testables sans l'activite Android.

## Points conformes a conserver

- L'APK reste Kotlin natif, sans WebView.
- Les contrats API mobiles sont explicites dans `ApsysApi.kt`.
- Les variantes Gradle isolent bien ultra-debug / intranet / release.
- Les statuts v2.23+ et champs specifiques sous-ensemble ont ete integres sans modifier le backend.
- `QrAnalyzer.kt` a une responsabilite claire : analyser les codes detectes.
- `ApiClient.kt` est mieux separe que le reste, meme s'il pourra recevoir une interface plus tard.

## Architecture cible progressive

Objectif : tendre vers une Clean Architecture legere, pas vers une explosion artificielle en micro-fichiers.

Cible proposee :

```text
com.apsystech.qrscanner/
  api/
    ApsysApi.kt
    dto/
  core/
    AppSession.kt
    BuildChannel.kt
    ResultText.kt
  scan/
    QrAnalyzer.kt
    ScanTokenResolver.kt
    ScanWorkflow.kt
    ScannerMode.kt
  logistics/
    LogisticsGate.kt
    LogisticsPayloadBuilder.kt
  manufacturing/
    ManufacturingPayloadBuilder.kt
  demo/
    DemoRepository.kt
    DemoFixtures.kt
  ui/
    MainActivity.kt
    home/
    scanner/
    logistics/
    manufacturing/
    quality/
```

Principe applique au souhait '1 fonction par fichier' : ne pas le faire mecaniquement partout, mais viser une responsabilite claire par fichier. Les petites fonctions pures de regle metier peuvent etre isolees par domaine quand elles sont testables et reutilisables.

## Lots recommandes

### Lot 1 - Securiser les contrats et l'environnement

Deja amorce par ce lot : doc environnement propre + script de build propre + audit SOLID.
Ne change pas le comportement runtime.

### Lot 2 - Extraire le domaine scan/logistique sans changer l'UI

Extraire des fonctions pures :

- normalisation de serial / QR ;
- gate logistique `Produit fabrique + Stock` ;
- construction des `MobileLogisticsItem` ;
- messages d'erreur metier.

Tests Kotlin/JVM souhaites si le projet ajoute une dependance de test Android/Kotlin adaptee.

### Lot 3 - Extraire demo locale

Sortir les fixtures et reponses ultra-debug de `MainActivity.kt` vers `demo/`.
Gain : moins de risque de melanger donnees simulees et logique connectee.

### Lot 4 - Decouper l'UI par ecran

Extraire progressivement : accueil, choix scanner, logistique, fabrication, QC, produits.
Chaque extraction doit conserver les callbacks existants et etre verifiee par build APK.

### Lot 5 - Introduire une couche use-case mobile

Créer des cas d'usage simples : `VerifyLogisticsBatch`, `SaveManufacturing`, `ShipBatch`, `CreateBundle`.
L'activite orchestre seulement les interactions UI.

## Ce qu'il ne faut PAS faire maintenant

- Ne pas reecrire toute l'app en Compose sans decision explicite.
- Ne pas remplacer l'APK par une WebView.
- Ne pas modifier les regles metier uniquement cote Android.
- Ne pas changer les endpoints mobiles sans spec serveur.
- Ne pas toucher aux migrations Alembic ou au backend pour corriger une dette Android.
- Ne pas faire un decoupage massif sans build vert a chaque lot.

## Tests et validations minimales pour chaque prochain lot

- `:app:compileIntranetReleaseKotlin`
- `:app:assembleIntranetRelease`
- `aapt dump badging` pour verifier `versionCode` / `versionName`
- `apksigner verify` pour verifier l'installation possible
- Test manuel ultra-debug : navigation accueil -> scanner -> production/logistique
- Test manuel intranet : login, scan production, scan logistique, bundle/expedition

## Conclusion

L'APK est exploitable, mais il est fragile architecturalement.
La priorite n'est pas de tout casser pour faire joli : il faut d'abord extraire les regles pures et les builders de payloads, puis decouper l'UI ecran par ecran.
