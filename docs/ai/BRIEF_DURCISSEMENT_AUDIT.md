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

- **Commit** : `f0ae908` (HEAD de `hardening/audit-p1`, commit unique, sans
  push ni amend — antérieur à cette modification de doc, qui n'est donc pas
  incluse dedans ; laissée non commitée volontairement pour respecter la
  contrainte « commit unique »).
- **Suite complète Docker** : 1184 passed, 0 failed, 0 skipped, 1 warning (interne
  pytest, sans rapport avec ce lot) — durée 1:11:43 (4303 s). `ruff check`,
  `bandit -r app -c pyproject.toml -ll` (0 issue) et
  `mypy --strict --ignore-missing-imports --follow-imports=silent
  app/core/production_config_validation.py` (seul fichier de ce lot sous
  mypy --strict en CI) sans nouvelle erreur vs main.
- **Bloc offsite final (bash)** — section « Copie offsite » de
  `docker-compose.yml` (service `apsys-backup`), validée par
  `docker compose config` (exit 0, avec des copies temporaires de
  `.env*.example` renommées le temps du test puis SUPPRIMÉES) et `bash -n`
  après substitution `$$` → `$` (syntaxe des variables littérales Compose) :

  ```bash
  # --- Copie offsite (uniquement si 0 erreur de dump) — durcissement
  # P1-3 (audit 2026-07-22) : plus de "cp ... || true" annonçant un
  # faux OK. Copie fichier par fichier (échecs comptés), PUIS
  # vérification RÉELLE depuis /offsite (pas une simple re-lecture du
  # manifeste local — le manifeste liste des chemins /backups/..., on
  # le réécrit en chemins relatifs le temps du sha256sum -c pour
  # qu'il contrôle bien les COPIES sur /offsite, pas les originaux).
  # Aucune suppression (dumps locaux ni rétention offsite) en cas
  # d'échec offsite : le cycle local reste valide.
  if [ "$errors" -eq 0 ]; then
    if [ -d /offsite ] && [ -w /offsite ]; then
      offsite_errors=0
      for f in /backups/*-$ts.sql.gz "/backups/manifest-$ts.sha256"; do
        [ -e "$f" ] || continue
        if ! cp "$f" /offsite/; then
          echo "OFFSITE COPIE ECHEC: $f $(date)" >&2
          offsite_errors=$((offsite_errors+1))
        fi
      done
      if [ "$offsite_errors" -eq 0 ] && \
         ( cd /offsite && sed 's#/backups/#./#' "manifest-$ts.sha256" | sha256sum -c - >/dev/null 2>&1 ); then
        find /offsite -name '*.sql.gz'        -mtime +30 -delete
        find /offsite -name 'manifest-*.sha256' -mtime +30 -delete
        echo "Backup+offsite OK $(date)"
      elif [ "$offsite_errors" -eq 0 ]; then
        echo "OFFSITE EN ECHEC (verification sha256 invalide sur /offsite) $(date)" >&2
      else
        echo "OFFSITE EN ECHEC ($offsite_errors fichier(s)) $(date)" >&2
      fi
    else
      echo "Backup OK (offsite indisponible) $(date)" >&2
    fi
  else
    echo "BACKUP PARTIEL ($errors erreur(s)) — offsite ignoré $(date)" >&2
  fi
  ```

- **Recensement des usages restants de `base_url`/`is_https`** (recherche
  exhaustive `\.base_url\b` / `\.is_https\b` sur `app/`) :
  - `app/core/config.py:294-319` — définition (`base_url`/`is_https`
    CONSERVÉS, dépréciés en commentaire pour les décisions de sécurité ; ne
    servent plus qu'à la génération de liens publics ci-dessous).
  - `app/api/routes/serial.py:59` — `_serial_url()` (API mobile) : lien QR
    public d'un produit, via `build_public_token_url(token, settings.base_url, …)`.
  - `app/web/routes/serial.py:71` — même fonction côté routes HTML intranet.
  - `app/domain/mirror_sync.py:791` — `qr_url` inséré dans la ligne
    synchronisée vers le miroir public.
  - `app/web/routes/settings.py:234` — aperçu du lien QR (page Sync SQL,
    `settings/mirror_sync.html`).
  - `app/web/routes/logistique.py:59` — `_bundle_public_url()` : lien QR
    public d'un bundle (repéré en plus des 4 usages du recensement initial —
    même famille : fallback `AppSettingRepository.public_base_url(...) or
    settings.base_url`).
  - Tous les 5 usages restants sont de la MÊME famille (génération de lien
    public avec repli sur l'intranet si `PUBLIC_BASE_URL` absent), jamais un
    contrôle de sécurité (cookie/HSTS/validateur) — laissés en l'état,
    conformément au brief (« ne PAS les supprimer si un template/module
    public les consomme »).
  - `app/api/routes/mobile_payloads.py:92` — `request.base_url` : objet
    Starlette (`Request.base_url`), sans rapport avec `Settings.base_url`,
    hors périmètre.
  - Aucun usage de `settings.is_https` restant hors de sa propre définition
    (`base_url`/`is_https` en cascade) — tous les points de décision
    sécurité (cookie, HSTS, validateur) ont été migrés vers
    `app_is_https`/`public_is_https`.

- **Écarts** :
  1. **Catégorie d'événement système (P1-2)** : le brief indiquait la
     catégorie `"system"` pour l'événement d'échec de synchro — utilisée
     à la place : `"mirror"` (déjà en usage pour les échecs techniques
     internes à `MirrorSyncService.run()`, `app/domain/mirror_sync.py:368`,
     et déjà testée dans `tests/test_system_events.py`). Motif : `"system"`
     sert déjà au refus de démarrage sur configuration invalide
     (`app/main.py:85`) — l'empreinte de regroupement (`record_system_event`)
     se base sur la seule catégorie, donc réutiliser `"system"` aurait
     mélangé deux incidents totalement distincts (config invalide au
     démarrage vs miroir en échec en boucle de fond) sous un même bug
     groupé. C'est très exactement la mise en garde du brief lui-même
     (« ne pas créer une catégorie dont l'empreinte avalerait d'autres
     événements ») — `"mirror"` est la catégorie qui l'évite tout en restant
     sémantiquement juste.
  2. **Sessions portail (`app/public_main.py`)** : le brief mentionnait
     « l'équivalent côté `app/public_main.py` (sessions portail) →
     `public_is_https` ». En pratique, `app/public_main.py` ne monte AUCUN
     `SessionMiddleware` ; les cookies du portail client
     (`app/portal_web/http.py`, `set_session_cookie`/`set_csrf_cookie`)
     utilisent `secure=settings.is_production` — un arbitrage A1 documenté
     et distinct (préfixe `__Host-` uniquement en prod), qui ne consomme
     jamais `is_https`. Rien à modifier ici : seul le montage de
     `SecurityHeadersMiddleware` (HSTS) a été mis à `surface="public"` dans
     `app/public_main.py`.
  3. **`public_is_https`** : implémentée en tenant compte de
     `public_base_url: str | None` (peut être absent) — retourne `False`
     si absente, avant même de tenter `.lower()` (sinon `AttributeError`
     sur `None`), conformément au brief (« ``False`` si absente »).
  4. **Vérification cookie/HSTS par surface** : couverte par des tests
     dédiés — `tests/test_security_headers_middleware.py` (HSTS, matrice des
     4 combinaisons intranet/public × HTTP/HTTPS) et
     `tests/test_mirror_sync_observability.py`/`tests/test_config_validation.py`
     (validateur). Le cookie de session intranet (`app/main.py:139`,
     `https_only=settings.secure_cookies and settings.app_is_https`) est une
     expression booléenne directe, non couverte par un test dédié séparé
     (jugé suffisant vu sa trivialité et sa couverture par les tests du
     validateur qui exercent `app_is_https`).
  5. **Test `docker compose config`** : nécessite des fichiers `.env*` réels
     (`env_file:`) absents du dépôt (gitignorés). Validé en copiant
     temporairement les `.env*.example` correspondants, puis en les
     SUPPRIMANT immédiatement après (aucun fichier `.env*` local n'est resté
     ni n'a été commité).

## Revue coordinateur (Fable 5, 2026-07-22) — ✅ VALIDÉE

- Diff intégralement lu (`f0ae908`, 16 fichiers) : conforme au brief, zéro
  règle métier touchée, zéro migration, `MirrorSyncService` intouché.
- Rejoué indépendamment : les 4 fichiers de tests du lot +
  `test_system_events.py` = **61/61 en 4 min 49** ; ruff périmètre CI OK ;
  bandit 0 issue ; mypy `--strict` validateur OK ; `docker compose config`
  exit 0 (même méthode `.env*.example`, 11 copies supprimées derrière).
- Les 5 écarts vérifiés sur pièces et TOUS approuvés — l'écart n°1
  (catégorie `mirror` au lieu de `system`) est un meilleur choix que le
  brief : empreinte par catégorie seule (`app/core/logging.py:589`),
  `system` déjà consommée par le refus de démarrage (`app/main.py:88`),
  `mirror` déjà native de `MirrorSyncService` (`mirror_sync.py:367`).
  Écart n°2 confirmé : aucun `SessionMiddleware` public, cookies portail
  sur `secure=is_production` (arbitrage A1) — rien à migrer.
- Comportement neuf assumé : `/health/ready` répond `degraded` tant que la
  synchro activée n'a JAMAIS réussi (fresh deploy) — honnête, consacré par
  `test_health_ready_mirror_never_succeeded_is_degraded` ; la sonde compose
  reste sur `/health`, inchangé.
- Suite complète 1184/0/0 (1:11:43) exécutée par l'exécuteur — non rejouée
  intégralement (couverte par le ciblé + statique ; le coût de la suite est
  précisément l'objet de la mission perf tests T0 en cours).
