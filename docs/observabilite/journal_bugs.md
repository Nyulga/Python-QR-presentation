# Journal des bugs — module d'observabilité interne

> Documentation vivante, mise à jour à chaque lot de la campagne « journal de
> bugs → mini-Sentry ». Voir la fiche mission complète :
> [`docs/ai/missions/MISSION_JOURNAL_BUGS_OBSERVABILITE.md`](../ai/missions/MISSION_JOURNAL_BUGS_OBSERVABILITE.md).

## Vue d'ensemble

Le journal de bugs capture les exceptions non gérées de l'intranet (jamais du
service public — isolation stricte, voir plus bas) dans la table `error_logs`,
consultable en lecture par les superadmins sur `/admin/bugs`.

## Schéma (état après Lot 1 — migration `0014_error_logs_observability`)

| Colonne | Rôle | Alimentée par |
|---|---|---|
| `request_id`, `level`, `source`, `method`, `path`, `status_code`, `exc_type`, `message`, `traceback`, `username`, `client_ip`, `resolved`, `created_at` | Socle historique | Handler global (`app/main.py`) |
| `severity` (info/warning/error/critical) | Gravité | `build_error_record` — `"error"` par défaut pour toute exception non gérée |
| `category` | Classement métier | `build_error_record` — `"unknown"` tant que le Lot 3 ne mappe pas les types d'exception |
| `status` (open/in_progress/resolved/ignored/duplicate) | Statut de résolution, remplace progressivement `resolved` | `build_error_record` à la création (`"open"`) ; `ErrorLogRepository.set_resolved` en résolution/réouverture |
| `fingerprint`, `occurrence_count`, `first_seen_at`, `last_seen_at` | Socle regroupement | Colonnes posées en Lot 1, logique de regroupement réelle = **Lot 2** |
| `environment`, `app_version`, `commit_sha`, `route_name`, `query_string_redacted`, `request_body_redacted`, `user_id`, `user_role`, `user_agent`, `referer` | Socle contexte enrichi | Colonnes posées en Lot 1, remplissage réel = **Lot 3** |
| `resolved_by_user_id`, `resolved_by_username`, `resolved_at`, `resolution_comment`, `fixed_in_version`, `linked_github_issue`, `linked_github_pr`, `linked_commit_sha`, `ignored_reason`, `duplicate_of_error_id` | Socle workflow de résolution | `resolved_by_*`/`resolved_at` alimentés dès le Lot 1 (résolution via `/admin/bugs/{id}/resolve`) ; le reste = **Lot 4** |

`resolved` (booléen historique) reste toujours synchronisé avec `status`
(`status == "resolved"` ⟺ `resolved is True`) pour ne casser aucun code existant.

## Compteur "non résolues" (corrigé au Lot 1)

L'ancien template calculait `total − résolues de la page affichée`, ce qui
donnait un chiffre faux dès la page 2 ou avec un filtre actif. Le compteur est
désormais calculé côté base par `ErrorLogRepository.count(only_unresolved=True, …)`
sur tout le périmètre filtré, indépendamment de la pagination.

## Isolation du service public (F3 — ne pas casser)

Le conteneur public (`app/public_main.py`) journalise ses exceptions en
stdout/fichier uniquement — **il n'écrit jamais dans `error_logs`** de la base
principale. Toute évolution du journal de bugs doit préserver cette isolation ;
`source="public"` dans `error_logs` ne peut donc provenir que de flux internes
déclenchés côté intranet (ex. échec de synchronisation miroir, Lot 7).

## Sécurité — redaction

Toute donnée capturée passe par `app/core/logging.py::redact()` /
`_redact_str()` avant persistance : mots de passe, tokens (CSRF, API,
Authorization), cookies, sessions et clés sont remplacés par
`***redacted***`, y compris dans les dictionnaires imbriqués. Le traceback et
le contexte détaillé restent visibles uniquement aux superadmins
(`require_web_user(request, db, ("superadmin",))`).

## Rétention

Rétention actuelle : nombre de lignes maximum (`APSYS_ERROR_LOG_RETENTION_MAX_ROWS`
via `log_retention_max_rows`, purge par `ErrorLogRepository.trim_to`). Une
rétention par durée (jours) est prévue au **Lot 2** pour les occurrences
détaillées, et au **Lot 5** pour les futurs événements sécurité.

## Suivi des lots

Voir le tableau d'avancement dans la fiche mission. Lot 1 livré en v2.67.0
(migration `0014_error_logs_observability`).
