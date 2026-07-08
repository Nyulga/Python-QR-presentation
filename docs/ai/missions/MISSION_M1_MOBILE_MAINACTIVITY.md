# MISSION M1 — Éclater MainActivity.kt (app mobile Android)

> **Fiche autonome.** Tu es l'instance M1 d'une campagne de 4 missions parallèles
> (« éclatement god files », juillet 2026). Tout ce dont tu as besoin est ici + dans le dépôt.
> Tu es MAÎTRE de cette mission : les choix internes (noms de classes, ordre fin des
> extractions) t'appartiennent tant que les invariants ci-dessous sont respectés.

## 1. Contexte projet (minimum vital)

- Monorepo `D:\New project` (GitHub `origin`) : app python FastAPI « APSYS QR intranet »
  (`app/`, v2.58.0) + app mobile Android Kotlin (`mobile-android/`, versionName 0.9.61,
  versionCode 71). Référence de développement : **`SKILL.md` à la racine** (à lire en entier).
- Audit SKILL.md du 2026-07-08 sur `main` @ `50acf90` :
  `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/MainActivity.kt` =
  **god file : 4 049 lignes, 169 fonctions, ~60 % de tout le Kotlin** (login + menu + démo +
  caméra/scanner + workflows + navigation + rendu). Violation SKILL §14.
- Le reste du Kotlin est SAIN : 34 fichiers courts bien découpés (`ui/`, `scan/`, `quality/`,
  `product/`, `logistics/`, `manufacturing/`, `demo/`, `api/`, `storage/`, `format/`,
  `customfields/`), avec payload builders testés unitairement (5 fichiers de tests).
  **Ta méthode = poursuivre CE pattern existant, pas en inventer un autre.**

## 2. Ta mission en une phrase

Réduire `MainActivity.kt` à **≤ ~1 000 lignes** (cycle de vie Android + câblage uniquement),
en extrayant le reste vers les packages existants, **à comportement STRICTEMENT identique**,
avec KDoc français partout.

## 3. Démarrage obligatoire (dans l'ordre)

1. Vérifie que tu es dans TON dossier de travail dédié (worktree `D:\missions\m1` ou
   équivalent fourni par le PO) : `git branch --show-current` doit afficher
   `refactor/mobile-mainactivity-split` (créée depuis `origin/main` @ `50acf90`).
   Si la branche n'existe pas : `git fetch origin && git switch -c refactor/mobile-mainactivity-split origin/main`.
2. Lis `SKILL.md` (racine) et `docs/ai/PROJECT_MEMORY.md`.
3. Fournis au PO l'évaluation SKILL §4 (confiance, risques, hypothèses).
4. **Lot 0** : committe sur ta branche cette fiche (si absente) + crée
   `docs/ai/missions/STATUS_M1.md` (modèle §8) ; pousse (`git push -u origin HEAD`).

## 4. Zone et interdits

**Ta zone exclusive (tu es le SEUL à y toucher)** : `mobile-android/**`
(+ tes fichiers `docs/ai/missions/STATUS_M1.md` et `demandes/DEMANDE_*_M1_*.md`,
+ une entrée dans `CHANGELOG.md` racine et ta section `docs/ai/PROJECT_MEMORY.md` en fin de mission).

**Interdits stricts :**
- AUCUN fichier python, template, CSS/JS serveur, alembic — même une ligne. Si tu as besoin
  d'un changement backend, tu le DEMANDES (voir §9), tu ne le fais pas.
- AUCUN changement de comportement, d'écran, de texte, de flux, de dépendance Gradle.
- AUCUN changement des appels `/api/mobile/*` (chemins, payloads, parsing des réponses,
  gestion des pièges « HTTP 200 avec erreur » — l'existant fait foi).
- Pas de commit sur `main` : tout sur ta branche, PR vers `main`, le PO merge.

## 5. Lots

Chaque lot se termine par : compilation OK + tests Kotlin verts + STATUS mis à jour + push.

- **Lot 1 — Cartographie (sans rien modifier)** : classe les 169 fonctions de MainActivity
  par famille (login / menu-rôles / navigation entre écrans / mode démo `showDemo*`,
  `demo*`, `seedDemoScans*` / accueil atelier / caméra-scanner (permission, zoom `onScale*`,
  start-stop, `handleQr`, tonalités) / workflows métier (`handleScanWorkflow`,
  `confirmMoveToStock`, actions de lot…) / rendu de listes / utilitaires). Publie le plan de
  découpe détaillé (fonctions → fichier cible) dans ton STATUS et annonce les risques.
- **Lot 2 — Mode démo** → package `demo/` (écrans démo + données + workflow hors-ligne).
  C'est le plus gros bloc probablement extractible sans risque.
- **Lot 3 — Login + menu + navigation** → `ui/` (présentateurs d'écrans, configuration par
  rôle, navigateur central pour `openXxxScreen`).
- **Lot 4 — Caméra / scanner** → `scan/` (contrôleur caméra : permission, cycle de vie,
  zoom, décodage, signaux sonores).
- **Lot 5 — Workflows métier des scans** → coordinateurs dans `manufacturing/`, `quality/`,
  `logistics/` (mise en stock, lots/batch, enchaînements après scan).
- **Lot 6 — Finition documentaire** : KDoc FR (SKILL §18) sur chaque fichier créé + les
  4 fichiers qui n'en ont pas : `MainActivity.kt`, `ApiClient.kt`,
  `api/MobileApiResponseReader.kt`, `quality/QualityPayloadBuilder.kt`. Vérification finale
  des cibles chiffrées.

**Cibles de fin de mission** : MainActivity ≤ ~1 000 L ; aucune classe extraite > ~400 L ;
toute logique pure extraite testable sans Android (et testée quand c'est raisonnable) ;
zéro changement visible à l'écran.

## 6. Contrainte de build (importante)

Sur ce poste, **Gradle ne s'exécute PAS dans les sessions Claude** (JVM forkée sans
loopback). Workflow éprouvé : **tu codes, le PO builds et te colle la sortie** (erreurs de
compil comprises). Demande un build PO à chaque fin de lot minimum. Si tu es une instance
capable de builder (Codex), builds toi-même et note-le dans ton STATUS.
Les tests unitaires JVM (`payload builders`, etc.) suivent le même circuit si nécessaire.

## 7. Versions et livraison

- `versionName` 0.9.62, 0.9.63… / `versionCode` 72, 73… dans
  `mobile-android/app/build.gradle.kts` — +1 à chaque APK réellement buildé/remis au PO.
- **PAS de bump de la version python** (pyproject/`app/__init__.py`) ; ajoute seulement une
  entrée « mobile 0.9.6x » en tête de `CHANGELOG.md` racine dans ton dernier commit.
- PR finale vers `main` : titre `refactor(mobile): éclatement MainActivity.kt (0.9.6x, vcXX)`.
  Une PR intermédiaire (après Lot 3) est acceptée si le volume devient trop gros à relire.

## 8. Coordination — STATUS obligatoire

Fichier `docs/ai/missions/STATUS_M1.md`, mis à jour et POUSSÉ à chaque fin de lot :

```markdown
# STATUS M1 — Éclatement MainActivity
- Mise à jour : <date+heure>
- Branche : refactor/mobile-mainactivity-split @ <sha court> (poussée : oui)
- État : en cours | bloqué | en attente build PO | en attente PR | terminé
- Lots : L0 ✅ | L1 ✅ (sha) | L2 en cours (60 %) | L3… 
- MainActivity : <n> lignes actuellement (départ 4 049)
- Dernier build APK : <version/vc, date, résultat> ; tests Kotlin : <résultat>
- Demandes émises : <n° + vers qui + état> | aucune
- Demandes reçues : <n° + de qui + état> | aucune
- Dépendances de merge : <PR/branche> | aucune
- Prochaine action :
- Risques / blocages :
```

Avant chaque nouveau lot, consulte les autres missions (sans changer de branche) :

```bash
git fetch origin
git show origin/refactor/api-mobile-split:docs/ai/missions/STATUS_M3.md
git show origin/refactor/web-application-logistique:docs/ai/missions/STATUS_M2.md
git show origin/refactor/repositories-split:docs/ai/missions/STATUS_M4.md
```

(M3 refactore le fichier serveur `app/api/routes/mobile.py` : le CONTRAT ne bouge pas,
donc aucune action requise de ton côté — mais surveille son STATUS.)

## 9. Demandes inter-missions (règle : le propriétaire réalise)

Tu ne codes JAMAIS hors de ta zone. Si tu as besoin d'un changement :

| Besoin | Propriétaire à solliciter |
|---|---|
| Endpoint `/api/mobile/*` (serveur) | **M3** |
| Pages web logistique/fin de fab | **M2** |
| Repositories quality/product_query | **M4** |
| Autre chose (features, autres routes, alembic…) | **PO directement** (hors campagne) |

Procédure : crée `docs/ai/missions/demandes/DEMANDE_<n>_M1_vers_<My>.md` sur TA branche :

```markdown
# DEMANDE <n> — M1 vers <My>
- Date / urgence : <date> / bloquant pour Lot <x> | non bloquant
- Contexte (pourquoi) :
- Besoin précis (contrat attendu : endpoint, payload, comportement, exemple) :
- Alternative si refus :
```

Signale-la dans ton STATUS **et au PO** (c'est lui qui relaie à l'autre instance).
NB : cette campagne est un refactor iso-fonctionnel — normalement tu n'as AUCUN besoin
backend. Si un vrai besoin apparaît, c'est probablement une dérive de périmètre → PO.

## 10. Fin de mission

1. Cibles chiffrées atteintes et vérifiées (compte de lignes dans le STATUS final).
2. APK final buildé + smoke test PO sur les écrans touchés (la checklist recette 14
   scénarios de `docs/ai/` peut servir).
3. `docs/ai/PROJECT_MEMORY.md` : ajoute ta section (SKILL §6).
4. Compte rendu final SKILL §21 complet au PO.
5. PR ouverte vers `main` ; STATUS à « terminé ». Le PO merge.
