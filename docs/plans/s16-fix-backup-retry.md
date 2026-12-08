---
validated: yes
track: flow
---
# Plan — Story s16-fix-backup-retry (flow)

Branch: `feature/s16-fix-backup-retry`
Source : `docs/tickets/s16-fix-backup-retry.md` (GitHub #96).

## Target story
Le service de sauvegarde retente un cycle en échec toutes les 5 min (au plus 12 fois)
au lieu d'attendre 24 h. AC1 : échec → attente 300 s, puis succès → dump + attente 86400 s.
AC2 : 12 échecs consécutifs → retour à l'attente 86400 s.

## Verified facts
- PRÉMISSE confirmée : `docker-compose.yml:465` `sleep 86400` est inconditionnel, après le
  bloc qui compte `errors` (`:346` `errors=0`, incrémenté à chaque `ECHEC`). Aucune reprise.
- La boucle commence `docker-compose.yml:344` (`while true; do`), après la sonde
  fail-fast `:343` (`rm -f /backups/.rw-probe`).
- Le script est la dernière entrée de `services.apsys-backup.command` (liste `bash -c |`),
  avec l'échappement compose `$$` pour `$` (ex. `$$(date)`).
- Preuve prod (logs, 2026-12-08) : cycles OK en ~1 s ; échecs 2026-10-27 23:31 et
  2026-11-24 23:30 = `2002 Can't connect to server on 'db'` sur les 5 bases, puis 24 h d'attente.
- Watchdog : `app/main.py:301` `_check_backup_freshness`, seuil `app/core/config.py:70`
  (26 h) — inchangé.
- Tests existants : `tests/test_backup_compose.py` (5 tests, lecture YAML ; l'un exige
  `touch /backups/.rw-probe` avant `while true`) — doivent rester verts.
- Harnais vérifié sur ce poste : `shutil.which("bash")` = Git Bash ; un stub `sleep` placé
  en tête de PATH (via `os.pathsep`) est bien appelé et peut terminer la boucle par
  `kill -TERM $PPID` ; `gzip`, `sha256sum`, `find`, `date` présents.
- Seule occurrence de `sleep 86400` dans du code suivi : `docker-compose.yml`
  (l'autre est un audit en docs).

## Open questions
- Aucune bloquante. 300 s × 12 est la valeur du ticket (« ordre de grandeur ») ; constantes
  nommées dans le script pour qu'on les ajuste sans toucher la logique.

## Escalation check
migration : non · nouvel écran : non · autorisation/tenant : non · contrat d'API : non ·
dépendance ajoutée : non (PyYAML déjà utilisé par les tests existants).

## Tasks (ordered)
1. [x] Tests d'acceptation `tests/test_backup_compose_retry.py` (AC1, AC2), prouvés rouges,
       revus, gelés (`test(s16-fix-backup-retry): acceptance tests`).
2. [x] `docker-compose.yml` : compteur d'échecs consécutifs ; `errors > 0` et compteur < 12 →
       `sleep 300` ; sinon remise à zéro du compteur et `sleep 86400`. Une ligne de log
       stderr `BACKUP RETRY n/12 dans 300 s` à chaque nouvelle tentative.
3. [x] `docs/deployment.md` ou `docs/PROD_CHECKLIST.md` §backup : une phrase sur la reprise
       (5 min × 12). Focused : les 2 fichiers de tests backup.

## Run interdicts
- Rien d'autre ne change dans le service : image, `read_only`, `cap_drop`/`cap_add`,
  volumes, sonde fail-fast, dumps, rétention, copie offsite (vérifiable par diff).
- Aucun autre service du compose modifié.
- Ne pas modifier `app/` (watchdog) ni les 5 tests existants.
- Échappement compose respecté : tout `$` du shell écrit `$$`.

## The point everything turns on
Le choix du délai dépend du compteur d'échecs **consécutifs**, remis à zéro par un succès.
Risques : (1) compteur non remis à zéro → après 12 incidents espacés, plus jamais de reprise
(AC1 le verrait si l'implémentation remet à zéro au mauvais endroit — à comparer au diff) ;
(2) `$` non doublé → compose interpole une variable vide au démarrage (le harnais doit
dé-échapper `$$`→`$` exactement comme compose) ; (3) `errors` partiel (une seule base en
échec) doit aussi déclencher la reprise.

## Files touched
`docker-compose.yml`, `tests/test_backup_compose_retry.py` (nouveau),
`docs/PROD_CHECKLIST.md`, `docs/tickets/s16-fix-backup-retry.md`, ce plan.

## Acceptance tests
| Criterion | Test (file › name) | Layer |
|---|---|---|
| AC1 | tests/test_backup_compose_retry.py › test_ac1_cycle_en_echec_retente_apres_300s | script réel du compose exécuté sous bash, `mariadb-dump`/`sleep` simulés par PATH |
| AC2 | tests/test_backup_compose_retry.py › test_ac2_retentatives_bornees_a_12 | idem |

## Test strategy
Le script est extrait du YAML (`command[-1]`), dé-échappé (`$$`→`$`), `/backups` et
`/offsite` redirigés vers `tmp_path`, exécuté par `bash`. Stubs en tête de PATH :
`mariadb-dump` (échoue N fois via un compteur fichier, puis écrit un SQL factice) et
`sleep` (journalise sa durée, termine la boucle après K appels). Assertions sur la suite
des durées de `sleep` et la présence d'un `main-*.sql.gz` valide — un effet, pas du texte.
Neutralisation attendue : remettre `sleep 86400` inconditionnel rend AC1 et AC2 rouges.
2 tests ; budget 25. `slow` si ≥ 5 s. Pas d'E2E (`E2E tool: —`), pas d'écran.

## Definition of Done
2 tests verts, 5 existants verts, grille `unit and not slow` verte (suite complète non
requise : rien d'applicatif ne change), revue `Ship allowed: yes`, PR vers `main`, puis
déploiement NAS : rsync + `sudo docker compose up -d apsys-backup` et log
`main OK` observé.
