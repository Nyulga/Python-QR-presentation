# Corrective work — s16-fix-backup-retry

Source: github Nyulga/Python-QR-Code#96
Source revision: 2026-12-08T09:43:20Z
Retrieved at: 2026-12-08T09:45:36Z

> Execution brief for a defect, not product perimeter and not an intent.
> The tracker remains authoritative. Missing or conflicting requirements need human triage.

## Defect
La boucle du service `apsys-backup` (`docker-compose.yml`) attend 24 h (`sleep 86400`)
après chaque cycle, qu'il ait réussi ou échoué. Au redémarrage automatique des conteneurs
(NAS ou démon Docker redémarré, `restart: unless-stopped`), `depends_on: service_healthy`
n'est pas appliqué : le backup démarre avant MariaDB, le premier cycle échoue
(`Can't connect to server on 'db' (115)`) et aucune sauvegarde n'est faite pendant 24 h.
Preuves prod : 2026-10-27 23:31 UTC (trou ~35 h) et 2026-11-24 23:30 UTC (trou ~48 h) ;
bug #7 du journal (watchdog 26 h), 31 occurrences.

## Acceptance criteria
- [ ] AC1 — Un cycle en échec (au moins une base en ECHEC) est suivi d'une nouvelle tentative après une attente courte (300 s) et non 24 h ; le cycle suivant réussi produit le dump principal puis reprend l'attente de 24 h.
- [ ] AC2 — Les nouvelles tentatives sont bornées : après 12 échecs consécutifs (~1 h), la boucle reprend l'attente de 24 h (pas de martèlement indéfini).

## Complexity
1 — un seul bloc shell d'un seul fichier.

## Dependencies
None

## Agentic notes
Release concernée : v1.2.1 (le défaut existe depuis l'introduction de la boucle).
Hors périmètre : vraie copie hors NAS ; seuil du watchdog. Déploiement : rsync +
`docker compose up -d apsys-backup` (recréation du conteneur, aucune image à rebâtir).
