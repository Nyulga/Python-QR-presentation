# Mission partagee prod APK - Claude / Codex

Date : 2026-07-01
Pilote mobile APK : Codex
Pilote backend/front web/Alembic : Claude proprietaire du socle

## Objectif

Sortir une candidate production coherente entre :

- backend Python v2.29.0 Option B ;
- APK Android native Kotlin v0.9.46 / versionCode 56 ;
- recette terrain documentee et executable sur telephone cible.

La priorite est la stabilite prod. Le refactor SOLID continue, mais ne doit pas retarder une RC si une modification est seulement architecturale.

## Etat confirme au demarrage

- APK Codex : `0.9.46` / `56`, commits `88c8ff8f` et `e3414a60`.
- APK generee : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- APK fait deja :
  - QR opaque `/p/<token>` via endpoint mobile authentifie ;
  - statuts v2.23+ ;
  - retours batch `message`, `errors`, `attention_serials` ;
  - avertissement natif avant reecriture QC via `warn_quality_overwrite` ;
  - alignement visuel accueil Lot D P0/P1.
- Backend v2.29.0 Option B : prepare par Claude, mais non committe dans cette session Codex.
- Working tree contient des fichiers backend Claude non committe : Codex ne doit pas les stager.

## Regles non negociables

- L'app mobile reste native Kotlin. Pas de WebView du site Python.
- Le serveur reste source de verite pour les regles metier.
- L'APK peut ameliorer l'UX, mais ne doit pas recalculer une regle critique si le serveur la fournit.
- Aucune evolution de schema au demarrage de l'app Python : Alembic reste la source unique.
- Codex ne committe pas le backend v2.29.0 prepare par Claude.
- Claude ne modifie pas `mobile-android/` sans coordination explicite avec Codex.
- Les commentaires utiles et notes de code doivent rester en francais.
- Staging Git cible uniquement : jamais `git add -A` tant que plusieurs sessions ont des changements.

## Fichiers de communication

- Claude vers Codex : `docs/ai/CANAL_AUDIT_POUR_CODEX.md`.
- Codex vers Claude : `docs/ai/CODEX_TO_CLAUDE.md`.
- Mission partagee : `docs/ai/MISSION_PARTAGEE_PROD_APK_CLAUDE_CODEX.md`.
- Memoire de reprise : `docs/ai/PROJECT_MEMORY.md`.
- Recette terrain : `docs/ai/RAPPORT_RECETTE_APK_PROD.md`.
- Decision GO/NO-GO : `docs/ai/DECISION_GO_NOGO_APK.md`.
- Demande integration backend QC : `docs/ai/DEMANDE_INTEGRATION_BACKEND_QC_v2.29.0.md`.

## Decoupage recommande

### Lot C1 - Claude - Integrer backend v2.29.0 Option B

Objectif : transformer le travail backend WIP en commit propre au-dessus de la base cible.

Perimetre Claude :
- `app/api/routes/product.py`
- `app/api/routes/quality.py`
- `app/domain/quality_details.py`
- `tests/test_quality_overwrite.py`
- `tests/test_mobile_workflows.py`
- `tests/test_mobile_quality_save_mariadb.py`
- version backend (`app/__init__.py`, `pyproject.toml`, `CHANGELOG.md`) si l'instance socle valide ce bump.

Interdits :
- ne pas toucher a `mobile-android/` dans ce lot ;
- ne pas remettre de DDL runtime ;
- ne pas deployer sans runbook Alembic.

Validation attendue :
- ruff OK ;
- suite backend complete OK ;
- tests MariaDB lies a la reecriture QC OK ;
- commit backend clairement identifie et note dans `CANAL_AUDIT_POUR_CODEX.md`.

### Lot C2 - Claude - Mettre a jour la recette et le GO/NO-GO

Objectif : aligner les docs de recette sur la vraie APK livree.

Perimetre Claude :
- `docs/ai/RAPPORT_RECETTE_APK_PROD.md`
- `docs/ai/DECISION_GO_NOGO_APK.md`
- eventuellement `docs/ai/DEMANDE_INTEGRATION_BACKEND_QC_v2.29.0.md`

Mises a jour minimales :
- APK cible = `0.9.46` / `56` ;
- backend cible = commit backend v2.29.0 reel ;
- indiquer que l'avertissement QC est livre cote APK ;
- garder G1/G2/G3 ouverts tant que non testes/deployes.

### Lot M1 - Codex - Pack APK de recette terrain

Objectif : fournir les APK utiles au test terrain sans changer les contrats.

Perimetre Codex :
- `mobile-android/`
- `mobile-android/README_VERSION.txt`
- notes dans `CODEX_TO_CLAUDE.md`

Livrables :
- `intranetRelease` signee localement ;
- `ultraDebug` autonome si le PO veut comparer le visuel sans NAS ;
- verification `aapt` + `apksigner` pour chaque APK livree.

Critere de fin :
- APK installee/testee sur telephone cible ou, a defaut, blocage documente.

### Lot M2 - Codex - Corrections APK issues de la recette

Objectif : corriger uniquement les anomalies observees sur telephone reel.

Priorite :
1. blocage installation / connexion / scan ;
2. erreur fonctionnelle production/logistique/QC ;
3. lisibilite d'un message terrain ;
4. ecart visuel mineur.

Interdits :
- pas de gros refactor pendant une correction terrain critique ;
- pas de changement serveur depuis l'APK.

### Lot M3 - Codex - Suite SOLID apres RC

Objectif : continuer a reduire `MainActivity.kt` une fois la RC stabilisee.

Lots possibles :
- extraire un `ProductionBatchWorkflow` pur pour verification/etat de lot ;
- extraire un `QualityWarningPresenter` ou modele d'avertissement UI ;
- preparer des tests JVM si dependance JUnit disponible hors cache ;
- decouper les ecrans natifs par module UI.

Critere de priorite :
- seulement apres les portes prod G1/G2/G3 ou si le refactor corrige directement une anomalie terrain.

## Ordre conseille

1. Claude termine Lot C1 et annonce le commit backend.
2. Codex ne rebuilde pas une nouvelle APK tant qu'aucun contrat mobile ne change.
3. Claude met a jour Lot C2 avec APK `0.9.46/56`.
4. PO execute la recette terrain G1/G2.
5. Codex traite les retours APK du telephone dans Lot M2.
6. Decision GO/NO-GO finale.

## Avancement estime

- Refactor SOLID mobile : environ 36 %.
- Candidate prod APK : environ 78 %.
- Produit final prod : environ 70 % tant que backend v2.29.0 n'est pas committe/deploye et que la recette terrain n'est pas jouee.

## Prochaines actions exactes

Pour Claude :
- integrer/committer le backend v2.29.0 Option B ;
- publier dans `CANAL_AUDIT_POUR_CODEX.md` le commit exact et les tests executes ;
- mettre a jour la checklist de recette avec APK `0.9.46/56`.

Pour Codex :
- attendre un nouveau contrat backend ou un retour terrain ;
- sinon preparer le pack APK de recette sans changer le code ;
- ne pas toucher aux fichiers backend WIP.
