# Journal des bugs — module d'observabilité interne

> Documentation vivante, mise à jour à chaque lot de la campagne « journal de
> bugs → mini-Sentry ». Voir la fiche mission complète :
> [`docs/ai/missions/MISSION_JOURNAL_BUGS_OBSERVABILITE.md`](../ai/missions/MISSION_JOURNAL_BUGS_OBSERVABILITE.md).

## Vue d'ensemble

Le journal de bugs capture les exceptions non gérées de l'intranet (jamais du
service public — isolation stricte, voir plus bas) dans la table `error_logs`,
consultable en lecture par les superadmins sur `/admin/bugs`.

## Schéma (état après Lot 1 — migration `0016_error_logs_observability`)

| Colonne | Rôle | Alimentée par |
|---|---|---|
| `request_id`, `level`, `source`, `method`, `path`, `status_code`, `exc_type`, `message`, `traceback`, `username`, `client_ip`, `resolved`, `created_at` | Socle historique | Handler global (`app/main.py`) |
| `severity` (info/warning/error/critical) | Gravité | `build_error_record` — `"error"` par défaut pour toute exception non gérée |
| `category` | Classement métier | `build_error_record` — `"unknown"` tant que le Lot 3 ne mappe pas les types d'exception |
| `status` (open/in_progress/resolved/ignored/duplicate) | Statut de résolution, remplace progressivement `resolved` | `build_error_record` à la création (`"open"`) ; `ErrorLogRepository.set_resolved` en résolution/réouverture |
| `fingerprint`, `occurrence_count`, `first_seen_at`, `last_seen_at` | Regroupement | **Lot 2** : `build_error_record` calcule l'empreinte ; `record_occurrence` incrémente `occurrence_count` + `last_seen_at` |
| `environment`, `app_version`, `commit_sha`, `route_name`, `query_string_redacted`, `request_body_redacted`, `user_id`, `user_role`, `user_agent`, `referer` | Contexte enrichi | **Lot 3** : `build_error_record` + handler capturent le contexte (query/body rédigés) ; `user_role`/`username` résolus depuis `user_id` dans `persist_error` |
| `resolved_by_user_id`, `resolved_by_username`, `resolved_at`, `resolution_comment`, `fixed_in_version`, `linked_github_issue`, `linked_github_pr`, `linked_commit_sha`, `ignored_reason`, `duplicate_of_error_id` | Socle workflow de résolution | `resolved_by_*`/`resolved_at` alimentés dès le Lot 1 (résolution via `/admin/bugs/{id}/resolve`) ; le reste = **Lot 4** |

`resolved` (booléen historique) reste toujours synchronisé avec `status`
(`status == "resolved"` ⟺ `resolved is True`) pour ne casser aucun code existant.

## Regroupement des bugs identiques (Lot 2 — table `error_log_occurrences`)

Depuis le Lot 2, `error_logs` porte le **bug groupé** (une ligne par empreinte
active) et `error_log_occurrences` conserve **chaque apparition réelle**
(request_id, chemin, message, traceback, contexte… — tout déjà rédigé).

**Empreinte (`fingerprint`)** — `compute_fingerprint()` dans `app/core/logging.py`
compose `source | méthode | chemin_normalisé | exc_type | cadre_applicatif` puis
hache en SHA-256 (64 hex). Le *chemin normalisé* préfère le gabarit de route
FastAPI (`/product/{id}`) ; à défaut `normalize_path()` remplace les segments
variables (numériques, UUID, jetons hex ≥ 12) par `{id}`. Le *cadre applicatif*
est la frame de trace la plus profonde appartenant au paquet `app`
(ex. `app/domain/repositories/product.py:214`) — la plus significative pour
distinguer deux causes racines sous une même route.

**Flux (`ErrorLogRepository.record_occurrence`)** :
1. cherche le groupe **actif** (non résolu) de l'empreinte, avec `SELECT … FOR UPDATE`
   (sérialise les incréments concurrents sur MariaDB/InnoDB ; ignoré sous SQLite) ;
2. s'il existe → `occurrence_count += 1`, `last_seen_at = maintenant` ;
   sinon → nouveau bug groupé (donc un bug **résolu qui réapparaît crée un
   nouveau groupe ouvert** → détection de régression) ;
3. dans tous les cas, insère une ligne d'occurrence.

`occurrence_count` est un **total cumulé** : après purge des occurrences
anciennes, il peut dépasser le nombre de lignes conservées dans
`error_log_occurrences` (`count_occurrences`). Concurrence : en dernier recours
(course sur la toute première occurrence, sans ligne à verrouiller) on peut
obtenir 2 groupes plutôt qu'une exception — dégradation acceptée et documentée.

Le détail d'un bug (`/admin/bugs/{id}`) affiche le total, première/dernière
apparition, l'empreinte et les 20 dernières occurrences ; la liste affiche un
badge « ×N » quand `occurrence_count > 1`.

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

### Contexte enrichi & corps de requête (Lot 3)

À chaque exception, le handler intranet capture un contexte reproductible mais
**toujours rédigé** : `route_name`, `user_id` (+ `user_role`/`username` résolus
en base par `persist_error`), `user_agent`, `referer`, `environment`,
`app_version`, `commit_sha`, plus la **query string** et le **corps** rédigés.

`redact_request_body(request)` applique des garde-fous stricts :
- **ne lit jamais le flux** — n'utilise que ce que Starlette a déjà mis en cache
  (`request._form` si l'endpoint a parsé un formulaire, sinon `request._body`) ;
  sinon renonce (`None`). Cela évite de casser un handler en aval ou de bloquer
  sur un flux épuisé ;
- **formulaire** (urlencoded/multipart) → dict rédigé par clés ; les **fichiers
  uploadés ne sont jamais lus** (`***fichier***`) ;
- **JSON** → `redact()` récursif ; **texte** → `_redact_str` ; **binaire**
  (image/audio/video/octet-stream/pdf/zip/gzip) → `***binaire***` ;
- résultat borné à **8 Ko** (query string : 4 Ko) ; **les cookies ne sont jamais
  capturés** (aucun en-tête n'est lu par la capture du corps).

Le service public (`app/public_main.py`) reste isolé (F3) : il journalise en
stdout via `build_error_record` mais **ne persiste pas** et ne capture pas ce
contexte enrichi.

## Rétention

Appliquée à chaque persistance d'erreur (`persist_error`), best-effort :

| Réglage (`APSYS_…`) | Défaut | Effet |
|---|---|---|
| `ERROR_LOG_RETENTION_MAX_ROWS` (`log_retention_max_rows`) | 5000 | plafond de bugs groupés (les plus anciens supprimés au-delà) |
| `ERROR_LOG_RETENTION_DAYS` (`error_log_retention_days`) | 90 | supprime les bugs groupés inactifs (dernière apparition) depuis > N jours ; `0` = désactivé |
| `ERROR_OCCURRENCE_RETENTION_DAYS` (`error_occurrence_retention_days`) | 30 | supprime les **occurrences détaillées** de > N jours (le bug groupé, lui, survit) ; `0` = désactivé |

Principe : garder les bugs groupés plus longtemps (90 j) que les occurrences
détaillées (30 j). Supprimer un bug groupé supprime aussi ses occurrences (sans
dépendre du `ON DELETE CASCADE`, désactivé sous SQLite). Rétention des futurs
événements sécurité = **Lot 5**.

## Workflow de résolution (Lot 4)

`status` couvre désormais tout le cycle de vie : `open` → `in_progress` →
`resolved` / `ignored` / `duplicate`, avec retour possible à `open` (rouvrir).
Chaque transition passe par une méthode dédiée du repository
(`set_resolved`, `mark_in_progress`, `mark_ignored`, `mark_duplicate`) appelée
depuis un cas d'usage `app/application/journaux/bugs.py` qui porte le commit.
Rouvrir un bug efface son historique « ignoré »/« doublon » (redevient un bug
actif ordinaire) ; résoudre peut enregistrer un commentaire et la version
corrigée ; marquer doublon valide la cible (existe, différente du bug lui-même)
avant d'écrire (`DuplicateTargetError` sinon, sans transaction consommée).
`fixed_in_version` et les liens GitHub (`linked_github_issue/pr/commit_sha`)
sont éditables indépendamment du statut via `update_links`.

### Interface `/admin/bugs`

Compteurs globaux (non filtrés par la liste) : total, ouverts
(`open`+`in_progress`), critiques (ouverts ET gravité critique), nouveaux
depuis 24 h (`ErrorLogRepository.dashboard_counters()`). Même méthode utilisée
pour le badge du dashboard admin (superadmin uniquement, tuile « vue rapide »
dans `app/web/routes/admin.py`).

Filtres combinables : source, catégorie, gravité, statut, version, recherche
texte. Tri : plus récent (défaut), dernière occurrence (`last_seen_at`), nombre
d'occurrences. Purge sélective (spéc §11.3) : résolus depuis plus de N jours,
tous les ignorés, occurrences d'un bug précis (garde le groupe), ou tout le
journal (confirmation forte, inchangé).

### Export « rapport développeur »

`generer_rapport_developpeur(entry, occurrences)` (fonction pure, aucune
écriture) génère un Markdown prêt à partager (assistant IA, ticket) — contenu
déjà rédigé, jamais de secret. Servi par `GET /admin/bugs/{id}/report.md`
(texte brut) ; le bouton « Copier rapport développeur » le récupère et le
copie dans le presse-papiers côté client (`bug-report-copy.js`, aucune
donnée modifiée côté serveur).

## Événements de sécurité (Lot 5 — table `security_events`)

Distincte de `error_logs` : trace les tentatives *refusées* (pas des bugs) —
CSRF invalide, rôle insuffisant, rate-limit login/SAV, réseau non autorisé.
Alimentée par `record_security_event()` (`app/core/logging.py`), même contrat
best-effort que `persist_error` (session dédiée, ne lève jamais).

**Points instrumentés** (additif strict, comportement des chemins inchangé —
confirmé par la suite de tests existante) :
- `verify_csrf` / `verify_api_csrf` (`app/core/security.py`) → `csrf_invalid` ;
- `require_web_user` / `require_api_user` → `access_denied_role` (rôle
  insuffisant uniquement ; la simple redirection anonyme n'est **pas**
  journalisée — trop fréquente pour rester un signal utile) ;
- `login()` web + `mobile_login()` API → `login_rate_limited` ;
- `sav_submit()` (`app/web/routes/sav.py`, intranet uniquement) →
  `sav_rate_limited`, `sav_abuse_honeypot`, `sav_public_disabled` ;
- `PrivateNetworkMiddleware` (`app/core/middleware.py`, intranet uniquement,
  jamais monté côté public) → `private_network_denied`.

**Non instrumenté (dette assumée)** : « hôte non autorisé » aurait nécessité de
wrapper `TrustedHostMiddleware` (tiers, Starlette) — risque jugé disproportionné
pour un chemin de sécurité, reporté.

Page `/admin/security-events` (superadmin uniquement) : filtres type/gravité/
statut, détail rédigé, marquer traité/rouvrir, purge totale. Rétention
`APSYS_SECURITY_EVENT_RETENTION_DAYS` (180 j par défaut).

## Signalements utilisateurs (Lot 6 — table `user_bug_reports`)

Permet à **n'importe quel utilisateur connecté** (pas seulement superadmin) de
remonter un problème non technique sans message oral approximatif : ce qu'il
faisait / attendait / a obtenu, la page concernée, le `request_id` courant
(exposé aux templates via `current_request_id`, `app/core/templating.py::render()`).

Formulaire `GET/POST /report-bug` (`app/web/routes/user_bug_reports.py`) —
texte libre rédigé avant écriture (`signaler_bug()`, réutilise `redact()`).
Consultation/gestion sur `/admin/user-bug-reports` (superadmin uniquement) :
filtre par statut (`open`/`reviewed`), liaison manuelle vers une entrée
`error_logs` (`lier_signalement()` refuse une cible inexistante avant toute
écriture, `LinkedBugNotFoundError`), purge totale. Écritures via
`app/application/journaux/user_bug_reports.py` (zéro commit en présentation).

## Événements système (Lot 7 — réutilise `error_logs`, pas de nouvelle table)

`record_system_event(category, message, *, severity="error", metadata=None)`
(`app/core/logging.py`) journalise un **incident technique de fond** (pas une
exception HTTP, pas de requête) dans la **même table** `error_logs`, via le
même pipeline groupé que `persist_error` (`ErrorLogRepository.record_occurrence`) :
un incident qui se répète (ex. échec de synchronisation miroir chaque nuit) reste
**un seul bug groupé** avec un compteur d'occurrences, au lieu de spammer une
ligne par tentative. L'empreinte se base sur `category` seule (pas le message,
volontairement variable d'une tentative à l'autre) : `source="system"`,
`method="SYS"`, `path="/system/{category}"`. Même contrat best-effort que
`persist_error`/`record_security_event` : session dédiée, ne lève jamais.

`category` ∈ `CATEGORY_CHOICES` (ajout Lot 7 : `archive`, `system`, en plus de
`mirror`/`backup`/`migration` déjà présents depuis le Lot 1).

**Points instrumentés** :
- **échec de synchronisation miroir** (`MirrorSyncService.run`,
  `app/domain/mirror_sync.py`) → catégorie `mirror`, uniquement sur l'échec
  technique réel (`SQLAlchemyError`) — **pas** sur un simple défaut de
  configuration (base miroir non configurée/jeu de données invalide, déjà
  signalé par le message retourné à l'UI, pas un incident) ;
- **validation de schéma en échec au démarrage** (`app/main.py`, lifespan) →
  catégorie `migration`. Cas particulier : l'appli refuse de démarrer juste
  après (`raise` inchangé) ; l'écriture est tentée avant, best-effort — si
  `error_logs` existe déjà (cas fréquent : révision en retard plutôt que table
  manquante), l'incident reste visible ; sinon l'échec d'écriture est avalé
  silencieusement sans jamais empêcher le refus de démarrage.

**Non instrumenté (dette assumée)** : échec de **backup**. Le service
`apsys-backup` (`docker-compose.yml`) est un conteneur bash/MariaDB séparé
(`mariadb-dump` + `gzip` + copie offsite), sans accès réseau à l'application
Python et sans compte privilégié pour écrire dans `error_logs` — aucun hook
in-process possible sans donner à ce conteneur un accès applicatif
(surface de risque jugée disproportionnée pour ce lot). La catégorie `backup`
reste dans `CATEGORY_CHOICES` (déjà présente depuis le Lot 1) pour un usage
manuel/futur si un hook externe est un jour ajouté.

### Export JSON développeur

`generer_export_json(entry, occurrences)` (fonction pure, même esprit que
`generer_rapport_developpeur`) sérialise un bug + ses 20 dernières occurrences
en JSON — contenu déjà rédigé à la capture, aucun secret. Servi par
`GET /admin/bugs/{id}/report.json` (superadmin uniquement), bouton
« Export JSON » à côté de « Copier rapport développeur ».

### Liens GitHub — finalisation

`linked_github_issue`/`linked_github_pr` (Lot 4) sont maintenant affichés en
lecture seule au-dessus du formulaire d'édition : rendus en lien cliquable
quand la valeur est une URL complète (`http…`), sinon affichés tels quels
(raccourci `#123`, pas d'URL de dépôt configurée pour le reconstruire). Le
bouton « créer une issue GitHub » (nécessiterait un token API GitHub) reste
explicitement **hors périmètre** — dette documentée dès la spéc initiale.

## Suivi des lots

Voir le tableau d'avancement dans la fiche mission. Lots livrés :
- **Lot 1** (v2.67.0, migration `0016_error_logs_observability`) : gravité/catégorie/statut, fix compteur, workflow de résolution tracé.
- **Lot 2** (v2.68.0, migration `0017_error_log_occurrences`) : regroupement par empreinte + table d'occurrences + rétention par ancienneté.
- **Lot 3** (v2.69.0, pas de migration) : contexte enrichi (route, user, environnement/version/commit, user-agent, referer) + redaction renforcée de la query string et du corps de requête.
- **Lot 4** (v2.70.0, pas de migration) : interface admin complète (filtres/tri/compteurs), workflow de résolution (en cours/résolu/ignoré/doublon/rouvrir), export Markdown, purge sélective, badge dashboard.
- **Lot 5** (v2.71.0, migration `0018_security_events`) : événements de sécurité distincts des bugs, page `/admin/security-events`, instrumentation additive de 5 points de contrôle.
- **Lot 6** (v2.72.0, migration `0019_user_bug_reports`) : bouton « Signaler un bug » ouvert à tout utilisateur connecté, page `/admin/user-bug-reports` (superadmin), liaison manuelle vers un bug applicatif.
- **Lot 7** (v2.73.0, pas de migration) : événements système (`record_system_event`, réutilise `error_logs`) branchés sur l'échec de synchronisation miroir et la validation de schéma en échec ; export JSON développeur ; liens GitHub affichés en lecture seule. Backup = dette documentée (conteneur externe sans hook in-process). **Dernier lot de la mission.**
