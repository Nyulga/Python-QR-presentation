# MISSION V3 — Zéro transaction en présentation (API + web restants) + garde-fous CI

> **Fiche autonome** (format campagne god-files, juillet 2026). Tu es l'instance V3 —
> mission SOLO cette fois (pas de missions parallèles). Tout ce dont tu as besoin est ici
> + dans le dépôt. Tu es MAÎTRE des choix internes (noms définitifs des cas d'usage,
> découpage fin) tant que les invariants ci-dessous sont respectés.
> Référence absolue : **`SKILL.md` à la racine** (à lire en entier avant toute action).

---

## 0. PRÉALABLE — ✅ LEVÉ le 2026-07-09

Le préalable (merge du fix « clients API mobile + suppression `app/api/routes/mobile.py` »)
est **SATISFAIT** : **PR #28 mergée** (`462ee37`, v2.64.2) — feature clients portée dans le
paquet vivant, fichier mort supprimé, suite 425 passed.

Vérification de routine au Lot 0 (doit passer) :
`git cat-file -e origin/main:app/api/routes/mobile.py` doit **ÉCHOUER** (fichier supprimé).
⚠️ La PR #28 a AUSSI livré le garde-fou anti-shadowing
(`tests/test_module_shadowing_guard.py`) : le Lot 1 le RÉUTILISE, il ne le redéveloppe pas.

---

## 1. Contexte (minimum vital)

- Monorepo `D:\New project` (GitHub `origin`) : app python FastAPI « APSYS QR intranet »
  (`app/`, **v2.64.2** sur `main` @ `462ee37`) + app mobile Android (`mobile-android/`,
  ne te concerne PAS).
- Historique : l'audit SKILL.md du 2026-07-08 comptait **61 `commit()` + 16 `rollback()`
  dans les routes** (interdit par SKILL §10/§15). La campagne god-files (M2, PR #18) a créé
  `app/application/` ; la vague 2 (PRs #23/#24/#26/#27) a nettoyé les routes web
  principales. **Toi = vague 3 : le solde**, essentiellement les routes API jamais traitées.
- Ce qui existe déjà et que tu RÉUTILISES (ne pas réinventer) :
  - `app/core/uow.py` : contextmanager `transaction(db)` (commit si succès, rollback+re-raise sinon) ;
  - `app/application/` : 9 modules (catalogue, journaux, logistique, manufacturing,
    product, raccourcis, **serials** ← créé par PR #27, settings, utilisateurs) —
    convention **1 fichier = 1 cas d'usage au nom métier** ;
  - les 22 tests de contrat mobile + `tests/test_mobile_workflows.py` = garde-fous du contrat APK.

### État de départ chiffré (compté sur `fbaae46`, inchangé par la PR #28 hors ligne barrée — à re-vérifier au Lot 0)

| Fichier | commit() | rollback() |
|---|---|---|
| `app/api/routes/product.py` | 4 | 0 |
| ~~`app/api/routes/mobile.py`~~ (mort — SUPPRIMÉ par PR #28) | ~~4~~ | ~~3~~ |
| `app/api/routes/serial.py` | 3 | 1 |
| `app/api/routes/mobile/manufacturing.py` | 3 | 1 |
| `app/api/routes/users.py` | 2 | 0 |
| `app/api/routes/quality.py` | 1 | 0 |
| `app/api/routes/mobile/logistique.py` | 1 | 2 |
| `app/web/routes/quality.py` | 3 | 0 |
| `app/web/routes/settings.py` (routes Fiche Client inline, PR #25) | 2 | 0 |
| `app/web/routes/admin.py` | 2 | 0 |
| **Total en routes (hors fichier mort)** | **21** | **4** |

Hors routes, à traiter au Lot 6 : `app/domain/product_save.py` (1 commit — le domaine
décide la transaction, contraire §15) ; docstring obsolète de
`app/domain/repositories/reference.py` (affirme encore « les routes appellent db.commit() »).
Légitimes à NE PAS déplacer (infrastructure, hors périmètre sentinelle) : `app/core/uow.py`
(le pattern lui-même), `app/main.py` (job de démarrage), `app/core/logging.py` (purge
journaux), `app/domain/public_mirror.py` (moteur de synchro miroir).

---

## 2. Ta mission en une phrase

Faire disparaître tout `commit()`/`rollback()` de `app/web/routes/` et `app/api/routes/`
en les déplaçant dans des cas d'usage `app/application/`, sortir la décision
transactionnelle du domaine (`product_save.py`), et **verrouiller le tout par 2 tests
sentinelles en CI** — à comportement STRICTEMENT identique (refactor iso-fonctionnel).

---

## 3. PLAN ARCHITECTURAL À RESPECTER (le contrat de la mission)

### 3.1 Couches et sens des dépendances (SKILL §8-§10)

```text
PRESENTATION                    APPLICATION                     DOMAIN
app/web/routes, app/api/routes  app/application/<module>/       app/domain/
─ HTTP, parsing form/JSON       ─ cas d'usage métier            ─ règles métier, entités
─ CSRF, permissions             ─ LA TRANSACTION (core/uow)     ─ repositories (SANS commit,
─ mise en forme réponse,   ──►  ─ orchestration repos+domaine ──►  flush autorisé)
  redirect, messages            ─ journalisation (ProductLogger  ─ services purs
─ AUCUNE transaction              DANS la transaction)
─ AUCUN ORM métier direct       ─ ne connaît NI Request/Response,
                                  NI templates, NI HTTP
INFRASTRUCTURE (app/core, alembic, app/integrations) dépend du métier — jamais l'inverse.
```

### 3.2 Checklist d'une route conforme (après ton passage)

Une route fait UNIQUEMENT : ① lire/valider la forme des entrées (form/query/JSON),
② CSRF + permission (`require_web_user` / `require_api_user`…), ③ appeler **UN** cas
d'usage, ④ transformer le résultat en réponse (payload JSON, redirect, message, code HTTP).
Interdits §10 : `commit()`/`rollback()`, requête ORM métier directe, logique métier,
décision transactionnelle.

### 3.3 Contrat d'un cas d'usage

- **1 fichier = 1 cas d'usage, nom métier explicite** (§14) : `expedier_produits.py`,
  `enregistrer_controle_qualite.py`… JAMAIS `helpers.py`, `services.py`, `manager.py`.
- Signature : reçoit `db: Session` (injectée par la route), l'utilisateur, des données
  primitives/DTO — jamais l'objet `Request`.
- **Une transaction unique** : `with transaction(db):` (core/uow) englobe écritures + logs.
  Atomicité §15 : un cas d'usage = une transaction. Sémantique d'erreur IDENTIQUE à
  l'existant (voir pièges Lot 3).
- Erreurs : exceptions métier (ou `ApiError` existante côté API) — la route traduit en HTTP.

### 3.4 SOLID appliqué à cette mission (§12)

- **S (responsabilité unique)** : la route présente, le cas d'usage orchestre+transactionne,
  le repository accède aux données. Un site = une seule raison de changer.
- **O (ouvert à l'évolution)** : n'ajoute AUCUN point d'extension spéculatif — le besoin
  réel (nouveaux cas d'usage) s'ajoute par nouveaux fichiers, pas par héritage.
- **L (substitution)** : les cas d'usage respectent les contrats annoncés — mêmes effets,
  mêmes erreurs que le code en route qu'ils remplacent (les tests existants en attestent).
- **I (interfaces ciblées)** : pas d'interface géante ; les fonctions de cas d'usage
  suffisent. Interdits §12.4/§13 : `BaseService`, `BaseUseCase`, `AppRepository` génériques.
- **D (inversion)** : la route dépend du cas d'usage ; le cas d'usage dépend des
  repositories/domaine ; jamais l'inverse. Le domaine n'importe toujours ni FastAPI ni ORM
  de présentation (état vérifié à l'audit — le préserver).

### 3.5 Documentation (§18)

Docstring **française** sur chaque fichier/cas d'usage créé ou déplacé : objectif, règles
métier appliquées, **effets de bord explicites** (écritures DB, transaction, logs), erreurs.
Le code déplacé garde ses commentaires métier ; tu les complètes si le pourquoi manque.

---

## 4. Démarrage obligatoire (dans l'ordre)

1. **Worktree DÉDIÉ** (ex. `D:\missions\v3`) — JAMAIS le tronc `D:\New project`
   (leçon de l'incident « 2 instances M3 » du 08/07). Branche :
   `git fetch origin && git switch -c refactor/vague3-transactions origin/main`
   (base ≥ `462ee37` — v2.64.2, préalable §0 inclus).
2. Lis `SKILL.md` (racine) et `docs/ai/PROJECT_MEMORY.md`.
3. Fournis au PO l'évaluation SKILL §4 (confiance, risques, hypothèses) **et le choix de
   modèle §4.1** — recommandations par lot au §6 ci-dessous.
4. **Lot 0** : committe cette fiche + crée `docs/ai/missions/STATUS_V3.md` (modèle §9) ; pousse.

## 5. Zone et interdits

**Ta zone exclusive** :
- `app/api/routes/**` (le fichier mort `mobile.py` n'existe plus — préalable §0) ;
- `app/web/routes/quality.py`, `settings.py`, `admin.py` ;
- `app/application/**` (ajouts de cas d'usage ; modules existants = tu AJOUTES des fichiers,
  tu ne réécris pas ceux qui marchent) ;
- `app/domain/product_save.py` + docstring de `app/domain/repositories/reference.py` (Lot 6) ;
- tes tests : `tests/test_application_*.py`, `tests/test_architecture_garde_fous.py` ;
- `STATUS_V3.md`, entrée `CHANGELOG.md`, version (`pyproject.toml`, `app/__init__.py`),
  ta section `PROJECT_MEMORY.md`.

**Exception autorisée (mécanique uniquement)** : lignes d'IMPORT dans les fichiers
appelants rendues nécessaires par un déplacement — imports seulement.

**Interdits stricts** :
- `mobile-android/**`, templates Jinja, `app/static/**`, `app/integrations/**` ;
- **aucune migration alembic, aucune dépendance nouvelle** ;
- **CONTRATS HTTP FIGÉS** : chemins, noms de routes, payloads, codes, messages, redirects
  identiques. Preuve exigée : liste des routes avant/après identique — FastAPI 0.138 :
  aplatir via `item.effective_route_contexts()` (les `_IncludedRouter` paresseux n'ont pas
  de `.path`).
- Tests existants verts **sans modifier leurs assertions** (adapter un import = toléré).
- Pas de commit sur `main` : branche + PR, le PO merge.

---

## 6. Lots — modèle et niveau d'effort par lot (SKILL §4.1)

| Lot | Contenu | Sites | Modèle recommandé | Effort |
|---|---|---|---|---|
| 0 | Cadrage, baseline tests/ruff, STATUS | — | Sonnet 5 | faible |
| 1 | **2 tests sentinelles CI** (à faire AVANT le ménage) | — | Sonnet 5 | moyen |
| 2 | API produits + utilisateurs | 4+2 c | Sonnet 5 | moyen |
| 3 | **API mobile** (contrat APK figé) | 4 c + 3 r | **Opus 4.8 (ou Fable 5)** | **élevé, réflexion étendue** |
| 4 | API numéros de série | 3 c + 1 r | Sonnet 5 | moyen |
| 5 | Web quality / settings / admin | 7 c | Sonnet 5 | moyen |
| 6 | Domaine : `product_save.py` + docstrings | 1 c | **Opus 4.8** | **élevé** |
| 7 | Bilan §21 + PROJECT_MEMORY | — | Sonnet 5 | faible |

Pourquoi : les lots 2/4/5 sont des transpositions mécaniques d'un pattern déjà posé
(vague 2) → Sonnet 5 suffit et va vite. Les lots 3 et 6 touchent un **contrat client figé**
(APK 0.9.63) et l'architecture du domaine avec appelants multiples → modèle de raisonnement
fort. Si le PO préfère UNE seule instance sans changer de modèle : **Opus 4.8 pour toute la
mission** est le choix sûr. Jamais Haiku pour du refactor transactionnel.

### Détail des lots

- **Lot 1 — Sentinelles (le verrou, livré en premier)** : `tests/test_architecture_garde_fous.py` :
  1. *Zéro transaction en présentation* : scanner `app/web/routes` + `app/api/routes` pour
     `.commit(` / `.rollback(` ; une **ALLOWLIST exacte** (dict `fichier → occurrences`,
     initialisée à l'état du tableau §1) doit correspondre EXACTEMENT à l'observé — toute
     hausse OU baisse casse le test et force la mise à jour consciente de l'allowlist
     (commentaire : « cette liste ne peut que décroître, cible ∅ »).
  2. *Anti-shadowing* : **DÉJÀ LIVRÉ par la PR #28** (`tests/test_module_shadowing_guard.py` —
     échec si un module `X.py` coexiste avec un paquet `X/` sous `app/`, le doublon qui avait
     avalé la feature clients v2.63.0). Ne pas le redévelopper : vérifier qu'il tourne en CI
     et l'étendre seulement si sa couverture est incomplète.
- **Lot 2 — API produits + utilisateurs** : `api/routes/product.py` (affectations, champs,
  suppression produit — réutiliser/étendre `app/application/product/`) ; `users.py` →
  `app/application/utilisateurs/`.
- **Lot 3 — API mobile** ⚠️ pièges documentés : le contrat renvoie parfois **HTTP 200 avec
  l'erreur dans le payload** (`/mobile/ship`, bundle) ; les traitements **batch à succès
  partiel** committent le partiel ; `logistique.py` a des **rollbacks conditionnels** —
  reproduire la sémantique EXACTE (transaction par élément vs globale : caractériser AVANT
  de déplacer, au besoin par un test de caractérisation). Obligatoire avant/après : les 22
  tests de contrat + `test_mobile_workflows.py` verts, et diff des routes vide.
- **Lot 4 — API série** : `api/routes/serial.py` → réutiliser `app/application/serials/`
  (créé par PR #27 pour le web) si les cas d'usage coïncident, sinon en créer des dédiés API.
- **Lot 5 — Web restants** : `quality.py` (3 : sauvegarde batch QC…), `settings.py` (2 :
  routes Fiche Client ajoutées inline par la PR #25 — les aligner sur le pattern
  `app/application/settings/`), `admin.py` (2).
- **Lot 6 — Domaine propre** : `product_save.py` : la transaction sort du domaine — soit un
  cas d'usage application qui enveloppe la commande (le domaine garde la logique pure),
  soit le `commit()` remonte aux cas d'usage appelants ; appelants web+API mis à jour
  (imports/appels seulement). Corriger la docstring de `repositories/reference.py`
  (elle documente la règle INVERSE). Documenter en une ligne pourquoi `main.py`/
  `core/logging.py`/`public_mirror.py` restent des exceptions légitimes (jobs/synchro infra).

---

## 7. Garde-fous techniques

- Suite complète : pytest via testcontainers **MariaDB** (Docker requis) ; si le worktree
  n'a pas de venv : `"D:/New project/.venv/Scripts/python.exe" -m pytest`. **ruff : 0 erreur**
  (la baseline 4 n'existe plus — ne pas la réintroduire).
- Chaque lot se termine par : suite COMPLÈTE verte + ruff 0 + STATUS poussé.
- Dépôt PUBLIC : jamais d'IP NAS, domaine réel, secret, dump.
- Commits : préfixe `refactor:`, message FR, footer `Co-Authored-By` de l'agent utilisé.

## 8. Versions et livraison

- Base **v2.64.2**. Bump **patch** par PR (`pyproject.toml` + `app/__init__.py` +
  `CHANGELOG.md` en français).
- **1 PR par lot recommandé** (petits changements réversibles, SKILL §19) ; L0+L1 ensemble
  en 1re PR — le verrou protège la suite ; regroupements possibles si CI verte.
- Collision version/CHANGELOG (main bouge) : première PR mergée gagne, tu re-merges `main`,
  empiles le CHANGELOG, rebumpes, relances les tests (procédure éprouvée PRs #13/#14).

## 9. STATUS_V3.md (modèle, poussé à chaque fin de lot)

```markdown
# STATUS V3 — Zéro transaction en présentation
- Mise à jour : <date+heure> | Branche : refactor/vague3-transactions @ <sha> (poussée : oui)
- État : en cours | bloqué | en attente PR | terminé
- Préalable §0 (mobile.py supprimé de main) : vérifié le <date> : OUI/NON
- Lots : L0 ✅ | L1 ✅ (sha) | L2 en cours…
- Compteur allowlist sentinelle : <n> commit / <m> rollback restants (départ 21/4, cible 0/0)
- Tests : pytest <n> passed (date) ; ruff 0 ; CI : <état>
- Modèle/effort utilisés ce lot : <modèle, conforme §6 ou justifier l'écart>
- Prochaine action : | Risques / blocages :
```

## 10. Fin de mission

1. **Allowlist sentinelle = ∅** sur `app/web/routes` + `app/api/routes` ; les 2 sentinelles
   actives en CI.
2. Suite complète verte + ruff 0 + CI verte ; **diff des routes avant/après vide** ;
   assertions des tests existants inchangées.
3. `product_save.py` sans décision transactionnelle ; docstrings FR sur tout code
   créé/déplacé ; exceptions légitimes documentées.
4. `docs/ai/PROJECT_MEMORY.md` mis à jour (architecture cible ATTEINTE : « toute
   transaction vit en couche application ») ; compte rendu final SKILL §21 au PO ;
   STATUS « terminé ». Le PO merge.
