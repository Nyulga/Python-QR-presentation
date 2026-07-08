# MISSION M4 — Découper les gros repositories `quality.py` et `product_query.py` (app python)

> **Fiche autonome.** Tu es l'instance M4 d'une campagne de 4 missions parallèles
> (« éclatement god files », juillet 2026). Tout ce dont tu as besoin est ici + dans le dépôt.
> Tu es MAÎTRE de cette mission : les choix internes (noms définitifs, regroupements)
> t'appartiennent tant que les invariants ci-dessous sont respectés.

## 1. Contexte projet (minimum vital)

- Monorepo `D:\New project` (GitHub `origin`) : app python FastAPI « APSYS QR intranet »
  (`app/`, **v2.58.0** sur `main` @ `50acf90`) + app mobile Android (ne te concerne pas).
  Référence de développement : **`SKILL.md` à la racine** (à lire en entier).
- Audit SKILL.md du 2026-07-08, dans `app/domain/repositories/` :
  - `quality.py` = **896 lignes** : 2 fonctions de sérialisation + 2 classes distinctes —
    `QualityControlRuleRepository` (règles de contrôle, l. ~92) et
    `QualityControlRepository` (contrôles + historique, l. ~670). Deux responsabilités
    voisines mais séparables (SKILL §12.1/§14) ;
  - `product_query.py` = **878 lignes** pour UNE seule classe `ProductQueryMixin`
    (toutes les lectures produits : recherches, filtres, listes, fiches). Le découpage
    lecture/écriture existe déjà (`product_write.py` = 311 L, ne pas y toucher).
- ⚠️ Ces 2 fichiers sont importés par des routes que d'AUTRES missions refactorent en
  parallèle (M2 : web logistique/fab ; M3 : api mobile). D'où ta contrainte n°1 :
  **rétrocompatibilité d'import totale** (ré-exports), pour un merge sans conflit.

## 2. Ta mission en une phrase

Découper `quality.py` et `product_query.py` en modules cohérents ≤ ~500 lignes, **en
conservant les chemins d'import et les API publiques STRICTEMENT identiques** (façades de
ré-export), à comportement inchangé.

## 3. Démarrage obligatoire (dans l'ordre)

1. Vérifie que tu es dans TON dossier de travail dédié (worktree `D:\missions\m4` ou
   équivalent fourni par le PO) : `git branch --show-current` doit afficher
   `refactor/repositories-split` (créée depuis `origin/main` @ `50acf90`).
   Sinon : `git fetch origin && git switch -c refactor/repositories-split origin/main`.
2. Lis `SKILL.md` (racine) et `docs/ai/PROJECT_MEMORY.md`.
3. Fournis au PO l'évaluation SKILL §4 (confiance, risques, hypothèses).
4. **Lot 0** : committe cette fiche (si absente) + crée `docs/ai/missions/STATUS_M4.md`
   (modèle §8) ; pousse (`git push -u origin HEAD`).

## 4. Zone et interdits

**Ta zone exclusive (tu es le SEUL à y toucher)** :
- `app/domain/repositories/quality.py` + les nouveaux fichiers frères que tu crées dans
  `app/domain/repositories/` ;
- `app/domain/repositories/product_query.py` + ses nouveaux modules ;
- tes éventuels tests complémentaires `tests/test_repositories_split*.py` ;
- + `STATUS_M4.md`, tes fichiers `demandes/`, entrée `CHANGELOG.md`, version
  (`pyproject.toml`, `app/__init__.py`), ta section `PROJECT_MEMORY.md` (fin de mission).

**Interdits stricts :**
- **AUCUNE modification d'import chez les consommateurs** (routes web/api, services,
  mirror_sync…) : c'est la façade de ré-export qui garantit ça. Si tu es tenté de modifier
  un fichier hors zone, ton découpage est mauvais — recommence autrement.
- `app/web/**` (M2), `app/api/**` (M3), `mobile-android/**` (M1), `product_write.py`,
  `models.py` — même une ligne.
- Aucun changement de comportement SQL : mêmes requêtes, mêmes résultats, mêmes effets.
  Déplacement PUR, pas de réécriture opportuniste, pas d'« optimisation » au passage (§2).
- Signatures et noms publics : `QualityControlRuleRepository`, `QualityControlRepository`,
  `quality_control_dict`, `quality_history_dict`, `ProductQueryMixin` (et tout autre nom
  importé ailleurs) restent importables aux MÊMES chemins qu'aujourd'hui.
- Aucune migration, aucune dépendance. Pas de commit sur `main` : branche + PR, le PO merge.

## 5. Lots

Chaque lot se termine par : suite pytest COMPLÈTE verte + ruff (baseline = 4) +
STATUS mis à jour + push.

- **Lot 1 — Cartographie (sans rien modifier)** : recense qui importe quoi depuis
  `quality.py` et `product_query.py` (`grep -rn "repositories.quality\|repositories.product_query\|import quality\|ProductQueryMixin"`),
  liste les méthodes de `ProductQueryMixin` et regroupe-les par thème (recherche/filtres,
  listes logistique/stock, fiches produit, résolutions référence/sous-ensemble…).
  Publie le plan de découpe dans ton STATUS + risques.
- **Lot 2 — `quality.py`** : découpe en `quality_rules.py` (repository des règles) et
  `quality_controls.py` (repository des contrôles + historique + fonctions de
  sérialisation) — ou un autre découpage que ta cartographie justifie mieux.
  `quality.py` devient une **façade de ré-export documentée en FR** (« fichier conservé
  pour compatibilité d'import ; le code vit dans… »).
- **Lot 3 — `product_query.py`** : éclate le mixin en modules thématiques (ex.
  `product_search.py`, `product_listing.py`, `product_sheet.py`… — noms à toi, explicites
  §14). `ProductQueryMixin` reste composé/assemblé à l'IDENTIQUE pour ses utilisateurs
  (héritage de mixins thématiques ou ré-export : à toi de choisir la solution la plus
  simple et la plus lisible, §22). `product_query.py` = façade de ré-export.
- **Lot 4 — Finition** : docstrings FR (§18) en tête de chaque nouveau module (rôle,
  périmètre des requêtes, effets de bord éventuels) ; vérifie les cibles ; bump version
  PATCH + CHANGELOG ; compte rendu §21.

**Cibles de fin de mission** : aucun fichier de `repositories/` > ~500 L (hors façades) ;
zéro import modifié hors de ta zone ; comportement identique prouvé par la suite complète.

## 6. Garde-fous techniques

- Preuve d'iso-fonctionnalité : la suite pytest complète (377+ tests, ~8 min) couvre
  largement ces repositories (dont tests d'intégration MariaDB/testcontainers). Elle doit
  passer INCHANGÉE. Si un test échoue, c'est ton découpage qui est faux.
- Ré-export : `from app.domain.repositories.quality_rules import QualityControlRuleRepository`
  etc. dans `quality.py`, avec `__all__` explicite. Vérifie qu'aucun `isinstance`/import
  dynamique ne dépend du module d'origine (ta cartographie Lot 1 le dira).
- CI GitHub (Security + lint-and-test) verte sur ta branche avant PR.

## 7. Versions et livraison

- Bump **patch** (2.58.x libre) dans `pyproject.toml` + `app/__init__.py` + entrée
  `CHANGELOG.md` (`refactor(domain): découpage repositories quality/product_query (v2.58.x)`).
- Collision version/CHANGELOG avec M2/M3 au merge : première PR mergée gagne ; toi tu
  re-merges `main`, tu empiles le CHANGELOG, tu rebumpes, tu relances les tests
  (procédure éprouvée PRs #13/#14). Tu merges APRÈS M3 et M2 idéalement (tes ré-exports
  absorbent leurs refactors sans conflit).
- PR finale : `refactor(domain): repositories quality & product_query découpés, imports
  rétrocompatibles (v2.58.x)`.

## 8. Coordination — STATUS obligatoire

Fichier `docs/ai/missions/STATUS_M4.md`, mis à jour et POUSSÉ à chaque fin de lot :

```markdown
# STATUS M4 — Découpage repositories
- Mise à jour : <date+heure>
- Branche : refactor/repositories-split @ <sha court> (poussée : oui)
- État : en cours | bloqué | en attente PR | terminé
- Lots : L0 ✅ | L1 ✅ (sha) | L2 en cours…
- Compat imports : ré-exports en place, 0 fichier consommateur modifié : oui/non
- Tests : pytest <n> passed ; ruff baseline 4 OK ; CI : <état>
- Demandes émises / reçues : <n° + état> | aucune
- Dépendances de merge : merger après M3/M2 (conseillé) | autre
- Prochaine action :
- Risques / blocages :
```

Avant chaque nouveau lot, consulte les autres missions :

```bash
git fetch origin
git show origin/refactor/api-mobile-split:docs/ai/missions/STATUS_M3.md
git show origin/refactor/web-application-logistique:docs/ai/missions/STATUS_M2.md
git show origin/refactor/mobile-mainactivity-split:docs/ai/missions/STATUS_M1.md
```

(M2 et M3 APPELLENT tes repositories : tant que tes ré-exports tiennent, ils n'ont rien à
faire. Si l'un d'eux te demande une évolution de repository, c'est TOI qui la réalises.)

## 9. Demandes inter-missions (règle : le propriétaire réalise)

Tu ne codes JAMAIS hors de ta zone ; **toute demande touchant `quality.py` /
`product_query.py` est réalisée PAR TOI**. Routage :

| Besoin | Propriétaire |
|---|---|
| Kotlin / APK | **M1** |
| `app/api/routes/mobile*`, `helpers.py` | **M3** |
| Pages web logistique/fin de fab, `app/application/**` | **M2** |
| Autre (features, autres routes, alembic…) | **PO** (hors campagne) |

Procédure : fichier `docs/ai/missions/demandes/DEMANDE_<n>_M4_vers_<My>.md` sur TA branche
(modèle : date/urgence, contexte, besoin précis, alternative), signalé dans ton STATUS
**et au PO** qui relaie. Demande acceptée = dépendance de merge notée des 2 côtés.
Campagne iso-fonctionnelle : besoin de changer un comportement = dérive → PO.

## 10. Fin de mission

1. Cibles atteintes : fichiers ≤ ~500 L (hors façades), ré-exports compat, zéro
   consommateur modifié, docstrings FR.
2. Suite pytest complète verte + ruff baseline + CI verte.
3. `docs/ai/PROJECT_MEMORY.md` : ta section ajoutée (y noter que les façades pourront être
   supprimées en vague 2, quand M2/M3 seront mergées et les imports basculés).
4. Compte rendu final SKILL §21 au PO ; PR ouverte ; STATUS « terminé ». Le PO merge
   (après M3/M2 idéalement).
