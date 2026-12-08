---
validated: no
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
