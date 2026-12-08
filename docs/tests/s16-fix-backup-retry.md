---
validated: yes
validated by: reviewer
---
# Acceptance tests — s16-fix-backup-retry

> Written by the implementer in tests mode and committed with the tests, alone:
> `test(s16-fix-backup-retry): acceptance tests`. `ztp-gate tests-frozen s16-fix-backup-retry`
> finds that commit in the history and checks the files below have not changed since.

## Frozen files
- tests/test_backup_compose_retry.py

## Notes
- Aucun squelette : le code sous test est le script shell de `docker-compose.yml`, exécuté
  tel quel ; les deux tests échouent sur leur assertion (`['86400', '86400'] != ['300', '86400']`
  pour AC1, première attente `86400` au lieu de `300` pour AC2), pas sur le harnais.
- Lecture d'AC2 retenue : le 12e échec consécutif est suivi de l'attente de 24 h
  (11 attentes de 300 s entre les 12 cycles en échec). Le test vérifie aussi que le cycle
  suivant (13e, encore en échec) relance une attente de 300 s : le compteur est remis à zéro
  après le plafond (tâche 2 du plan : « sinon remise à zéro du compteur et `sleep 86400` »).
- AC2 marqué `slow` (~10 s mesurées) : exclu de `uv run pytest -m "unit and not slow"`,
  exécuté par `Test focused`.

## Findings

- minor — `tests/test_backup_compose_retry.py:130` : AC1 ne provoque l'échec que sur la base
  principale (seule base configurée). Une implémentation qui conditionnerait la reprise à
  l'échec de `main` au lieu de `errors > 0` resterait verte, alors qu'AC1 dit « au moins une
  base en ECHEC » et que le plan nomme ce risque (3). Non bloquant : à vérifier au diff en revue
  de code (la condition doit porter sur `errors`).

Revue (reviewer, 2026-12-08) : `ztp-gate acceptance-tests` exit 0 ; 1 test par critère, aucun
en trop ; couche adaptée (script réel du compose exécuté) ; 2/25 ; pas de squelette, pas de
forme creuse (stubs qui journalisent, ne rejouent pas la règle) ; `Test focused` : 2 rouges sur
leur assertion (AC1 `['86400','86400'] != ['300','86400']`, AC2 index 0 `86400 != 300`), le
harnais tourne (attentes journalisées, boucle terminée). AC2 jugé selon la lecture du
propriétaire du plan (11 × 300 puis 86400) ; la 13e attente `300` (remise à zéro du compteur)
suit la tâche 2 du plan.
