# RAPPORT T0 — Mesure baseline de la suite de tests (AUCUNE optimisation)

- **Date des mesures** : 2026-07-22, 22 h 32 → 23 h 49 (machine seule, aucun autre exécuteur).
- **Baseline** : branche `perf/t0-baseline`, commit `459df50` = main `9bd1038` (v1.27.4) mergé.
- **Collecte** : **1 195 tests** (1 046 unit + 149 integration, dont 6 portent aussi `concurrency`).
- **Méthode** : 3 runs séquentiels en arrière-plan (`time uv run pytest -m <marqueur> --durations=30`),
  logs bruts dans `docs/ai/t0-logs/` (unit/integration/concurrency.log + meta.log :
  codes retour, horodatages, nb de conteneurs Docker avant/après chaque run).

## 1. Écart de protocole (documenté, décision PO)

Le brief prévoyait 4 mesures (les 3 suites + la suite complète avec couverture). Sur question
du PO (« 3 h vraiment nécessaire ? »), le 4e run a été SUPPRIMÉ :

- la durée de la suite complète est déjà mesurée **2× en conditions réelles le même jour** :
  **1 h 11 min 43 s** (livraison durcissement, 1 184 tests) et **~75 min** (lot UI, 1 164 tests) ;
- la somme des 3 suites mesurées ici (**1 h 16 min 24 s**) recoupe ces deux chiffres à ±5 min —
  la suite complète = exactement la réunion des 3 suites marquées, la cohérence est prouvée ;
- le **surcoût de la couverture** (`--cov`, activée uniquement en CI) n'est donc PAS mesuré par T0 —
  à mesurer plus tard en A/B sur le sous-ensemble `unit` seul (rattaché à T4, avant le 2026-08-01).

## 2. Tableau de mesures

| Suite | Sélection | Tests | Résultat | Durée (real) | Conteneurs Docker | Cause dominante |
|---|---|---|---|---|---|---|
| unit | `-m unit` | 1 046 | 1046/0/0 | **26 min 59 s** | **0 démarré** (2→2) | ~50-100 tests app complets à 13-23 s pièce + 1 test de charge à 190 s |
| integration | `-m integration` | 149 | 149/0/0 | **46 min 04 s** | oui (2→3 au sample) | tests de migrations Alembic (~24 min de `call` sur le top 10) + démarrages MariaDB répétés (~13 min de `setup`) |
| concurrency | `-m concurrency` | 6 | 6/0/0 | **3 min 48 s** | oui (2→3 au sample) | 2 setups conteneur = 212 s sur 226 s (**94 % d'overhead**) |
| **Somme** | | 1 195* | 0 échec | **1 h 16 min 51 s** | | |
| Suite complète (référence réelle) | sans `-m` | 1 184-1 195 | 0 échec | **1 h 11 - 1 h 15** | | mesurée 2× le 2026-07-22 (durcissement, UI) |

\* les 6 tests `concurrency` sont AUSSI marqués `integration` (double comptage de ~4 min dans la
somme — cohérent avec la suite complète légèrement plus courte que la somme).

Codes retour : `unit exit=0`, `integration exit=0`, `concurrency exit=0` (meta.log).

## 3. Constat majeur : « unit » n'est PAS la suite rapide promise

`pyproject.toml` annonce « Suite rapide, sans Docker (< 2 min) : uv run pytest -m unit ».
**Mesuré : 26 min 59 s — 13× l'annonce.** Le marquage est *techniquement correct*
(0 conteneur Docker démarré pendant le run unit, vérifié au meta.log) mais « pas de Docker »
≠ « rapide » :

Top des coupables (extrait `--durations=30`, log complet en annexe) :

| Durée | Test | Nature |
|---|---|---|
| 189,8 s | `test_load_c7.py::test_charge_login_intranet_repete` | **test de CHARGE** (logins répétés) marqué unit |
| 23,4 s | `test_catalog_import.py::test_import_link_follows_permission_for_custom_roles` | parcours app complet |
| 23,1 s | `test_serials_generations_route.py::test_generations_page_paginates_antichronological` | pagination réelle |
| 8× ~19 s | `test_error_log_workflow.py::test_operateur_cannot_use_workflow_routes[...]` | même scénario paramétré ×8, ~19 s CHACUN |
| 15-17 s | `test_catalog_import.py` (×4), `test_serials_generations_route.py` (×2)… | parcours app complets |

Le top 30 cumule ~700 s (44 % de la suite unit) ; la moyenne est à 1,5 s/test.
Hypothèse principale (à confirmer en T1/T6, PAS corrigée en T0) : hachage de mot de passe
réel (argon2/bcrypt) à chaque login de chaque test + montage complet de l'app par test.
Le paramétré ×8 à 19 s/scénario (même setup rejoué 8 fois pour vérifier 8 routes) est
l'archétype de la cible T6.

## 4. Intégration : deux gisements distincts

1. **Tests de migrations** (~24 min sur le top 10 des `call`) : `test_alembic_no_drift` seul =
   **6 min 06 s** ; les cycles upgrade/downgrade (0022, roles, 0023, recette C8, mirror, portal,
   legacy) = 3 min chacun environ. C'est de la valeur réelle (aucun à supprimer) mais candidat
   nightly/release plutôt que chaque push (T4).
2. **Démarrages MariaDB répétés** (~13 min de `setup` visibles) : `test_document_counters`
   209 s, `test_recette_acceptance` 179 s, puis ~80-86 s × 5 modules (portal_repositories,
   portal_admin, portal_auto_grant, legacy_consult, legacy_import). Chaque module/fixture racine
   paie son conteneur + ses migrations → **gisement T3 (conteneurs partagés) : ~13-15 min**.

## 5. Concurrency : 94 % d'overhead

6 tests dont les `call` cumulent < 7 s, pour 3 min 48 s de run : 2 setups conteneur
(126 s + 85 s) mangent tout. Partage de conteneur (T3) ou adossement à la suite integration
(déjà le cas : les 6 sont double-marqués) règle la question. ⚠️ Nuance découverte :
`-m integration` INCLUT les 6 tests concurrency (double marquage) — la consigne « concurrency
à lancer SEUL » impose donc `-m "integration and not concurrency"` pour une vraie séparation (T1).

## 6. Audit du hook de marquage (Phase 2)

- `tests/conftest.py:48-59` : `pytest_collection_modifyitems` marque `integration` tout test dont
  la clôture transitive de fixtures touche `{mariadb_engine, mariadb_session, legacy_url,
  portal_url, portal_engine}` OU portant déjà `@pytest.mark.integration` explicite (cas des
  migrations qui démarrent leur conteneur dans le corps du test) ; `unit` = tout le reste.
- **Verdict : le hook fonctionne comme documenté** (preuve empirique : 0 conteneur démarré
  pendant les 27 min du run unit). Le problème n'est pas le mécanisme, c'est la **sémantique** :
  `unit` = « sans Docker », pas « rapide ». Il manque un axe orthogonal (`slow`, ou un vrai
  `smoke` positif) — c'est exactement le lot T1.
- À corriger dès T1 : le commentaire mensonger `pyproject.toml:105` (« < 2 min »).

## 7. Leviers chiffrés pour la suite (estimations, à valider lot par lot)

| Lot | Levier | Gain estimé (sur 1 h 15) |
|---|---|---|
| T1 | marqueur `smoke` + workflow dev (la boucle courante ne lance plus tout) | boucle dev : 27 min → cible < 2 min réels |
| T2 | SQLite session-scope + rollback par test | part de la suite unit hors top-lents |
| T3 | conteneurs MariaDB partagés | **~13-17 min** (setups integration + concurrency) |
| T4 | CI étagée (PR/main/nightly/release, cancel-in-progress, migrations en nightly) | quota Actions ; migrations ~24 min sorties du chemin PR |
| T5 | pytest-xdist sur unit seul | fraction des 27 min unit |
| T6 | tests lents ciblés (hash de mdp, paramétré ×8, test de charge) | plusieurs minutes sur unit |

Rappel des interdits (brief) : aucun test supprimé, aucun scénario affaibli, pas de SQLite là où
MariaDB est le comportement testé, pas de parallélisation de `concurrency`.

## 8. Annexes

Logs bruts commités : `docs/ai/t0-logs/{unit,integration,concurrency,meta}.log`
(sortie pytest complète, `--durations=30`, `time`, comptages `docker ps`).
