# BRIEF — Lot T1 (mission perf-tests) : boucle de dev rapide (smoke + workflow)

- **Worktree** : `D:\perf-t1` — branche `perf/t1-smoke-workflow` (base main `038a42d`, rapport T0 inclus).
- **⚠️ AVANT TOUTE CHOSE** : `git fetch origin && git merge origin/main` — le lot P0-1
  (v1.27.5) doit être intégré à main avant que tu commences ; si le merge apporte du neuf,
  repars de là. Ne démarre PAS si le coordinateur n'a pas confirmé l'intégration de P0-1.
- **Modèle conseillé** : Sonnet 5 · medium (lot d'outillage, pas de logique métier).
- **Version cible** : **1.27.6** (bump `pyproject.toml` + `app/__init__.py` + `CHANGELOG.md`).
- **Livraison** : commit(s) sur la branche, PAS de push ; note de livraison §7 puis annonce.

## 1. Contexte — LIS D'ABORD `docs/ai/RAPPORT_PERF_TESTS_T0.md`

Mesures T0 (baseline v1.27.4, logs bruts `docs/ai/t0-logs/`) : `-m unit` = **26 min 59 s**
(1 046 tests) alors que `pyproject.toml:105` promet « < 2 min ». Le marquage est correct
(0 conteneur Docker pendant le run unit) mais « sans Docker » ≠ rapide : un test de CHARGE de
190 s (`test_load_c7.py::test_charge_login_intranet_repete`) + ~50-100 parcours app complets à
13-23 s pièce vivent dans unit. Objectif du lot : **une boucle de dev qui tourne en ~2 min**,
sans supprimer ni affaiblir aucun test.

## 2. Livrables

### a) Marqueur `slow` (explicite, pas de magie)
- Déclarer `slow` dans `pyproject.toml` (`markers = [...]`).
- Poser `@pytest.mark.slow` EXPLICITEMENT sur les tests unit mesurés lents. Source de vérité =
  `docs/ai/t0-logs/unit.log` (`--durations=30`) + une re-mesure de contrôle de ta part
  (`uv run pytest -m unit --durations=100 --co` ne donne pas les durées : refais tourner la
  suite unit UNE fois avec `--durations=0` en avant-plan pour avoir la liste complète, ~27 min,
  et archive la sortie dans `docs/ai/t0-logs/unit-durations-full.log`).
- **Seuil : ≥ 5 s par test** (paramétrés : si un scénario paramétré a des variantes lentes, le
  marqueur se pose sur le test entier — pas de demi-mesure par variante). Ajuste le seuil si
  nécessaire pour atteindre la cible du §3 et documente le seuil retenu.
- Cas particulier : `test_load_c7.py` est un test de charge — marque-le `slow` ET vérifie
  qu'il reste dans la suite complète (rien n'est exclu de `uv run pytest` sans filtre).

### b) Sélection « smoke » documentée
- La boucle rapide = `uv run pytest -m "unit and not slow"`. Pas de nouveau marqueur `smoke`
  positif si `unit and not slow` suffit — n'introduis un alias que s'il apporte quelque chose
  (par ex. `addopts` ou section doc) et justifie-le.
- **Cible : < 3 min** sur cette machine (mesure réelle exigée dans la note de livraison).
  Si le seuil 5 s ne suffit pas, descends-le (4 s, 3 s...) en documentant, SANS jamais
  retirer un test de la suite complète.

### c) Corrections de documentation/sémantique
- `pyproject.toml:105` : remplacer le « < 2 min » mensonger par les VRAIS chiffres et la
  VRAIE grille de sélection (boucle rapide / unit complet / integration / concurrency /
  suite complète) — chiffres T0 à l'appui.
- Consigne concurrency : documenter que la vraie séparation est
  `-m "integration and not concurrency"` (les 6 tests concurrency sont double-marqués
  integration — constat T0 §5) partout où la doc en parle (pyproject, CONTRIBUTING/README/
  docs de dev là où c'est déjà décrit — cherche, ne suppose pas).
- Rédiger la grille « workflow de dev » (où le coordinateur la demandera aux prochains briefs) :
  1. pendant le dev : fichier/test ciblé (`uv run pytest tests/test_x.py -x`) ;
  2. avant commit : `-m "unit and not slow"` (< 3 min) ;
  3. avant livraison : suite complète (~1 h 15, en avant-plan) — INCHANGÉ.
  Emplacement : la doc de dev existante si elle existe, sinon section dans
  `docs/ai/MISSION_PERF_TESTS.md` + renvoi depuis pyproject.

### d) Interdits (rappel mission)
- AUCUN test supprimé, déplacé hors collecte, skippé ou affaibli.
- `uv run pytest` sans filtre continue de TOUT lancer (1 195 tests) — prouve-le
  (`--collect-only -q | tail` avant/après : même compte).
- Pas de pytest-xdist (c'est T5), pas de refonte fixtures (T2/T3), pas de changement CI (T4).

## 3. Preuves exigées (note de livraison)

- Compte collecté avant/après identique (1 195).
- Durée mesurée réelle de `-m "unit and not slow"` (< 3 min) ET de `-m "unit and slow"`
  (la somme doit recouper les 27 min du T0, aux variations machine près).
- Liste des tests marqués `slow` (nombre + fichiers) et seuil retenu.
- Suite complète finale : `uv run pytest` EN AVANT-PLAN (~1 h 15 — ne JAMAIS conclure sans le
  résultat réel), `ruff check app scripts tests`, `python -m compileall`.
- Écarts éventuels documentés (section Écarts), jamais silencieux.

## 4. Règles opérationnelles

- Tu ne touches à RIEN hors de ce worktree ; jamais de `git switch` dans `D:\New project`.
- **Docker : jamais de `docker stop`/`rm` par filtre/motif global** (démon partagé, Ryuk
  nettoie) — tu ne stoppes que ce que TU as créé, par id exact.
- Machine réservée pendant tes mesures : signale dans ta note toute charge parasite.

## 5. Hors périmètre (ne pas toucher, c'est prévu ailleurs)

- T2 (SQLite session-scope+rollback) et T3 (conteneurs MariaDB partagés) : APRÈS la mission E1
  (décision PO 2026-07-23). T4 (CI étagée) : au 2026-08-01 avec la réactivation d'Actions.
  T5 (xdist), T6 (tests lents un par un — le paramétré ×8 de `test_error_log_workflow`, le
  hash de mot de passe...) : après lecture des rapports précédents.

## 6. Note de livraison (à remplir par l'exécuteur)

_(commit hash, chiffres mesurés, liste slow, écarts, points d'attention revue)_
