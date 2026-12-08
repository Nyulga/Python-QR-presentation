---
validated: yes
validated by: reviewer
---
# Acceptance tests — s17-fix-double-soumission

> Written by the implementer in tests mode and committed with the tests, alone:
> `test(s17-fix-double-soumission): acceptance tests`. `ztp-gate tests-frozen s17-fix-double-soumission`
> finds that commit in the history and checks the files below have not changed since. The verdict
> is written by the reviewer in tests mode, per `Test validation: agent`.

| Criterion | Test (file › name) | Red run (assertion) |
|---|---|---|
| AC1 | tests/test_web_formulaires_double_soumission_browser.py › test_ac1_double_clic_post_une_seule_requete | `assert 2 == 1` (second POST émis pendant l'envoi retenu) |
| AC2 | tests/test_web_formulaires_double_soumission_browser.py › test_ac2_echec_data_live_sans_resoumission_et_message | `assert 2 == 1` (resoumission classique après l'échec réseau `route.abort`, 1re phase) |
| AC3 | tests/test_web_formulaires_double_soumission_browser.py › test_ac3_confirmation_annulee_ne_verrouille_pas | `assert 2 == 1` (après confirmation acceptée) |
| AC4 | tests/test_web_formulaires_double_soumission_browser.py › test_ac4_bouton_nomme_une_requete_avec_sa_valeur | `assert 2 == 1` (deux POST `id=42&status=valide`) |

Red run : `uv run pytest tests/test_web_formulaires_double_soumission_browser.py` → 4 failed, 5.04 s,
chacun sur son assertion (sortie : `.ztp/evidence/s17-fix-double-soumission/red.txt`, local).
Squelettes : aucun (le JS existe). Prérequis committés avec les tests : `playwright` dans l'extra
`dev` et marqueur `browser` (`pyproject.toml`, `uv.lock`), sans lesquels le fichier ne s'importe pas.

## Frozen files
- tests/test_web_formulaires_double_soumission_browser.py

## Findings

Revue (reviewer, mode tests, 2026-12-08). `ztp-gate` absent : gel vérifié à la main
(`git diff --quiet 07a5e85 HEAD -- <fichier gelé>` → 0). Red run rejoué (`Test focused`) :
4 failed, chacun sur son `assert 2 == 1`, aucun échec d'import ni de setup. 1 test par critère,
4/25, aucun hors plan, couche conforme au plan et à l'ADR 001 ; sélecteurs `data-testid`/rôle.

Sonde (temporaire, restaurée, `git diff --exit-code -- app/static/js` propre) : un correctif
minimal conforme au plan rend les 4 tests verts ; les deux écarts déclarés (POST retenu jusqu'à
la fin du test, second clic par `page.mouse.click`) sont acceptés : un bouton désactivé n'émet
rien et le clic tombe bien pendant l'envoi.

1. **major — AC2 n'exerce pas « le formulaire redevient utilisable »**
   (`tests/test_web_formulaires_double_soumission_browser.py:175`). Seul `is_enabled()` est
   vérifié. Prouvé par sonde : un correctif qui réactive les boutons mais **laisse la marque
   « envoi en cours »** (toute nouvelle soumission ignorée en silence) passe AC2 au vert. Le
   test reste vert quand la moitié de la règle qu'il nomme est supprimée. Correction attendue,
   dans le même test : après l'échec, re-soumettre et vérifier qu'un 2e POST part
   (`len(serveur.posts) == 2`), sans resoumission automatique avant ce geste.
2. **minor — AC2 ne couvre que l'échec HTTP** (`:157`, `reponse_post = 500`), alors que le
   critère dit « réseau ou HTTP ». Aujourd'hui un seul `.catch` traite les deux, mais un correctif
   qui distinguerait les cas pourrait garder `trigger.submit()` sur l'échec réseau (le titre du
   ticket) sans rougir. Piste à coût nul : simuler l'échec réseau (`route.abort()`) plutôt que le
   500, ou alterner dans le même test.
3. **minor (exécution, pas le fichier gelé)** — `tests/conftest.py:53-59` ajoute `unit` à tout
   test sans fixture MariaDB : ces tests navigateur tombent dans `Test` (`-m "unit and not slow"`)
   et dans le `pytest` complet de la CI (`.github/workflows/ci.yml:42`) tant que la tâche 1
   (`Test` avec `and not browser`, `playwright install` en CI) n'est pas faite. À finir en exécution.

Non vérifié : comportement bfcache/`pageshow` (sans test, à la revue de code) ; aucun template
réel (page minimale, conséquence assumée de l'ADR 001) ; pas de rendu visuel du message.

## Corrections (retour unique aux tests, 2026-12-08)

AC2 seul est modifié ; AC1, AC3, AC4 inchangés. Statut remis à `validated: no` pour nouvelle revue.

- Finding 1 (major) : après l'échec, un nouveau clic utilisateur doit émettre **exactement un**
  POST de plus (`len(serveur.posts) == 2`), après avoir vérifié qu'aucun POST ne part seul avant ce geste.
- Finding 2 (minor) : le même test enchaîne les deux échecs — 1er envoi en échec réseau
  (`route.abort("connectionfailed")`, nouveau mode `"abandonner"` du serveur fictif), puis la
  re-soumission en échec HTTP 500 ; après chacun, aucune resoumission automatique, message `alert` visible.
- Finding 3 : relève du mode code (tâche 1), non traité ici.

Sonde (temporaire, `live-forms.js` restauré, `git diff --exit-code -- app/static/js` propre),
AC2 seul : correctif conforme (marque retirée, message, pas de `submit()`) → vert ; marque
`data-envoi-en-cours` laissée après l'échec → rouge `assert 1 == 2` ; `trigger.submit()` gardé
sur l'échec réseau seulement → rouge `assert 2 == 1`. Red run complet rejoué : 4 failed, chacun
sur son assertion (`red.txt` mis à jour).

## Findings — 2e revue (reviewer, mode tests, 2026-12-08)

Verdict : **validated: yes**. `ztp-gate` absent (acceptance-tests / tests-frozen non exécutables,
vérifiés à la main). Diff `07a5e85..ef7b2cd` : seuls `ServeurFictif` (mode `"abandonner"`, atteint
par AC2 seul) et AC2 changent ; AC1, AC3, AC4 identiques. 1 test par critère, 4/25, couche
conforme au plan (ligne AC2 à jour) et à l'ADR 001, sélecteurs `data-testid`/rôle, aucune logique
de production ajoutée. Red run rejoué (`Test focused`) : 4 failed, chacun sur son assertion
(AC1 `:153`, AC2 `:176`, AC3 `:227`, AC4 `:250`), aucun échec d'import ni de setup.

Sonde (temporaire sur `live-forms.js`, restaurée, `git diff --exit-code -- app/static/js` propre),
AC2 seul : correctif conforme → vert ; marque « en cours » laissée après l'échec → rouge (`:185`) ;
`trigger.submit()` gardé sur l'échec HTTP seulement → rouge (`:185`). Avec la sonde de l'auteur
(resoumission gardée sur l'échec réseau seulement → rouge `:176`), les deux branches de « réseau
ou HTTP » et « redevient utilisable » sont exercées.

- Finding 1 (1re revue, major) : **clos** — prouvé par la sonde « marque laissée » ci-dessus.
- Finding 2 (1re revue, minor) : **clos** — échec réseau (`route.abort`) puis HTTP 500 dans le même test.
- Finding 3 (1re revue, minor) : **ouvert**, reporté au mode code (tâche 1) — inchangé.
- **A. major — ancre du gel introuvable par la procédure.** La procédure de gel cherche le sujet
  exact `test(s17-fix-double-soumission): acceptance tests` ; la branche porte deux commits aux
  sujets français (`07a5e85` « tests d'acceptation », `ef7b2cd` « AC2 couvre… »). La revue de code
  ne trouverait aucune ancre, ou ancrerait sur `07a5e85` et verrait AC2 « modifié après gel ».
  Le contenu gelé validé ici est le blob `bccf55e31e7d3cb49b959db7ba926192b5fe481b`
  (`ef7b2cd`, = HEAD). À régler avant le mode code, sans toucher au contenu : un seul commit de
  tests au sujet exact, ou ancre explicite `ef7b2cd` transmise à la revue de code.
- **B. minor — le message de l'échec HTTP n'est pas prouvé** (`:191`). `alerte.first.is_visible()`
  est satisfait par l'alerte laissée par l'échec réseau : un correctif qui n'affiche rien sur
  l'échec HTTP passe vert. Un seul `.catch` traite les deux aujourd'hui ; à surveiller en revue de code.

Non vérifié : bfcache/`pageshow` (sans test, revue de code) ; aucun template réel (page minimale,
ADR 001) ; rendu visuel du message non regardé ; tests non exécutés dans la CI ni via `Test`.
