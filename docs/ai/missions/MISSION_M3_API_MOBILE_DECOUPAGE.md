# MISSION M3 — Découper l'API mobile `mobile.py` + renommer `helpers.py` (app python)

> **Fiche autonome.** Tu es l'instance M3 d'une campagne de 4 missions parallèles
> (« éclatement god files », juillet 2026). Tout ce dont tu as besoin est ici + dans le dépôt.
> Tu es MAÎTRE de cette mission : les choix internes (noms définitifs des modules, découpage
> fin) t'appartiennent tant que les invariants ci-dessous sont respectés.

## 1. Contexte projet (minimum vital)

- Monorepo `D:\New project` (GitHub `origin`) : app python FastAPI « APSYS QR intranet »
  (`app/`, **v2.58.0** sur `main` @ `50acf90`) + app mobile Android (`mobile-android/`,
  APK 0.9.61 EN SERVICE côté test terrain — il consomme l'API que tu refactores).
  Référence de développement : **`SKILL.md` à la racine** (à lire en entier).
- Audit SKILL.md du 2026-07-08 : `app/api/routes/mobile.py` = **853 lignes** qui cumulent
  ~20 helpers privés + les endpoints de PLUSIEURS domaines (dashboard, résolution de jeton,
  fin de fabrication : save/stock/bundle, contexte logistique…). Plusieurs raisons de
  changer coexistent → à découper (SKILL §14). Et `app/api/routes/helpers.py` (214 L) =
  nom vague interdit par §14.
- **Le contrat de cette API est FIGÉ et documenté** : `docs/ai/CANAL_AUDIT_POUR_CODEX.md`
  (audit des 12 endpoints `/api/mobile/*`, avec 2 pièges connus : réponses « HTTP 200 mais
  erreur métier » sur bundle/ship, et batch à succès partiel). Des tests de non-régression
  du contrat existent (~22 tests : resolve-token, scan/check, manufacturing, quality).

## 2. Ta mission en une phrase

Éclater `app/api/routes/mobile.py` en un paquet `app/api/routes/mobile/` organisé par
domaine métier, renommer `helpers.py` en nom(s) explicite(s), **sans changer le contrat
d'UN SEUL octet** (chemins, payloads, codes, messages).

## 3. Démarrage obligatoire (dans l'ordre)

1. Vérifie que tu es dans TON dossier de travail dédié (worktree `D:\missions\m3` ou
   équivalent fourni par le PO) : `git branch --show-current` doit afficher
   `refactor/api-mobile-split` (créée depuis `origin/main` @ `50acf90`).
   Sinon : `git fetch origin && git switch -c refactor/api-mobile-split origin/main`.
2. Lis `SKILL.md` (racine), `docs/ai/PROJECT_MEMORY.md` **et
   `docs/ai/CANAL_AUDIT_POUR_CODEX.md`** (le contrat que tu dois préserver).
3. Fournis au PO l'évaluation SKILL §4 (confiance, risques, hypothèses).
4. **Lot 0** : committe cette fiche (si absente) + crée `docs/ai/missions/STATUS_M3.md`
   (modèle §8) ; pousse (`git push -u origin HEAD`).

## 4. Zone et interdits

**Ta zone exclusive (tu es le SEUL à y toucher)** :
- `app/api/routes/mobile.py` → futur paquet `app/api/routes/mobile/**` ;
- `app/api/routes/helpers.py` (renommage inclus) ;
- tes éventuels nouveaux tests de câblage `tests/test_api_mobile_split*.py` ;
- + `STATUS_M3.md`, tes fichiers `demandes/`, entrée `CHANGELOG.md`, version
  (`pyproject.toml`, `app/__init__.py`), ta section `PROJECT_MEMORY.md` (fin de mission).

**Exception autorisée (mécanique uniquement)** : mise à jour des lignes d'IMPORT dans les
autres `app/api/routes/*.py` (et `app/main.py` si le montage du routeur l'exige) rendue
nécessaire par le renommage/le paquet — imports et montage SEULEMENT, rien d'autre.

**Interdits stricts :**
- `app/web/**` (zone M2), `app/domain/repositories/{quality,product_query}.py` (zone M4),
  `mobile-android/**` (zone M1) — même une ligne.
- **Les ~22 tests de contrat existants restent verts SANS AUCUNE MODIFICATION** de leur
  contenu. C'est ton garde-fou n°1 : si un de ces tests doit changer, c'est que tu as
  cassé le contrat → reviens en arrière.
- Aucun changement : chemins d'URL, noms de routes, schémas de payloads (clés, types,
  ordre sémantique), codes HTTP, messages d'erreur, comportement des pièges « 200-erreur »
  et du succès partiel batch. L'APK 0.9.61 en dépend directement.
- Signatures des repositories : inchangées. Aucune migration, aucune dépendance.
- Pas de commit sur `main` : tout sur ta branche, PR vers `main`, le PO merge.

## 5. Lots

Chaque lot se termine par : suite pytest COMPLÈTE verte (dont les 22 tests contrat
intacts) + ruff (baseline = 4) + STATUS mis à jour + push.

- **Lot 1 — Cartographie (sans rien modifier)** : liste les endpoints et les ~20 helpers de
  `mobile.py`, classe-les par domaine (dashboard/jeton, fin de fab, logistique, champs
  spécifiques partagés), identifie qui utilise quoi. Publie le plan de découpe (fonction →
  fichier cible) dans ton STATUS + risques.
- **Lot 2 — Paquet par domaines** : crée `app/api/routes/mobile/` :
  - `dashboard.py` (dashboard + résolution de jeton),
  - `manufacturing.py` (contexte fin de fab, save, mise en stock, bundle),
  - `logistique.py` (contexte logistique, expédition mobile),
  - un module de champs partagés au nom EXPLICITE (pas `helpers.py` ! ex.
    `champs_specifiques.py` / `payload_fields.py` — à toi de nommer d'après le contenu),
  - `__init__.py` qui agrège les sous-routeurs en UN routeur avec les **chemins exacts**
    d'aujourd'hui (aucun changement de préfixe ni d'ordre de résolution).
  Déplacement PUR : pas de réécriture opportuniste du code déplacé.
- **Lot 3 — Renommage `helpers.py`** : nom(s) explicite(s) d'après le contenu réel +
  mise à jour des imports `app/api/routes/*` (exception §4). Ré-export temporaire toléré
  seulement si nécessaire, sinon suppression propre.
- **Lot 4 — Finition** : docstrings FR (§18) en tête de chaque nouveau module (rôle, domaine
  métier, contrats servis, effets de bord) ; si utile, un petit test de câblage
  (tous les chemins `/api/mobile/*` répondent comme avant — liste des routes comparée) ;
  bump version PATCH + CHANGELOG ; compte rendu §21.

**Cibles de fin de mission** : plus de `mobile.py` monolithique ; aucun fichier du paquet
> ~350 L ; `helpers.py` disparu au profit de noms explicites ; contrat prouvé intact par
les tests existants non modifiés.

## 6. Garde-fous techniques

- Technique recommandée pour prouver l'iso-fonctionnalité du routeur : avant/après,
  exporter la liste `(méthode, chemin, nom)` des routes montées et la comparer
  (test ou script jetable — mentionne le résultat dans ton STATUS).
- Suite de tests : 377+ tests, ~8 min en local. CI GitHub (Security + lint-and-test)
  verte sur ta branche avant PR.
- Ne touche PAS aux limiteurs de débit et à leur état module-level si tu en croises —
  déplacement à l'identique uniquement (le reset entre tests est géré par
  `tests/conftest.py::_fresh_login_guard`).

## 7. Versions et livraison

- Bump **patch** (2.58.x libre) dans `pyproject.toml` + `app/__init__.py` + entrée
  `CHANGELOG.md` (`refactor(api): découpage api mobile par domaines (v2.58.x)`).
- Collision version/CHANGELOG avec M2/M4 au merge : première PR mergée gagne ; toi tu
  re-merges `main`, tu empiles le CHANGELOG, tu rebumpes, tu relances les tests
  (procédure éprouvée PRs #13/#14 — documente-le dans ta PR).
- PR finale : `refactor(api): mobile.py éclaté par domaines, contrat inchangé (v2.58.x)`.
  Tu es la candidate au **premier merge** de la campagne (risque le plus faible).

## 8. Coordination — STATUS obligatoire

Fichier `docs/ai/missions/STATUS_M3.md`, mis à jour et POUSSÉ à chaque fin de lot :

```markdown
# STATUS M3 — Découpage API mobile
- Mise à jour : <date+heure>
- Branche : refactor/api-mobile-split @ <sha court> (poussée : oui)
- État : en cours | bloqué | en attente PR | terminé
- Lots : L0 ✅ | L1 ✅ (sha) | L2 en cours…
- Contrat : 22 tests contrat verts NON MODIFIÉS : oui/non (dernier run <date>)
- Tests : pytest <n> passed ; ruff baseline 4 OK ; CI : <état>
- Demandes émises / reçues : <n° + état> | aucune
- Dépendances de merge : | aucune
- Prochaine action :
- Risques / blocages :
```

Avant chaque nouveau lot, consulte les autres missions :

```bash
git fetch origin
git show origin/refactor/mobile-mainactivity-split:docs/ai/missions/STATUS_M1.md
git show origin/refactor/web-application-logistique:docs/ai/missions/STATUS_M2.md
git show origin/refactor/repositories-split:docs/ai/missions/STATUS_M4.md
```

(M1 refactore le CLIENT Kotlin de ton API — contrat figé des deux côtés, donc aucune
action requise ; mais si M1 t'envoie une demande, c'est TOI qui codes côté serveur.)

## 9. Demandes inter-missions (règle : le propriétaire réalise)

Tu ne codes JAMAIS hors de ta zone, et les autres ne touchent jamais la tienne :
**toute demande de changement sur `/api/mobile/*` (notamment venant de M1/mobile) est
réalisée PAR TOI** dans ta branche. Routage :

| Besoin | Propriétaire |
|---|---|
| Kotlin / APK | **M1** |
| Pages web logistique/fin de fab, `app/application/**` | **M2** |
| `app/domain/repositories/{quality,product_query}.py` | **M4** |
| Autre (features, autres routes, alembic…) | **PO** (hors campagne) |

Procédure : fichier `docs/ai/missions/demandes/DEMANDE_<n>_M3_vers_<My>.md` sur TA branche
(modèle : date/urgence, contexte, besoin précis, alternative), signalé dans ton STATUS
**et au PO** qui relaie. Demande acceptée = dépendance de merge notée des 2 côtés.
Rappel : campagne iso-fonctionnelle — un changement de contrat demandé par quiconque est
une dérive de périmètre → arbitrage PO obligatoire.

## 10. Fin de mission

1. Cibles atteintes : paquet par domaines ≤ ~350 L/fichier, `helpers.py` renommé,
   docstrings FR, contrat intact (tests non modifiés verts + comparaison des routes).
2. Suite pytest complète verte + ruff baseline + CI verte.
3. `docs/ai/PROJECT_MEMORY.md` : ta section ajoutée.
4. Compte rendu final SKILL §21 au PO ; PR ouverte ; STATUS « terminé ». Le PO merge
   (toi en premier, idéalement).
