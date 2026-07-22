# BRIEF — Mini-lot durcissement post-audit (P1-1 · P1-2 · P1-3)

> Lot unique, exécuteur **Sonnet 5 · medium**, branche `hardening/audit-p1`
> (worktree `D:\hardening-audit`, base = main `c16b7c3` v1.27.1), **bump
> 1.27.4** (patch — voir note versions). Émis par le coordinateur (Fable 5)
> le 2026-07-22 après analyse d'un audit externe : 3 constats confirmés
> preuves à l'appui, aucun ne change une règle métier.

## Note versions / calendrier

Deux lots livrent avant celui-ci : fix UI portail (1.27.2, branche
`fix/portail-ui-desktop`) et hotfix backup permissions+watchdog (sera
renuméroté 1.27.3 au merge). D'où **1.27.4** ici. Les conflits de
CHANGELOG/version au merge sont l'affaire du coordinateur — toi tu bumpes
1.27.4 (pyproject + `app/__init__.py` + CHANGELOG) et c'est tout.

## Livrable 1 — P1-1 : HTTPS par surface (intranet vs public)

**Constat confirmé** : `Settings.base_url` = `public_base_url or
app_base_url` et `is_https` s'appuie dessus (`app/core/config.py:294-299`).
Avec `APSYS_APP_BASE_URL=http://…` (intranet) + `APSYS_PUBLIC_BASE_URL=
https://…`, `is_https` vaut True partout : le validateur de prod
(`app/core/production_config_validation.py:89`) accepte un intranet HTTP, le
cookie de session intranet passe `https_only=True` (`app/main.py:136`) sur
une surface HTTP, et HSTS (`app/core/middleware.py:95`) s'applique à la
mauvaise surface.

**À faire :**

1. `app/core/config.py` : ajouter les propriétés **`app_is_https`** (sur
   `app_base_url`) et **`public_is_https`** (sur `public_base_url`, `False`
   si absente). Conserver `base_url`/`is_https` s'ils ont d'autres usages
   légitimes (les recenser) ; sinon les déprécier en commentaire — ne PAS les
   supprimer si un template/module public les consomme.
2. `production_config_validation.py` : le check HTTPS (:89) devient PAR
   SURFACE — le paramètre `surface` existe déjà (`check(settings, *,
   surface=…)`, :37) : surface `intranet` → `app_is_https` ; surface
   `public` → `public_is_https` (et si `public_base_url` est absente sur la
   surface publique en prod, erreur explicite). Messages d'erreur qui nomment
   la variable exacte à corriger.
3. Cookies/HSTS par surface : `app/main.py:136` → `app_is_https` ;
   l'équivalent côté `app/public_main.py` (sessions portail) →
   `public_is_https` ; le middleware HSTS reçoit l'info de SA surface
   (paramètre à la construction, pas de global).

**Tests** (unitaires, sans MariaDB) — matrice complète :
intranet HTTPS/public HTTPS · intranet HTTP/public HTTPS (le cas du
constat : le validateur INTRANET doit désormais refuser) · intranet
HTTPS/public HTTP (le validateur PUBLIC refuse) · `public_base_url` absente
(intranet seul OK ; surface publique en prod → erreur) · vérification que
cookie/HSTS suivent chacun leur surface.

## Livrable 2 — P1-2 : observabilité de la synchro miroir

**Constat confirmé (partiellement — la boucle in-process reste, décision
coordinateur : un seul NAS, pas de service séparé)** :
`_run_mirror_sync_once` avale tout (`app/main.py:198-200`) et ne journalise
que `exc.__class__.__name__` ; l'échec n'est persisté nulle part ; `/health`
(`app/main.py:215-228`) ne regarde que la base principale → miroir périmé
invisible.

**À faire :**

1. **Persister l'échec** : dans le `except`, après rollback, écrire le
   résultat via le repo existant (`app/domain/repositories/
   app_setting_mirror_sync.py` — `set_mirror_sync_result`, étendre si
   besoin) avec statut `error`, classe + message EXPURGÉ de l'exception
   (jamais de DSN/mot de passe/host : passer le message dans une fonction de
   rédaction simple), horodatage. Conserver aussi `last_success_at` (posé au
   succès) pour calculer la fraîcheur. Écriture best-effort dans une SESSION
   NEUVE (la session courante vient d'échouer) — un échec de la persistance
   ne doit pas faire tomber la boucle.
2. **Journal exploitable** : `logger.warning` → `logger.exception` (trace
   complète dans les logs conteneur) + `record_system_event`
   (`app/core/logging.py:571`) catégorie `system`, sévérité warning,
   métadonnées {classe, message expurgé, durée} — ⚠️ leçon mission
   rattachement : attention au fingerprint de regroupement, ne pas créer une
   catégorie dont l'empreinte avalerait d'autres événements.
3. **Readiness** : nouvel endpoint intranet **`/health/ready`**
   (`include_in_schema=False`) : base principale joignable ET dernière
   synchro miroir réussie plus récente que `2 × APSYS_MIRROR_SYNC_INTERVAL_
   HOURS` (si le miroir est configuré ; sinon la readiness l'ignore). Miroir
   périmé → 503 `{"status": "degraded", "mirror": "stale", …}` avec l'âge.
   `/health` existant INCHANGÉ (c'est lui que Docker/compose sonde —
   healthcheck intact).

**Tests** : échec de synchro → résultat `error` persisté + événement système
émis + message sans secret (test avec un DSN dans le message d'origine) ;
succès → `last_success_at` posé ; `/health/ready` OK / dégradé (fraîcheur
simulée) / miroir non configuré ; `/health` inchangé.

## Livrable 3 — P1-3 : copie offsite vérifiée (jamais de faux « OK »)

**Constat confirmé** : `docker-compose.yml:409-410` — `cp … || true` sur les
dumps et le manifeste, puis « Backup+offsite OK » inconditionnel (:413). Une
copie échouée (disque plein, droit retiré…) est annoncée réussie.

**À faire** (bloc offsite UNIQUEMENT, :406-419) :

1. Supprimer les `|| true` des deux `cp` ; copier fichier par fichier en
   comptant les échecs.
2. Après copie, **vérifier depuis /offsite** : `cd /offsite && sha256sum -c
   manifest-$ts.sha256` (le manifeste liste les dumps de la session) ; toute
   divergence/absence = échec.
3. `Backup+offsite OK` SEULEMENT si toutes les copies + la vérification
   passent ; sinon message d'erreur explicite sur stderr (`OFFSITE EN ÉCHEC
   (n fichier(s)) …`) — le cycle local reste valide (les dumps /backups sont
   déjà faits), on ne supprime RIEN en cas d'échec offsite.
4. Conserver les comportements existants : `/offsite` absent/non inscriptible
   → « Backup OK (offsite indisponible) » sur stderr (inchangé) ; rétentions
   7 j / 30 j inchangées ; `set -u`-safe (le script tourne sous `bash -c`).

**⚠️ Coordination** : un hotfix backup (branche `claude/cool-wilbur-42f1ed`)
touche le MÊME service compose (cap_add DAC_OVERRIDE + sonde fail-fast) et
`app/main.py` (watchdog). Il mergera AVANT toi ou en parallèle : ne modifie
QUE le bloc « Copie offsite » du compose, rien d'autre dans ce service — le
coordinateur arbitrera les conflits au merge. Si au moment où tu démarres
`git log origin/main` montre ce hotfix mergé : rebase/repars de main à jour.

**Validation** : pas de test auto pour le compose — `docker compose config`
doit passer, et colle dans ta section livraison le bloc bash final pour
revue. La preuve réelle sera faite sur NAS par le PO au déploiement.

## Interdits / pièges

- AUCUN changement de règle métier, de route existante, de schéma (zéro
  migration), de contrat mobile.
- `MirrorSyncService` lui-même INTOUCHÉ — seule l'orchestration
  (`_run_mirror_sync_once`) et sa persistance bougent.
- Pas de nouveau `.env` obligatoire : le seuil de fraîcheur dérive de
  l'intervalle existant. (Une env optionnelle de seuil est tolérée si
  documentée dans `.env.example` avec défaut sain.)
- Aucun secret/DSN dans logs, événements système, réponses HTTP.
- `uv sync --extra dev` (JAMAIS `uv sync` seul) ; suite complète AVEC Docker
  0 échec / 0 skip ; ruff + bandit + mypy sans nouvelle erreur vs main.
- Commit unique sans push, pas d'amend ; tout écart au brief → section
  livraison.
- **Hygiène Docker (incident lot précédent)** : ne JAMAIS `docker stop`/`rm`
  par filtre global ou pattern (« tout sauf X ») — d'autres sessions
  partagent le démon. Les conteneurs de test sont nettoyés automatiquement
  par Ryuk (testcontainers) ; ne toucher qu'aux conteneurs dont tu as
  l'identifiant exact parce que TU les as créés.

## Livraison (à remplir par l'exécuteur)

- Commit : _(à renseigner)_
- Suite complète Docker : _(x/0/0, durée)_
- Bloc offsite final (bash) : _(coller ici)_
- Recensement des usages restants de `base_url`/`is_https` : _(liste)_
- Écarts : _(le cas échéant)_
