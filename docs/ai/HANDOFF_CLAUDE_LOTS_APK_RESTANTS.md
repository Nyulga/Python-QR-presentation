# Handoff Codex vers Claude - Lots APK restants

Date : 2026-07-02
Decision PO : Claude reprend les lots de code restants de l'application mobile native Kotlin.
Role Codex apres transfert : verification de coherence finale, revue des contrats, revue de recette et avis GO/NO-GO.

## 1. Intention

Codex ne poursuit plus le codage direct des prochains lots `mobile-android/`.

Claude peut maintenant modifier `mobile-android/` pour terminer le refactor SOLID et les adaptations mobile, a condition de respecter les garde-fous ci-dessous.

La priorite reste la sortie prod, pas un refactor theorique complet.

## 2. Point de depart confirme

- Branche de travail observee par Codex : `hardening/lot4-qr-opaque`.
- Derniere APK construite par Codex : `0.9.49` / `versionCode 59`.
- Dernier commit Codex APK : `b905e7d3 refactor(mobile): extraire les dialogues de lot`.
- Dernier etat fonctionnel connu : builds `intranetRelease` et `ultraDebug` OK, `aapt` OK, `apksigner` OK v1/v2.
- Avancement estime au transfert : SOLID mobile environ 41 %, APK prod environ 83 %, produit final environ 74 %.

## 3. Lots APK transferes a Claude

### M16 - Rendu liste scans / tableau serials

Objectif : sortir le rendu de la liste de scans et du tableau de numeros de `MainActivity.kt`.

Fichiers probables :

- `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/ui/ScanListRenderer.kt`
- `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/ui/SerialTableRenderer.kt`
- `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/MainActivity.kt`

Garde-fou : aucun changement de workflow scan, de stockage local ou de payload API.

### M21 - Filet de tests avant payloads sensibles

Objectif : ajouter des tests JVM utiles si Gradle/JUnit le permettent.

Priorite des tests :

- resolution QR/token ;
- builders de payload existants ;
- futurs builders qualite/fabrication ;
- formats dates et stockage local pur si testable.

Si JUnit n'est pas disponible en cache offline, documenter le blocage et utiliser une comparaison JSON avant/apres pour M17/M18.

### M17 - Qualite : payload + feedback

Objectif : extraire la construction des payloads `quality/save` et la presentation du feedback serveur.

Fichiers probables :

- `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/quality/QualityPayloadBuilder.kt`
- `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/ui/QualityFeedbackPresenter.kt`
- `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/MainActivity.kt`

Garde-fous :

- conserver `message`, `errors`, `attention_serials` ;
- conserver tous les champs QC transmis ;
- ne pas recalculer cote APK les regles metier serveur ;
- comparer le JSON emis avant/apres si les tests JVM ne couvrent pas le cas.

### M18 - Fabrication / stock

Objectif : extraire la preparation des payloads `manufacturing/save` et `manufacturing/stock`.

Fichiers probables :

- `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/manufacturing/ManufacturingPayloadBuilder.kt`
- `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/manufacturing/ManufacturingWorkflow.kt`
- `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/MainActivity.kt`

Garde-fous :

- ne perdre aucun champ global ;
- ne perdre aucun champ specifique par serial ;
- garder les champs vides lorsque le serveur doit valider et repondre ;
- recette obligatoire sur fin fabrication et mise en stock.

### M19 - Ecrans produit / serial admin

Objectif : isoler progressivement les ecrans produit et administration serials.

Fichiers probables :

- `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/ui/product/`
- `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/ui/serials/`
- `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/MainActivity.kt`

Garde-fou : ne pas renommer les actions ni modifier les endpoints admin.

### M20 - DTO/API et contrat References

Objectif : integrer le contrat References / designations quand Claude backend publie C15-bis.

Regle stricte :

- ne pas livrer une APK qui exige `reference_id` tant que le backend ne renvoie/accepte pas reellement les champs ;
- garder la degradation propre 2 niveaux si `references` et `reference_tree` sont absents ;
- quand C15-bis est confirme, ajouter `reference_id`, `reference_code`, `reference_designation`, `references`, `reference_tree` et la cascade Famille -> Sous-ensemble -> Reference ;
- l'operateur ne cree jamais de reference cote APK.

### M22 - Visuel C18 : tabbar, tokens, logistique / bundle / stock

Objectif : appliquer cote APK native les specs visuelles C18 fournies par Claude dans `docs/design/mobile-app/SPECS_VISUELLES_LOT_C18.md`.

Perimetre cible :

- tabbar : couleurs actif/inactif, fond et bordure haute ;
- tokens visuels consolides : or, navy, lignes, gris-bleu, pastilles mint/tan/rouge doux/bleu ;
- ecrans Logistique / Bundle / Stock : cartes 18dp + bordure, pastilles semantiques, boutons or plein flat, bandeaux d'erreur rouge doux.

Garde-fous :

- ne pas renommer les onglets tant que le PO n'a pas fige le jeu canonique ;
- ne pas modifier les destinations de navigation ;
- ne jamais masquer une erreur metier pour des raisons visuelles ;
- ne pas toucher aux endpoints ni aux payloads ;
- garder l'application native Kotlin, sans WebView du site Python.

Priorite : non bloquant RC. Peut etre fait apres M16, ou plus tard si les lots M17/M18 passent devant pour securiser les payloads.

## 4. Ordre recommande

1. M16, car c'est du rendu et le risque contrat est faible.
2. M21, ou a defaut un protocole de comparaison JSON avant/apres.
3. M17, avec verification stricte `quality/save`.
4. M18, avec verification stricte fabrication/stock.
5. M19, seulement apres stabilisation des workflows critiques.
6. M20 uniquement apres C15-bis backend References.
7. M22 visuel C18 quand le PO veut prioriser le polissage : non bloquant RC, sans renommage d'onglets avant arbitrage.

## 5. Regles de code pour Claude

- Conserver l'application native Kotlin, pas de WebView du site Python.
- Garder les commentaires utiles en francais.
- Respecter "une responsabilite claire par fichier", sans micro-decoupage artificiel.
- Ne pas placer de regle metier critique uniquement cote APK.
- Ne pas modifier le backend dans le meme commit qu'un lot APK.
- Ne pas versionner APK, keystore, cache Gradle, `local.properties`.
- Ne jamais utiliser `git add -A` dans cet arbre multi-agents.
- Bumper `versionName` et `versionCode` a chaque APK livree.

## 6. Validation minimale par lot Claude

Pour chaque lot APK :

```powershell
.\gradlew.bat :app:compileIntranetReleaseKotlin --offline --no-daemon
.\gradlew.bat :app:assembleIntranetRelease --offline --no-daemon
.\gradlew.bat :app:assembleUltraDebug --offline --no-daemon
```

Puis verifier :

- `aapt dump badging` sur intranet et ultra-debug ;
- `apksigner verify --verbose` sur intranet et ultra-debug ;
- chemins, versions, tailles et SHA256 dans le pack recette.

## 7. Documents a tenir a jour par Claude

- `docs/ai/CANAL_AUDIT_POUR_CODEX.md` : ce que Claude a fait et ce que Codex doit verifier.
- `docs/ai/CODEX_TO_CLAUDE.md` : Claude peut lire les reponses de Codex mais evite d'ecraser les notes existantes.
- `mobile-android/README_VERSION.txt` : version APK courante.
- `mobile-android/README.md` : uniquement si les commandes, variantes ou contrats changent.
- `mobile-android/docs/AUDIT_SOLID_APK_2026-06-30.md` : etat du refactor.
- `docs/ai/PACK_APK_RECETTE_TERRAIN_2026-07-01.md` : APK livrees et SHA256.

## 8. Verification finale attendue de Codex

Quand Claude declare les lots termines, Codex relit :

- coherence architecture SOLID ;
- absence de regression des contrats API ;
- coherence avec Alembic v2.24+ et la campagne References ;
- coherence visuelle avec les specs C18 / M22 ;
- build et signatures APK ;
- documents de recette et GO/NO-GO ;
- absence de fichiers sensibles ou artefacts versionnes.

Codex ne valide pas une prod-candidate si un payload critique a ete refactore sans test, sans comparaison JSON ou sans recette manuelle documentee.
