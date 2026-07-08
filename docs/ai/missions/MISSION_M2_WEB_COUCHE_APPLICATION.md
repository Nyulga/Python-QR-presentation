# MISSION M2 — Couche application web : logistique + fin de fabrication (app python)

> **Fiche autonome.** Tu es l'instance M2 d'une campagne de 4 missions parallèles
> (« éclatement god files », juillet 2026). Tout ce dont tu as besoin est ici + dans le dépôt.
> Tu es MAÎTRE de cette mission : les choix internes (noms définitifs des use-cases,
> découpage fin) t'appartiennent tant que les invariants ci-dessous sont respectés.

## 1. Contexte projet (minimum vital)

- Monorepo `D:\New project` (GitHub `origin`) : app python FastAPI « APSYS QR intranet »
  (`app/`, **v2.58.0** sur `main` @ `50acf90`) + app mobile Android (`mobile-android/`, ne te
  concerne pas). Référence de développement : **`SKILL.md` à la racine** (à lire en entier).
- Architecture actuelle : `app/web/routes/*` (pages HTML Jinja), `app/api/routes/*` (JSON),
  `app/domain/` (repositories, services, modèles SQLAlchemy), `app/integrations/` (exemple
  de Clean Architecture déjà en place). Alembic = seule source de vérité du schéma.
- Audit SKILL.md du 2026-07-08 : les routes portent elles-mêmes les transactions —
  **61 `db.commit()` + 16 `db.rollback()`** dans les routes, alors que SKILL §10 l'interdit
  aux contrôleurs. La logique métier est déjà dans les repositories (les routes délèguent
  puis committent) ; ce qui MANQUE, c'est une **couche application (use-cases)** qui porte
  la transaction. Autre écart §14 : `app/web/routes/common.py` = nom vague (223 L,
  « Helpers partagés par les routes HTML »).
- Ta mission traite les 2 routes les plus denses : `logistique.py` (757 L, 7 commits +
  3 rollbacks) et `manufacturing.py` (578 L). Les autres routes = vague 2, PAS toi.

## 2. Ta mission en une phrase

Créer `app/application/` (use-cases qui portent `commit()`/`rollback()` + logs) pour la
logistique et la fin de fabrication, ramener ces 2 routes à un rôle de présentation pure,
et renommer `common.py` — **à comportement STRICTEMENT identique**.

## 3. Démarrage obligatoire (dans l'ordre)

1. Vérifie que tu es dans TON dossier de travail dédié (worktree `D:\missions\m2` ou
   équivalent fourni par le PO) : `git branch --show-current` doit afficher
   `refactor/web-application-logistique` (créée depuis `origin/main` @ `50acf90`).
   Sinon : `git fetch origin && git switch -c refactor/web-application-logistique origin/main`.
2. Lis `SKILL.md` (racine) et `docs/ai/PROJECT_MEMORY.md`.
3. Fournis au PO l'évaluation SKILL §4 (confiance, risques, hypothèses).
4. **Lot 0** : committe cette fiche (si absente) + crée `docs/ai/missions/STATUS_M2.md`
   (modèle §8) ; pousse (`git push -u origin HEAD`).

## 4. Zone et interdits

**Ta zone exclusive (tu es le SEUL à y toucher)** :
- `app/web/routes/logistique.py`, `app/web/routes/manufacturing.py`,
  `app/web/routes/common.py` (renommage inclus) ;
- le NOUVEAU paquet `app/application/**` (tu le crées) ;
- tes tests : nouveaux fichiers `tests/test_application_*.py` ;
- + `STATUS_M2.md`, tes fichiers `demandes/`, entrée `CHANGELOG.md`, version
  (`pyproject.toml`, `app/__init__.py`), ta section `PROJECT_MEMORY.md` (fin de mission).

**Exception autorisée (mécanique uniquement)** : mise à jour des lignes d'IMPORT dans les
autres `app/web/routes/*.py` rendue nécessaire par le renommage de `common.py` — imports
SEULEMENT, aucune autre ligne.

**Interdits stricts :**
- `app/api/**` (zone M3), `app/domain/repositories/quality.py` et `product_query.py`
  (zone M4), `mobile-android/**` (zone M1) — même une ligne.
- Templates Jinja : zéro modification (les routes rendent les MÊMES contextes).
- Signatures des repositories existants : inchangées (tu les APPELLES, tu ne les modifies pas).
- Aucune migration alembic, aucune dépendance, aucun changement de comportement, d'URL,
  de message utilisateur, de redirect, de règle de permission.
- Les tests existants restent verts **sans modifier leurs assertions** (adapter un import
  est toléré, changer un comportement attendu ne l'est pas).
- Pas de commit sur `main` : tout sur ta branche, PR vers `main`, le PO merge.

## 5. Lots

Chaque lot se termine par : suite pytest COMPLÈTE verte + ruff (baseline = 4) +
STATUS mis à jour + push.

- **Lot 1 — Squelette + pilote** : crée `app/application/` (avec `__init__.py` documenté FR :
  rôle de la couche, règle « la transaction vit ici »). Convention : **1 fichier = 1 cas
  d'usage au nom métier explicite** (SKILL §14), ex. `app/application/logistique/expedier_produits.py`
  exposant une fonction/classe claire (`expedier_produits(db, user, …)`).
  Migre UN SEUL cas d'usage pilote : l'expédition (`logistique_ship` → use-case portant
  `products.ship()` + `ProductLogger.log()` + `db.commit()`/`rollback`). La route ne garde
  que : parsing form, CSRF (`verify_csrf`), permissions (`require_web_user`), appel du
  use-case, redirect/message. Ajoute le test unitaire du use-case (sans app complète, §17).
  → Valide ce pilote avec le PO avant d'industrialiser.
- **Lot 2 — Logistique complète** : migre TOUS les commits/rollbacks restants de
  `logistique.py` (bons de livraison, champs logistique, bundles côté stock…) vers
  `app/application/logistique/*`. Cible : **0 `db.commit()`/`db.rollback()` dans
  `logistique.py`** et fichier ≤ ~300 L.
- **Lot 3 — Fin de fabrication** : idem pour `manufacturing.py` →
  `app/application/manufacturing/*` (valider la fiche de fin de fab, création bundle fin de
  fab, mise en stock…). Cible : 0 commit/rollback, ≤ ~300 L.
- **Lot 4 — Renommage `common.py`** : choisis un ou plusieurs noms explicites d'après le
  contenu RÉEL (ex. garde d'accès / contexte de rendu / redirections — à toi de juger,
  §14 interdit juste les noms vagues) ; mets à jour les imports des routes web
  (exception §4) ; garde un module de ré-export `common.py` temporaire SEULEMENT si un
  import t'échappe — sinon supprime-le proprement.
- **Lot 5 — Finition** : docstrings FR (§18) sur tout code créé/déplacé (chaque use-case
  documente : objectif, règles métier, effets de bord — écriture DB, logs) ; bump version
  PATCH (2.58.x) + CHANGELOG ; compte rendu §21.

## 6. Garde-fous techniques

- Le pattern à suivre existe déjà dans le dépôt : `app/integrations/` (ports & adapters,
  bootstrap documenté). Ta couche `app/application/` reste PLUS simple : pas d'interfaces
  génériques, pas de `BaseService` (§13) — des fonctions/classes de cas d'usage directes.
- Un use-case reçoit la `Session` en paramètre (injection par la route) et porte la
  transaction. Les repositories ne committent jamais (§15). Atomicité : un cas d'usage =
  une transaction.
- `logistique.py` importe `qrcode` (génération d'images dans la présentation) : si le
  déplacement vers le use-case est trivial, fais-le ; sinon note-le en dette dans le
  compte rendu — ce n'est PAS bloquant.
- Suite de tests : 377+ tests, ~8 min en local. CI GitHub (Security + lint-and-test) doit
  être verte sur ta branche avant PR.

## 7. Versions et livraison

- Bump **patch** (2.58.1 ou suivant libre) dans `pyproject.toml` + `app/__init__.py` +
  entrée `CHANGELOG.md` (`refactor(web): couche application logistique/fin de fab (v2.58.x)`).
- Collision de version/CHANGELOG avec M3/M4 au merge : la première PR mergée gagne, TOI tu
  re-merges `main` dans ta branche, tu empiles le CHANGELOG, tu rebumpes, tu relances les
  tests (procédure éprouvée PRs #13/#14 — documente-le dans ta PR).
- PR finale : `refactor(web): logistique & fin de fab sans transactions en route (v2.58.x)`.

## 8. Coordination — STATUS obligatoire

Fichier `docs/ai/missions/STATUS_M2.md`, mis à jour et POUSSÉ à chaque fin de lot :

```markdown
# STATUS M2 — Couche application logistique/fin de fab
- Mise à jour : <date+heure>
- Branche : refactor/web-application-logistique @ <sha court> (poussée : oui)
- État : en cours | bloqué | en attente PR | terminé
- Lots : L0 ✅ | L1 ✅ (sha) | L2 en cours…
- Compteur : commit()/rollback() restants dans logistique.py+manufacturing.py : <n>/10 départ
- Tests : pytest <n> passed (date) ; ruff : baseline 4 OK ; CI : <état>
- Demandes émises / reçues : <n° + état> | aucune
- Dépendances de merge : | aucune
- Prochaine action :
- Risques / blocages :
```

Avant chaque nouveau lot, consulte les autres missions :

```bash
git fetch origin
git show origin/refactor/api-mobile-split:docs/ai/missions/STATUS_M3.md
git show origin/refactor/mobile-mainactivity-split:docs/ai/missions/STATUS_M1.md
git show origin/refactor/repositories-split:docs/ai/missions/STATUS_M4.md
```

(M4 touche `quality.py`/`product_query.py` que tu APPELLES : il garantit des ré-exports
rétrocompatibles, donc aucune action de ton côté — mais surveille son STATUS.)

## 9. Demandes inter-missions (règle : le propriétaire réalise)

Tu ne codes JAMAIS hors de ta zone. Routage :

| Besoin | Propriétaire |
|---|---|
| Kotlin / APK | **M1** |
| `app/api/routes/mobile*`, `helpers.py` | **M3** |
| `app/domain/repositories/{quality,product_query}.py` | **M4** |
| Autre (autres routes web, domain, alembic, features) | **PO** (hors campagne) |

Procédure : fichier `docs/ai/missions/demandes/DEMANDE_<n>_M2_vers_<My>.md` sur TA branche
(modèle : date/urgence, contexte, besoin précis, alternative), signalé dans ton STATUS
**et au PO** qui relaie. Une demande acceptée = dépendance de merge à noter des 2 côtés.
Campagne iso-fonctionnelle : si tu crois avoir besoin d'un changement de comportement,
c'est une dérive de périmètre → PO.

## 10. Fin de mission

1. Cibles atteintes : 0 commit/rollback dans les 2 routes, routes ≤ ~300 L, `common.py`
   renommé, use-cases testés unitairement, docstrings FR partout.
2. Suite pytest complète verte + ruff baseline + CI verte.
3. `docs/ai/PROJECT_MEMORY.md` : ta section ajoutée (le pattern `app/application/` y est
   documenté pour la vague 2 — les ~45 commits restants des autres routes).
4. Compte rendu final SKILL §21 au PO ; PR ouverte ; STATUS « terminé ». Le PO merge.
