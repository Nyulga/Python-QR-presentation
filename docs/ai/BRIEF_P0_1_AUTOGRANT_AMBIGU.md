# BRIEF — Lot P0-1 : blocage des auto-grants ambigus + alerte admin

- **Worktree** : `D:\p01-autogrant` — branche `fix/p0-1-autogrant-ambiguity` (base main `daab4e5`, v1.27.4).
- **Modèle conseillé** : Opus 4.8 · reasoning high.
- **Version cible** : **1.27.5** (bump `pyproject.toml` + `app/__init__.py` + `CHANGELOG.md` — 1.28.0 est réservée à la mission E1).
- **Livraison** : commit(s) sur la branche, **PAS de push** — note de livraison en fin de ce fichier, revue coordinateur avant intégration.

## 1. Contexte et décision PO (2026-07-22 — NE PAS RE-LITIGER)

Audit externe P0-1 : l'auto-grant portail (`grant_from_sync`) est additif par conception —
quand un nom de client normalisé est rattaché à PLUSIEURS entreprises actives, chaque produit
publié de ce client donne un droit à CHAQUE entreprise. Décision PO :

1. **Les droits historiques restent** — aucun retrait, aucune migration, aucun re-calcul de l'existant.
2. **On bloque uniquement les NOUVEAUX auto-grants ambigus** : au moment de la synchro, si le
   nom client normalisé est rattaché à **≥ 2 entreprises ACTIVES**, on ne pose AUCUN droit pour
   ce client (aucune des entreprises, aucun numéro de série de ce client dans ce run).
3. **Alerte interne** nécessitant une décision admin explicite : l'admin tranche ensuite via
   l'attribution MANUELLE existante (`grant()` — qui applique l'arbitrage A8 : unicité globale
   du couple type+série verrouillée FOR UPDATE).

Le cas nominal (client rattaché à exactement 1 entreprise) reste STRICTEMENT inchangé :
mêmes droits posés, même audit, même événement système de bilan.

## 2. Architecture imposée (garde-fou `tests/test_portal_architecture.py`)

Le paquet portail est PUR : `app/application/portal/auto_grant.py` n'importe RIEN de
l'intranet (pas de `record_system_event`, pas de `SessionLocal`). Le point d'émission des
événements système est la COMPOSITION intranet `app/application/settings/portal_auto_grant.py`
(elle émet déjà le bilan quand `summary.granted > 0`).

Découpage attendu :

### a) Service pur — `app/application/portal/auto_grant.py`
- Dans `grant_for_published` : après construction de `organizations_by_client`, un client dont
  l'entrée compte **≥ 2 organization_ids est AMBIGU** → skip complet (aucun `grant_from_sync`),
  collecte dans le bilan.
- Étendre `AutoGrantSummary` (dataclass frozen) : par ex.
  `ambiguous: dict[str, tuple[int, ...]]` (clé client normalisée → ids d'entreprises triés) +
  `ambiguous_serials_skipped: int` (nb de séries non posées à cause de l'ambiguïté). Nommage
  libre mais bilan EXPLOITABLE par la composition sans re-calcul.
- Audit portail : ajouter une constante d'événement dans `app/domain/portal/rules.py`
  (ex. `EVENT_ASSET_AUTO_GRANT_AMBIGUOUS = "asset_access.auto_grant_ambiguous"`) et un
  `self._audit.record(...)` **UNE fois par clé client ambiguë par run** (pas par série — ne pas
  inonder l'audit), metadata : ids d'entreprises, nb de séries sautées, `sync_reference`.
  ⚠️ Séries TOUJOURS masquées (`mask_serial`) si tu en mets dans les metadata ; le nom client
  normalisé peut figurer tel quel (donnée interne, comme dans les mappings).

### b) Composition intranet — `app/application/settings/portal_auto_grant.py`
- Si `summary.ambiguous` non vide → `record_system_event` **severity `warning`**, message
  explicite (« Rattachement portail : N client(s) ambigu(s) (rattachés à ≥ 2 entreprises),
  M droit(s) NON posé(s) — décision admin requise : attribuer manuellement via le portail
  admin ou détacher le rattachement en trop »), metadata = détail par client
  (clé → entreprises, nb séries).
- **Catégorie** : ajouter `"portal"` à `CATEGORY_CHOICES`
  (`app/domain/repositories/error_log.py:76` — tuple code-only, colonne String : ZÉRO
  migration ; vérifier le filtre UI `app/web/routes/logs.py` qui consomme la tuple, il suit tout seul).
- **Regroupement** : `record_system_event` (`app/core/logging.py:571`) calcule l'empreinte sur
  la catégorie SEULE → toutes les alertes d'ambiguïté se regrouperaient en 1 seul bug même pour
  des clients différents. Étendre la signature avec un paramètre optionnel rétro-compatible
  (ex. `dedup_key: str | None = None`, injecté dans `app_frame` du `compute_fingerprint`) et
  l'utiliser ici avec la clé client → **1 groupe de bug PAR client ambigu**, occurrences
  incrémentées à chaque run de synchro tant que non résolu. Défaut `None` = comportement
  actuel inchangé (mirror/backup/etc. ne bougent pas — tests de non-régression exigés).
- L'admin « décide » via le mini-Sentry existant (statuts open/in-progress/resolved) + pose
  manuelle du droit ou détachement du rattachement en trop. AUCUNE nouvelle UI dans ce lot.

### c) Documentation — `docs/PORTAL_CLIENT_OPERATIONS.md`
- Nouvelle sous-section : comportement en cas d'ambiguïté (blocage + alerte), procédure de
  résolution admin (3 issues possibles : attribuer manuellement à la bonne entreprise ;
  détacher le rattachement en trop puis laisser la synchro suivante poser ; ou assumer les
  2 rattachements et poser manuellement des deux côtés — impossible pour le MÊME numéro de
  série, A8 l'interdit, mais possible série par série).

## 3. Invariants (peine de rejet en revue)

- Aucun droit existant modifié/supprimé ; `grant_from_sync` lui-même INCHANGÉ (jamais de
  réactivation d'un droit révoqué — déjà le cas).
- Client à 1 entreprise : comportement bit-à-bit identique (droits, audit, bilan, événement).
- Zéro migration Alembic. Zéro nouvelle dépendance. Zéro nouvelle UI.
- `record_system_event` avec `dedup_key=None` : empreinte STRICTEMENT identique à avant
  (test de non-régression explicite).
- Idempotence : le même run rejoué → mêmes alertes regroupées (occurrence++), pas de spam de
  nouveaux groupes.
- Pas de secret/PII dans messages ni metadata (les redactors existants s'appliquent déjà).

## 4. Tests exigés

- `tests/test_portal_auto_grant*.py` (unit, service pur) : client ambigu (2 entreprises) → 0
  grant + bilan `ambiguous` correct + audit 1×/client ; client mono-entreprise inchangé ;
  mélange des deux dans un même run ; rattachement inactif/entreprise inactive ne comptent PAS
  dans l'ambiguïté (seuls les mappings ACTIFS comptent — `list_active_normalized`) ; dédup
  série intra-run toujours OK.
- Composition : événement `portal`/`warning` émis si ambiguïté, PAS émis sinon ; regroupement
  par client (2 clients ambigus → 2 groupes ; 2 runs même client → 1 groupe, 2 occurrences).
- Non-régression `record_system_event` sans `dedup_key` (empreinte inchangée).
- Intégration : étendre `tests/test_portal_auto_grant_integration.py` (parcours réel : synchro
  avec client ambigu → aucun droit posé en base, événement visible dans `/admin/bugs`).
- **Preuve chiffrée obligatoire** : suites ciblées détaillées + `uv run pytest` COMPLET
  (~1 h 15, le lancer EN AVANT-PLAN et attendre le résultat réel — ne jamais conclure sans),
  `ruff check app scripts tests`, `python -m compileall`.

## 5. Règles opérationnelles

- Tu ne touches à RIEN hors de ce worktree. Jamais de `git switch` dans `D:\New project`.
- **Docker : ne JAMAIS `docker stop`/`rm` par filtre ou motif global** — le démon est partagé
  entre sessions ; Ryuk (testcontainers) nettoie seul. Tu ne stoppes que des conteneurs que TU
  as créés, par id exact.
- Machine réservée : préviens dans ta note si une autre charge lourde tournait pendant tes runs.
- Écarts au brief : PERMIS s'ils sont documentés (section « Écarts » de ta note de livraison)
  avec justification — jamais silencieux.

## 6. Note de livraison (à remplir par l'exécuteur en fin de lot)

_(commit hash, fichiers touchés, résultats de tests chiffrés, écarts, points d'attention revue)_
