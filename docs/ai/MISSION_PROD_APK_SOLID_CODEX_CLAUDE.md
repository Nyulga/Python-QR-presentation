# Mission prod APK mobile - Coordination Codex / Claude

Date : 2026-07-01
Pilote : Codex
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

Codex pilote l'APK et les decisions de decoupage Kotlin. Claude epaule sur le backend, les contrats API, la recette, les tests Python et le controle visuel/fonctionnel.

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

### Codex - proprietaire APK

Dossier principal :

```text
D:\New project\mobile-android
```

Zones Codex autorisees :

- `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/`
- `mobile-android/app/src/main/res/`
- `mobile-android/app/build.gradle.kts`
- `mobile-android/README.md`
- `mobile-android/README_VERSION.txt`
- `mobile-android/docs/`
- `docs/ai/CODEX_TO_CLAUDE.md`
- `docs/ai/PROJECT_MEMORY.md`
- `docs/ai/SESSIONS_IA_SYNC.md`

Codex peut lire le backend Python pour verifier les contrats, mais ne le modifie pas dans cette mission sauf validation explicite.

### Claude - soutien backend / recette / design

Dossier de reference :

```text
D:\New project
```

Zones Claude recommandees :

- `app/api/routes/mobile.py` pour audit contrat, tests ou correctif serveur necessaire ;
- `tests/test_mobile*.py` ou nouveaux tests API mobile ;
- `docs/ai/CANAL_AUDIT_POUR_CODEX.md` pour transmettre les consignes APK ;
- `docs/ai/RAPPORT_RECETTE_APK_PROD.md` si Claude cree un rapport de recette ;
- `docs/design/` pour specs visuelles, screenshots, ecarts maquette ;
- documentation de deploiement backend si elle est liee au socle Alembic.

Zones Claude a ne pas modifier sans accord Codex :

- `mobile-android/app/src/main/kotlin/`
- `mobile-android/app/src/main/res/`
- `mobile-android/app/build.gradle.kts`
- APK generes dans `mobile-android/app/build/outputs/`

Claude peut proposer des modifications Kotlin, mais les appliquer directement est interdit tant que Codex pilote l'APK.

## 4. Fichiers de communication

### Fichiers a utiliser

| Fichier | Proprietaire principal | Usage |
|---|---|---|
| `docs/ai/MISSION_PROD_APK_SOLID_CODEX_CLAUDE.md` | Codex | Contrat de mission et repartition des lots. |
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

Codex pilote :

- ordre des lots APK ;
- decoupage Kotlin ;
- build et verification APK ;
- choix des corrections Android ;
- decision d'integrer ou non une demande Claude dans l'APK.

Claude pilote :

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

Responsable : Codex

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

Responsable : Claude pour l'audit, Codex pour le Kotlin.

Objectif : verifier l'ecart avec la maquette sans transformer l'APK en WebView.

Regles :

- Claude peut fournir screenshots, mesures, ecarts visuels et priorites ;
- Codex applique dans `mobile-android/` ;
- aucun changement visuel ne doit casser les workflows ou masquer une erreur metier ;
- conserver l'app native Kotlin.

### Lot E - Release candidate

Responsable : Codex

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

Etat au 2026-07-01 :

- refactor SOLID APK : environ 33 % ;
- objectif prod-candidate : environ 60-70 % hors recette terrain complete ;
- derniere APK construite par Codex : `0.9.42`, `versionCode 52` ;
- dernier commit Codex APK connu : `f0c3dee8 refactor(mobile): isoler les payloads logistique`.

Estimation avec repartition Codex / Claude :

- RC prod probable : 4 a 5 sessions actives si les contrats backend restent stables ;
- RC plus prudente avec recette terrain complete : 6 a 8 sessions ;
- refactor SOLID complet apres prod : a poursuivre separement.

## 9. Prochaine action recommandee

1. Claude lit ce fichier.
2. Claude audite les contrats mobiles et ecrit ses ecarts dans `docs/ai/CANAL_AUDIT_POUR_CODEX.md`.
3. Codex continue le lot APK suivant uniquement sur `mobile-android/`.
4. Chaque lot se termine par build, verification APK, mise a jour memoire et commit cible.
