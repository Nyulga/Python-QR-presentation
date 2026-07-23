# MISSION — Performance de la suite de tests

Suivi des lots de la mission perf-tests (réduction du temps de la suite, sans
jamais supprimer ni affaiblir un test). Contexte complet : [`RAPPORT_PERF_TESTS_T0.md`](RAPPORT_PERF_TESTS_T0.md)
(baseline chiffrée) et les briefs `BRIEF_PERF_TESTS_T*.md`.

## Grille « workflow de dev » (à jour depuis T1, v1.27.6)

| Étape | Commande | Cible mesurée |
|---|---|---|
| 1. Pendant le dev, fichier/test ciblé | `uv run pytest tests/test_x.py -x` | secondes |
| 2. Avant commit, boucle rapide | `uv run pytest -m "unit and not slow"` | **< 3 min** (mesuré 2 min 21 s, cf. §2 ci-dessous) |
| 3. Avant livraison, suite complète | `uv run pytest` (sans filtre, EN AVANT-PLAN) | ~1 h 15 — **INCHANGÉ**, ne jamais sauter |

Sélections intermédiaires (diagnostics ciblés, pas la boucle quotidienne) :

| Sélection | Commande | Contenu |
|---|---|---|
| Unit complet (sans Docker) | `uv run pytest -m unit` | 1 054 tests, ~19-27 min selon machine — comprend les tests `slow` |
| Unit lents seuls | `uv run pytest -m "unit and slow"` | 65 tests, ~16 min |
| Intégration MariaDB | `uv run pytest -m integration` | Docker requis |
| Intégration SANS concurrency | `uv run pytest -m "integration and not concurrency"` | **vraie séparation** — `-m concurrency` seul RECOUPE integration (double marquage, cf. §3) |
| Concurrence seule | `uv run pytest -m concurrency` | à lancer SEUL, jamais avec une autre suite testcontainers en parallèle |

## 1. T0 — Baseline (v1.27.4, aucune optimisation)

Voir [`RAPPORT_PERF_TESTS_T0.md`](RAPPORT_PERF_TESTS_T0.md). Résumé : `-m unit`
= 26 min 59 s (1 046 tests) alors que la doc annonçait « < 2 min ». Cause : un
test de charge (190 s) + ~50-100 parcours app complets (13-23 s pièce) marqués
`unit` (0 Docker = correct, mais pas rapide).

## 2. T1 — Marqueur `slow` + boucle de dev rapide (v1.27.6) ✅ TERMINÉ

- **Marqueur `slow`** posé EXPLICITEMENT sur 59 fonctions de test (65 items de
  collecte, un test paramétré à 7 variantes — `test_operateur_cannot_use_workflow_routes` —
  comptant pour 1 fonction marquée mais 7 items) réparties sur 21 fichiers.
  Source de vérité : re-mesure de contrôle `uv run pytest -m unit --durations=0`
  (v1.27.5, post-merge P0-1), archivée dans
  [`t0-logs/unit-durations-full.log`](t0-logs/unit-durations-full.log).
- **Seuil retenu : ≥ 5 s/test** (call, setup ou teardown) — suffisant pour
  atteindre la cible sans descendre plus bas.
- `test_load_c7.py` (test de charge, 190 s) est marqué `slow` ET reste dans
  `uv run pytest` sans filtre (rien n'est exclu de la suite complète).
- **Mesures réelles (cette machine, 2026-07-23, après merge P0-1 v1.27.5)** :
  - `-m "unit and not slow"` : **989 passed, 138.56 s (2 min 21 s)** — cible
    < 3 min atteinte. Log : [`t0-logs/t1-fast-loop.log`](t0-logs/t1-fast-loop.log).
  - `-m "unit and slow"` : **65 passed, 948.60 s (15 min 50 s)**. Log :
    [`t0-logs/t1-slow-complement.log`](t0-logs/t1-slow-complement.log).
  - Somme : 1 087 s (18 min 07 s) ≈ recoupe le run `-m unit` isolé mesuré à
    19 min 01 s (1 054 passed) la même session — cohérent aux variations
    machine près (les deux runs partagés paient un peu plus d'overhead
    cumulé que le run unique).
- **Collecte inchangée** : `uv run pytest --collect-only -q` = **1 204 tests**
  avant ET après le lot (le brief citait 1 195 : chiffre d'AVANT l'intégration
  de P0-1/v1.27.5, qui a ajouté 9 tests nets — écart documenté dans la note de
  livraison du brief T1, pas un effet de ce lot).

## 3. Concurrency ⊂ integration (constat T0, corrigé en doc T1)

`-m integration` INCLUT déjà les 6 tests `concurrency` (double marquage
automatique : un test qui touche les fixtures MariaDB racine hérite de
`integration`, et porte en plus `concurrency` s'il est explicitement marqué
comme tel dans son fichier). Conséquence : lancer `-m concurrency` seul puis
`-m integration` seul REJOUE ces 6 tests deux fois. Pour une vraie partition
sans doublon : `uv run pytest -m "integration and not concurrency"` (le reste
de l'intégration) + `uv run pytest -m concurrency` (les 6, toujours SEUL,
jamais avec une autre suite testcontainers en parallèle — cf. §1.2 du rapport
T0 sur le partage de conteneurs).

## 4. Lots suivants (hors périmètre T1)

- **T2** (SQLite session-scope + rollback par test) et **T3** (conteneurs
  MariaDB partagés) : après la mission E1 (décision PO 2026-07-23).
- **T4** (CI étagée PR/main/nightly/release) : au 2026-08-01, avec la
  réactivation de GitHub Actions.
- **T5** (pytest-xdist sur unit) : après T2/T3.
- **T6** (tests lents ciblés un par un — le paramétré ×7
  `test_operateur_cannot_use_workflow_routes`, le hachage de mot de passe
  réel à chaque login, le test de charge `test_load_c7.py`...) : après lecture
  des rapports précédents. La liste des 59 fonctions marquées `slow` (§2) est
  le point de départ direct de ce lot.
