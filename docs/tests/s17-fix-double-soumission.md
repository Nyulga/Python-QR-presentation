---
validated: no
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
| AC2 | tests/test_web_formulaires_double_soumission_browser.py › test_ac2_echec_data_live_sans_resoumission_et_message | `assert 2 == 1` (resoumission classique après le 500) |
| AC3 | tests/test_web_formulaires_double_soumission_browser.py › test_ac3_confirmation_annulee_ne_verrouille_pas | `assert 2 == 1` (après confirmation acceptée) |
| AC4 | tests/test_web_formulaires_double_soumission_browser.py › test_ac4_bouton_nomme_une_requete_avec_sa_valeur | `assert 2 == 1` (deux POST `id=42&status=valide`) |

Red run : `uv run pytest tests/test_web_formulaires_double_soumission_browser.py` → 4 failed, 4.77 s,
chacun sur son assertion (sortie : `.ztp/evidence/s17-fix-double-soumission/red.txt`, local).
Squelettes : aucun (le JS existe). Prérequis committés avec les tests : `playwright` dans l'extra
`dev` et marqueur `browser` (`pyproject.toml`, `uv.lock`), sans lesquels le fichier ne s'importe pas.

## Frozen files
- tests/test_web_formulaires_double_soumission_browser.py

## Findings
