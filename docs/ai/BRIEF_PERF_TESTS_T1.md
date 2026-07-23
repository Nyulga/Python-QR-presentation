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

## 6. Note de livraison (remplie par l'exécuteur — 2026-07-23)

**Livraison T1 prête pour revue.**

### Commit
- Branche `perf/t1-smoke-workflow`, **commit `ea5c6bd`** (parent = merge
  `1f9bf95` de `origin/main`, qui intègre P0-1/v1.27.5 confirmée par le
  coordinateur). **Non poussé**.

### Fichiers touchés
- `pyproject.toml` : marqueur `slow` déclaré + commentaire de grille corrigé
  (« < 2 min » mensonger remplacé) + clarification `concurrency ⊂ integration`.
- 21 fichiers `tests/test_*.py` : `@pytest.mark.slow` posé sur 59 fonctions
  (65 items de collecte). `import pytest` ajouté dans
  `test_application_logistique_ship_route.py` (absent avant, requis pour le
  décorateur) — import réordonné (stdlib avant tierce-partie, ruff-clean).
- `docs/ai/MISSION_PERF_TESTS.md` (nouveau) : grille workflow de dev + suivi
  T0-T6.
- `README.md` : renvoi depuis « Vérification développeur » vers la grille.
- `docs/ai/t0-logs/unit-durations-full.log` (nouveau, force-ajouté malgré
  `.gitignore:*.log`, comme les logs T0 existants) : sortie complète
  `--durations=0` de la re-mesure de contrôle.
- Version : `app/__init__.py`, `pyproject.toml`, `uv.lock` (report du bump),
  `CHANGELOG.md` → **1.27.6**.

### Chiffres mesurés (cette machine, 2026-07-23, après merge P0-1 v1.27.5)
- **Collecte** : `--collect-only -q` = **1204 tests** avant ET après le lot
  (identique — preuve exigée §3/§4d). Écart au brief : celui-ci citait 1195,
  chiffre du T0 AVANT l'intégration P0-1 (+9 tests nets) — pas un effet de T1.
- **Re-mesure de contrôle `-m unit --durations=0`** (source de vérité du
  marquage) : `1054 passed, 150 deselected, 1141.33s (19 min 01 s)` — plus
  rapide que les 26 min 59 s du T0 (v1.27.4) sur cette même machine ; variation
  imputée à la machine/charge du moment (aucune autre charge lourde connue
  pendant les runs, mais T0 et T1 sont deux sessions distinctes à des heures
  différentes — non recontrôlé).
- **Boucle de dev rapide `-m "unit and not slow"`** : **989 passed, deselected
  215, 138.56 s (2 min 21 s)** — cible < 3 min **atteinte**, seuil 5 s
  suffisant (pas besoin de descendre à 4/3 s).
- **Complément `-m "unit and slow"`** : **65 passed, deselected 1139, 948.60 s
  (15 min 50 s)**. Somme fast+slow = 1087,16 s (18 min 07 s) ≈ recoupe les
  19 min 01 s du run `-m unit` isolé (± ~1 min, cohérent avec l'overhead
  cumulé de deux process pytest distincts vs un seul).
- **Suite complète finale (avant-plan)** : **`1204 passed, 1 warning in
  3449.96s (0:57:29)`** — 0 échec. Warning PRÉEXISTANT (`conftest_mariadb`
  déjà importé), sans rapport avec ce lot.
- `ruff check app scripts tests` = **All checks passed**.
- `python -m compileall app scripts tests` = **exit 0**.

### Liste des tests marqués `slow`
**59 fonctions, seuil ≥ 5 s (call/setup/teardown), 21 fichiers** — détail
complet dans `docs/ai/MISSION_PERF_TESTS.md` §2 et diff du commit. Répartition
par fichier : `test_catalog_import.py` (7), `test_error_log_workflow.py` (5,
dont le paramétré ×7 `test_operateur_cannot_use_workflow_routes` compté 1×),
`test_security_permissions.py` (5), `test_clients_routes.py` (4),
`test_serials_generate_route.py` (4), `test_serials_generations_route.py` (4),
`test_delivery_notes.py` (3), `test_error_log_journal.py` (3),
`test_manufacturing_sheets.py` (3), `test_qc_reference_rules_ui.py` (3),
`test_application_logistique_ship_route.py` (2), `test_easter_egg_isolation.py`
(2), `test_facturation.py` (2), `test_load_c7.py` (2, dont le test de charge),
`test_login_ratelimit.py` (2), `test_nameplate.py` (2), `test_qc_procedure.py`
(2), et 1 chacun pour `test_labels_geometry.py`, `test_legacy_import.py`,
`test_product_save_route_wiring.py`, `test_system_events.py`.

### Écarts au brief
1. **Chiffre de collecte 1204 vs 1195** (§3 du brief) : le brief a été rédigé
   avant l'intégration de P0-1 (v1.27.5), qui a ajouté 9 tests nets côté
   auto-grant portail. Le worktree a bien démarré du merge confirmé par le
   coordinateur (commit `1f9bf95`) — 1204 est la collecte réelle post-merge,
   stable avant/après ce lot. Pas d'action requise, juste un chiffre daté.
2. **Docs historiques NON corrigées** (`docs/ai/STATUS_DURCISSEMENT_BACKEND.md`,
   `docs/ai/PR_DESCRIPTION_DURCISSEMENT.md`, entrées CHANGELOG < 1.27.6) :
   ces documents relatent une mission déjà livrée et mergée (durcissement C7,
   close) — j'ai choisi de ne PAS réécrire leurs chiffres historiques (qui
   étaient exacts au moment où ils ont été écrits) pour ne pas fausser
   l'archive. Seule la doc VIVANTE (pyproject.toml, README, nouvelle
   MISSION_PERF_TESTS.md) porte les chiffres à jour. `tests/conftest.py` a
   été relu : son commentaire ne contient aucune affirmation fausse sur
   `-m concurrency`, donc pas touché.
3. **Environnement** : le worktree `D:\perf-t1` avait un venv désynchronisé du
   lockfile après le merge (dépendances dev — httpx, ruff, testcontainers —
   absentes malgré leur présence dans `uv.lock`, cause probable : `uv sync`
   sans `--extra dev` lors d'une étape antérieure). `uv sync --extra dev`
   exécuté avant toute mesure — sans rapport avec le code du lot, mentionné
   pour traçabilité si la revue observe une différence d'environnement.

### Points d'attention pour la revue
- Le seuil 5 s a été appliqué strictement sur la re-mesure de contrôle
  `--durations=0` (pas seulement le `--durations=30` du T0, qui aurait
  manqué des tests sous le top 30) — 65 items ≥ 5 s trouvés au lieu des ~30
  visibles dans `docs/ai/t0-logs/unit.log`.
- Le test paramétré `test_operateur_cannot_use_workflow_routes` (7 variantes,
  toutes ≥ 5 s ici — 190 s→19s chacune, même coût de login/CSRF/DB rejoué 7×)
  est marqué en UNE fois sur la fonction entière (conforme §2a « pas de
  demi-mesure par variante »). Candidat direct pour T6 (dédoublonnage du
  setup).
- Aucun test supprimé/déplacé/skippé : seuls des décorateurs `@pytest.mark.slow`
  ajoutés + 1 import + pyproject/doc. `git diff --stat` = 21 fichiers de test
  modifiés, aucune suppression de ligne de test.
- Machine réservée pendant toutes les mesures ; aucun autre exécuteur connu.
  Conteneurs testcontainers nettoyés par Ryuk (aucun `docker stop/rm` par
  filtre global — le lot T1 ne démarre d'ailleurs aucun conteneur, `-m unit`
  = 0 Docker).

## 7. Revue coordinateur — ✅ VALIDÉE (2026-07-23)

Revue empirique sur `ea5c6bd` :
- **Diff vérifié** : 21 fichiers de test en AJOUTS SEULS (0 suppression, contrôle
  `--numstat`), marqueur `slow` déclaré avec un libellé qui verrouille le contrat
  (« jamais sautés en CI »), commentaire pyproject corrigé avec les vrais chiffres.
- **Preuves rejouées par le coordinateur** : collecte 1204 avant/après identique,
  sélection `unit and slow` = 65 items (= annonce), **boucle rapide rejouée :
  989 passed en 2 min 28** (exécuteur : 2 min 21 — corroboré indépendamment),
  ruff propre, compileall OK, version 1.27.6 cohérente.
- Suite complète exécuteur : 1204/0/0 en 57 min 29 (avant-plan) — plausible et
  corroborée par les sous-ensembles rejoués.
- **Écarts 1-3 : ACCEPTÉS** (1204 vs 1195 = P0-1 intégrée entre-temps ; docs
  historiques laissées exactes à leur date ; resync venv documenté).

Verdict : **GO intégration v1.27.6.** La règle des briefs suivants change : les
exécuteurs utiliseront la grille (ciblé → `-m "unit and not slow"` avant commit →
suite complète avant livraison uniquement).
