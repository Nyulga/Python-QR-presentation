# Mission prod APK mobile - Coordination Codex / Claude

Date : 2026-07-01
Dernier avenant : 2026-07-02
Pilote initial : Codex
Pilote des lots de code APK restants : Claude
Objectif prioritaire : sortir une APK mobile prod-candidate stable.
Objectif secondaire : poursuivre le refactor SOLID uniquement lorsqu'il reduit le risque prod.

## 1. Intention

Cette mission organise le travail entre Codex et Claude pour finaliser l'application mobile native Kotlin Innled QR.

La priorite n'est plus de finir un refactor SOLID theorique a 100 %. La priorite est :

1. conserver toutes les fonctions actuelles de l'APK ;
2. stabiliser les parcours atelier critiques ;
3. garantir la compatibilite avec le backend Python actuel ;
4. rester aligne avec le socle Alembic v2.24.0 ou plus recent ;
5. livrer des APK testables et installables ;
6. documenter clairement les validations et le rollback.

Depuis l'avenant du 2026-07-02, Claude reprend aussi le codage des lots APK restants. Codex passe en role de controle final : coherence architecture, contrats API, build, recette, documentation et avis GO/NO-GO.

Le transfert detaille est documente dans `docs/ai/HANDOFF_CLAUDE_LOTS_APK_RESTANTS.md`.

## 2. Socle technique obligatoire

Le travail peut se faire sur une branche de mission, pas forcement directement sur `main`.

En revanche, toute branche utilisee pour une release candidate doit etre alignee avec le socle Alembic recent :

- base minimale : merge Alembic v2.24.0, commit de reference connu `4d8de03e` ou descendant equivalent ;
- ne jamais reintroduire de DDL au demarrage dans `app/core/database.py` ;
- ne jamais reintroduire `ensure_quality_control_schema()` ;
- nouvelle colonne/table = nouvelle revision Alembic, jamais `ALTER` au boot ;
- deploiement backend = migrations Alembic appliquees avant demarrage de l'app ;
- si un conflit ramene une ancienne version de `database.py`, garder la version courte v2.24+ : engine, `SessionLocal`, `get_db`, pas de schema mutating au boot.

Pour l'APK, aucun changement Alembic n'est necessaire sauf decision explicite de contrat backend.

## 3. Dossiers de travail

### Codex - verification finale APK

Dossier principal a relire :

```text
D:\New project\mobile-android
```

Zones Codex autorisees en verification :

- `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/` en lecture/revue ;
- `mobile-android/app/src/main/res/` en lecture/revue ;
- `mobile-android/app/build.gradle.kts` en lecture/revue ;
- `mobile-android/README.md` en lecture/revue ;
- `mobile-android/README_VERSION.txt` en lecture/revue ;
- `mobile-android/docs/` en lecture/revue ;
- `docs/ai/CODEX_TO_CLAUDE.md`
- `docs/ai/PROJECT_MEMORY.md`
- `docs/ai/SESSIONS_IA_SYNC.md`

Codex peut lire le backend Python et l'APK pour verifier les contrats, mais ne reprend le codage direct que si le PO le redemande explicitement.

### Claude - proprietaire des lots APK restants + backend / recette / design

Dossiers de reference :

```text
D:\New project
D:\New project\mobile-android
```

Zones Claude recommandees :

- `mobile-android/app/src/main/kotlin/` pour les lots APK restants M16-M21 ;
- `mobile-android/app/src/main/res/` pour les ajustements visuels natifs ;
- `mobile-android/app/build.gradle.kts` pour les bumps de version et variantes si necessaire ;
- `app/api/routes/mobile.py` pour audit contrat, tests ou correctif serveur necessaire ;
- `tests/test_mobile*.py` ou nouveaux tests API mobile ;
- `docs/ai/CANAL_AUDIT_POUR_CODEX.md` pour transmettre les consignes APK ;
- `docs/ai/RAPPORT_RECETTE_APK_PROD.md` si Claude cree un rapport de recette ;
- `docs/design/` pour specs visuelles, screenshots, ecarts maquette ;
- documentation de deploiement backend si elle est liee au socle Alembic.

Claude peut maintenant appliquer les modifications Kotlin, mais doit garder des lots sequentiels et buildables. Les APK generes dans `mobile-android/app/build/outputs/` restent des artefacts locaux a documenter, pas a versionner.

## 4. Fichiers de communication

### Fichiers a utiliser

| Fichier | Proprietaire principal | Usage |
|---|---|---|
| `docs/ai/MISSION_PROD_APK_SOLID_CODEX_CLAUDE.md` | Codex | Contrat de mission et repartition des lots. |
| `docs/ai/HANDOFF_CLAUDE_LOTS_APK_RESTANTS.md` | Codex | Transfert detaille des lots APK restants vers Claude. |
| `docs/ai/CANAL_AUDIT_POUR_CODEX.md` | Claude | Questions, specs backend/API, ecarts recette, demandes a appliquer cote APK. |
| `docs/ai/CODEX_TO_CLAUDE.md` | Codex | Reponses Codex, APK livrees, decisions Kotlin, validations build. |
| `docs/ai/SESSIONS_IA_SYNC.md` | Codex + Claude | Verrous souples, etat des sessions, collisions a eviter. |
| `docs/ai/PROJECT_MEMORY.md` | Codex | Memoire operationnelle compacte de reprise. |
| `mobile-android/docs/AUDIT_SOLID_APK_2026-06-30.md` | Codex | Etat du refactor SOLID mobile et lots realises. |
| `mobile-android/docs/ENVIRONNEMENT_APK_PROPRE.md` | Codex | Procedure de build propre APK. |

### Fichiers a ne pas creer

- Ne pas creer un nouveau `CLAUDE_TO_CODEX.md` versionne : le nom historique est local/gitignored et peut contenir des infos sensibles.
- Ne pas creer de fichier contenant IP NAS, chemin NAS, mots de passe, token, domaine reel ou secret.
- Ne pas versionner d'APK, keystore, `local.properties`, cache Gradle ou artefact de build.
- Ne pas creer un second canal parallele si `CANAL_AUDIT_POUR_CODEX.md` ou `CODEX_TO_CLAUDE.md` suffit.

## 5. Regles de pilotage

Codex pilote maintenant :

- verification finale de coherence ;
- revue des contrats API mobiles ;
- controle des builds et signatures declares par Claude ;
- avis GO/NO-GO avec Claude ;
- arbitrage si un lot APK risque de casser un workflow prod.

Claude pilote maintenant :

- ordre et implementation des lots APK restants ;
- decoupage Kotlin restant ;
- build et verification APK apres chaque lot ;
- choix des corrections Android dans le respect de ce handoff ;
- verification des contrats API mobiles ;
- tests backend/Python des endpoints mobiles ;
- recette fonctionnelle atelier ;
- analyse visuelle/design et ecarts avec la maquette ;
- signalement des regressions possibles cote serveur.

Regles communes :

- un lot = un proprietaire = une zone de fichiers claire ;
- ne jamais faire `git add -A` dans ce contexte multi-agents ;
- annoncer le pourcentage global approximatif a chaque gros point d'avancement ;
- commentaires et documentation en francais pour tout code non trivial cree ou modifie ;
- conserver le principe "une responsabilite claire par fichier" plutot qu'un micro-decoupage mecanique "une fonction par fichier" ;
- aucune regle metier critique ne doit exister uniquement cote APK.

## 6. Lots de travail proposes

### Lot A - Contrats backend mobiles

Responsable : Claude

Objectif : verifier que les endpoints consommes par l'APK sont stables et documentes.

Perimetre :

- `/api/mobile/login`
- `/api/mobile/me`
- `/api/mobile/scan/check`
- `/api/mobile/resolve-token`
- `/api/mobile/manufacturing`
- `/api/mobile/manufacturing/save`
- `/api/mobile/manufacturing/stock`
- `/api/mobile/logistique/context`
- `/api/mobile/bundle/create`
- `/api/mobile/ship`
- `/api/mobile/quality`
- `/api/mobile/quality/save`

Livrable attendu :

- note dans `docs/ai/CANAL_AUDIT_POUR_CODEX.md` ;
- mention des champs obligatoires, erreurs possibles, statuts attendus, payloads exacts ;
- tests Python ajoutes ou confirmes si necessaire.

Codex ne commence pas de modification Kotlin liee a un contrat ambigu tant que Claude n'a pas tranche dans le canal.

### Lot B - Stabilisation workflows APK

Responsable : Claude, avec verification finale Codex

Objectif : extraire seulement les workflows qui reduisent le risque prod.

Perimetre prioritaire :

- scan production ;
- scan logistique ;
- verification `Produit fabrique + Stock` ;
- fin de fabrication ;
- mise en stock ;
- bundle ;
- expedition ;
- erreurs API et messages utilisateur.

Fichiers possibles :

- `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/logistics/`
- `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/manufacturing/`
- `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/scan/`
- `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/api/`

Critere de fin :

- build `compileIntranetReleaseKotlin` OK ;
- build `assembleIntranetRelease` OK ;
- `aapt` confirme la version ;
- `apksigner verify` OK ;
- aucune regression volontaire de contrat API.

### Lot C - Recette prod atelier

Responsable : Claude

Objectif : produire une checklist terrain exploitable par le PO.

Scenarios minimaux :

- installation APK par-dessus l'ancienne ;
- login intranet ;
- scan QR opaque `/p/<token>` ;
- scan ancienne URL `?sn=` ;
- saisie manuelle serial ;
- scan production par lot ;
- fin de fabrication avec champs globaux et specifiques ;
- mise en stock ;
- controle qualite ;
- scan logistique ;
- creation bundle ;
- expedition sans bundle ;
- mode ultra-debug sans NAS ;
- erreurs reseau / session expiree.

Livrable attendu :

- `docs/ai/RAPPORT_RECETTE_APK_PROD.md` si besoin ;
- synthese courte dans `docs/ai/CANAL_AUDIT_POUR_CODEX.md`.

### Lot D - Ajustements visuels natifs

Responsable : Claude pour l'audit et le Kotlin, Codex pour la coherence finale.

Objectif : verifier l'ecart avec la maquette sans transformer l'APK en WebView.

Regles :

- Claude peut fournir screenshots, mesures, ecarts visuels et priorites ;
- Codex applique dans `mobile-android/` ;
- aucun changement visuel ne doit casser les workflows ou masquer une erreur metier ;
- conserver l'app native Kotlin.

### Lot E - Release candidate

Responsable : Claude pour build/livraison, Codex pour controle final.

Objectif : produire une RC installable.

Builds attendus :

- `ultraDebug` pour test sans NAS ;
- `intranetRelease` pour atelier HTTP intranet ;
- `release` seulement si URL HTTPS et signature prod sont pretes.

Livrables :

- APK generees localement ;
- versionName/versionCode documentes ;
- commit Git ;
- note dans `CODEX_TO_CLAUDE.md` ;
- procedure de rollback.

### Lot F - Go / No-Go prod

Responsables : Codex + Claude

Objectif : decider si la RC peut partir en prod.

Go si :

- tous les parcours critiques passent ;
- l'APK s'installe et se lance sur telephone cible ;
- backend aligne Alembic v2.24+ ;
- aucune erreur critique non expliquee ;
- rollback connu ;
- version et commit identifies.

No-Go si :

- divergence contrat API ;
- statut/metier incoherent ;
- crash sur parcours critique ;
- signature ou installation instable ;
- backend non migre a head Alembic ;
- doute sur une donnee prod.

## 7. Definition de "prod-candidate"

Une APK est prod-candidate quand :

- l'application reste native Kotlin ;
- elle ne charge pas le site Python en WebView ;
- les parcours atelier existants sont conserves ;
- le mode production et le mode logistique restent distincts ;
- les QR opaques et les anciennes etiquettes restent compatibles ;
- les champs specifiques par serial sont affiches/sauvegardes ;
- les statuts v2.23+ sont respectes ;
- l'APK est signee et installable ;
- le backend cible est a jour Alembic ;
- les tests et controles manuels sont documentes.

## 8. Avancement de reference

Etat au 2026-07-01 apres les lots APK `0.9.47` et `0.9.48` :

- refactor SOLID APK : environ 39 % ;
- objectif APK prod-candidate : environ 82 % hors recette telephone finale ;
- objectif produit final : environ 73 % tant que le backend cible n'est pas merge/deploye et que la recette terrain n'est pas jouee ;
- derniere APK construite par Codex : `0.9.48`, `versionCode 58` ;
- dernier commit Codex APK connu : `711827a1 refactor(mobile): centraliser les dialogues action`.

Etat structural confirme :

- `MainActivity.kt` reste le god-file principal, mais plusieurs responsabilites ont deja ete sorties : scan input, token resolver, anti-doublon, stockage local, demo, format dates, payloads custom/logistique, preparateur logistique, modeles UI, warning QC, dialogues action simples ;
- `ApsysApi.kt` reste un fichier mixte interface Retrofit + DTOs ;
- le backend/reference design est sous pilotage Claude et peut modifier le contrat mobile plus tard ;
- l'APK ne doit pas anticiper ce contrat tant que Claude ne l'a pas fige dans `CANAL_AUDIT_POUR_CODEX.md`.

Estimation avec repartition Codex / Claude :

- RC APK utilisable : 2 a 3 sessions actives si aucun nouveau contrat mobile n'arrive ;
- refactor SOLID robuste mais prudent : 8 a 12 petits lots supplementaires ;
- refactor SOLID complet apres prod : a poursuivre separement, sans bloquer la sortie terrain.

## 9. Decoupage SOLID v2 - Codex / Claude

### 9.1 Evaluation courte selon `SKILL.md`

```text
Tache demandee : decouper le refactor SOLID APK entre Codex et Claude.
Modele ou agent recommande : Codex pilote APK + Claude pilote contrats backend/recette/design.
Pourquoi ce choix : Codex connait le Kotlin mobile et a deja livre les APK ; Claude connait le backend, Alembic, la recette et les specs visuelles.
Modeles ou agents alternatifs : Claude peut auditer le Kotlin, mais ne doit pas modifier `mobile-android/` sans accord Codex.
Limites connues : pas de tests Android instrumentes complets ; dependance JUnit non confirmee en cache offline ; recette telephone reelle non jouee ici.
Niveau de confiance : 85 % sur le decoupage, 70 % sur l'estimation de duree restante.
```

### 9.2 Principe directeur

Le refactor SOLID ne cherche pas a faire une fonction par fichier au sens mecanique.
La cible est : une responsabilite claire par fichier ou classe, avec une separation progressive :

- `presentation` : rendu Android, dialogues, cartes, listes, ecrans natifs ;
- `application` : orchestration de workflows APK, preparation de commandes, transitions locales ;
- `domain` : modeles et decisions pures testables, sans Android ni Retrofit ;
- `infrastructure` : Retrofit, lecture JSON, stockage local, camera, partage fichiers.

`MainActivity.kt` doit devenir progressivement une composition root Android : navigation, cycle de vie, branchement des presenters/use-cases, mais plus le detail des ecrans ni des workflows.

### 9.3 Lots Claude - APK Kotlin native

Depuis le transfert du 2026-07-02, Claude reprend la propriete de `mobile-android/` pour les lots ci-dessous. Codex garde la verification finale.
Chaque lot doit etre petit, buildable, documente en francais, et se terminer par `compileIntranetReleaseKotlin` au minimum.

| Lot | Responsable | Objectif | Fichiers cibles | Critere de fin |
|---|---|---|---|---|
| M15 | Codex | Termine : extraire les dialogues batch/QC specialises | `ui/BatchDialogPresenter.kt`, `ui/QualityFlowDialogPresenter.kt`, `MainActivity.kt` | Commit `b905e7d3`, compile/build OK |
| M16 | Claude | Extraire le rendu de la liste de scans et du tableau serials | `ui/ScanListRenderer.kt`, `ui/SerialTableRenderer.kt`, `MainActivity.kt` | Aucun changement de workflow scan, compile OK |
| M21 | Claude | Ajouter tests JVM si dependances disponibles | `app/src/test/`, modules purs | Tests utiles executes ou blocage documente |
| M17 | Claude | Extraire feedback et payload qualite | `quality/QualityPayloadBuilder.kt`, `ui/QualityFeedbackPresenter.kt` | `quality/save` inchange, messages serveur conserves |
| M18 | Claude | Extraire preparation fabrication/stock | `manufacturing/ManufacturingPayloadBuilder.kt`, `manufacturing/ManufacturingWorkflow.kt` | Payloads `manufacturing/save` et `stock` identiques |
| M19 | Claude | Isoler ecrans produit et serial admin | `ui/product/`, `ui/serials/`, `MainActivity.kt` | Navigation et actions admin inchangees |
| M20 | Claude | Integrer DTO/API References seulement apres C15-bis backend | `api/`, `ApsysApi.kt`, ecrans affectation | Aucun endpoint renomme, degradation 2 niveaux conservee avant C15-bis |
| M22 | Claude | Appliquer specs visuelles C18 tabbar/tokens/logistique-bundle-stock | `res/`, `ui/`, `MainActivity.kt` selon besoin | Purement visuel, aucun renommage onglets sans PO, aucun workflow/API change |

Priorite Claude immediate : M16, puis M21 si possible, puis M17/M18.
M22 applique la spec visuelle C18 et reste non bloquant RC ; ne pas renommer les onglets sans arbitrage PO.
M20 reste volontairement tardif : toucher les DTOs pendant que le backend References n'est pas confirme par C15-bis serait trop risque.

### 9.4 Lots Claude - Backend, contrats, recette, design

Claude ne modifie pas `mobile-android/` sauf demande explicite de Codex.
Claude travaille dans `app/`, `tests/`, `docs/ai/` et `docs/design/`.

| Lot | Responsable | Objectif | Fichiers cibles | Sortie attendue pour Codex |
|---|---|---|---|---|
| C15 | Claude | Figer le contrat mobile de la campagne references/designations | `app/api/routes/*`, tests, `CANAL_AUDIT_POUR_CODEX.md` | Liste exacte champs/payloads/statuts impactant l'APK |
| C16 | Claude | Ajouter/maintenir tests backend des endpoints mobiles | `tests/test_mobile*.py`, tests references | Resultats tests + cas limites dans le canal |
| C17 | Claude | Auditer les regressions fonctionnelles prod | `RAPPORT_RECETTE_APK_PROD.md`, `DECISION_GO_NOGO_APK.md` | Scenarios NO-GO/GO a jouer sur APK courante |
| C18 | Claude | Fournir specs visuelles sans coder Kotlin | `docs/design/mobile-app/` | Captures, mesures, priorites P0/P1/P2 |
| C19 | Claude | Refactor backend SOLID/Alembic hors APK | `app/`, `database/`, `alembic/`, tests | Contrat stable et migration documentee |
| C20 | Claude | Relire le decoupage Codex et signaler les risques | `CANAL_AUDIT_POUR_CODEX.md` | Avis sur collisions, contrats, recette |

Priorite Claude immediate : C15 et C16 si la campagne references/designations continue ; sinon C17 pour valider l'APK `0.9.48` sur la recette.

### 9.5 Regles anti-collision

- Codex peut lire `app/`, `tests/` et `mobile-android/`, mais ne code plus les lots APK sauf redemande PO explicite.
- Claude peut modifier `mobile-android/` pour M16-M22 depuis l'accord PO du 2026-07-02.
- `docs/ai/CANAL_AUDIT_POUR_CODEX.md` est le canal Claude vers Codex.
- `docs/ai/CODEX_TO_CLAUDE.md` est le canal Codex vers Claude.
- `docs/ai/MISSION_PROD_APK_SOLID_CODEX_CLAUDE.md` est pilote par Codex ; Claude peut proposer des amendements dans le canal plutot que modifier directement ce fichier.
- `docs/ai/PROJECT_MEMORY.md` peut recevoir des entrees des deux agents, mais chaque commit doit eviter d'embarquer les blocs hors perimetre de l'autre agent.
- Pas de `git add -A` ; staging cible uniquement.
- Chaque lot annonce un pourcentage approximatif d'avancement.

### 9.6 Ordre conseille a partir de maintenant

1. Claude lit cette section et `docs/ai/HANDOFF_CLAUDE_LOTS_APK_RESTANTS.md`.
2. Claude avance M16 en premier, puis M21 si possible, avant M17/M18.
3. Claude peut planifier M22 pour appliquer C18, sans bloquer la RC et sans renommer les onglets avant arbitrage PO.
4. Claude suspend M20 tant que le backend References n'a pas confirme C15-bis.
5. Des qu'un contrat mobile change, Claude ecrit une spec exacte dans le canal et code un lot APK separe du refactor visuel/SOLID.
6. Avant chaque APK candidate, Claude build `intranetRelease` + `ultraDebug`, verifie `aapt`/`apksigner`, puis met a jour `README_VERSION.txt`, le pack recette et `CANAL_AUDIT_POUR_CODEX.md`.
7. Avant GO prod, Codex relit la coherence finale et Claude execute ou encadre la recette terrain.

## 10. Prochaine action recommandee

Pour Claude maintenant :

1. Reprendre le codage APK restant depuis `docs/ai/HANDOFF_CLAUDE_LOTS_APK_RESTANTS.md`.
2. Commencer par M16, puis M21 si possible, avant M17/M18.
3. Ajouter M22 pour appliquer les specs C18 tabbar/tokens/logistique-bundle-stock quand le polissage visuel est prioritaire.
4. Ne pas livrer M20 tant que C15-bis backend References n'est pas confirme.
5. Garder les commits petits, buildables, documentes, avec commentaires utiles en francais.
6. Laisser dans `CANAL_AUDIT_POUR_CODEX.md` les builds, versions, SHA256, tests et points que Codex doit verifier.

Pour Codex maintenant :

1. Ne plus coder les lots APK restants sauf nouvelle demande PO explicite.
2. Verifier la coherence finale quand Claude declare les lots termines.
3. Controler contrats API, Alembic, builds APK, signatures, docs et GO/NO-GO.
4. Signaler tout risque de regression avant prod.
