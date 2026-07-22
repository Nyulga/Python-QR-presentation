# STATUS — Mission rattachement automatique portail ↔ fiches client

Suivi vivant de la mission (fiche : `missions/MISSION_PORTAIL_RATTACHEMENT_CLIENTS.md`).
Chaque exécuteur met à jour SA section à la livraison de son lot ; le
coordinateur (Fable 5) consigne les revues.

## Règles de mission (rappel exécuteurs)

1. Un seul exécuteur à la fois dans ce worktree (`D:\feat-portail-clients`).
2. Environnement : `uv sync --extra dev` (JAMAIS `uv sync` seul — désinstalle
   pytest/ruff).
3. Bump à chaque lot : `pyproject.toml` + `app/__init__.py` + `CHANGELOG.md`.
4. Committer son lot (jamais d'amend, jamais de push — push = coordinateur
   après revue). Ne marquer « livré » qu'avec la suite complète AVEC Docker
   confirmée 0 échec / 0 skip.
5. Écritures en couche application ; domaine pur ; aucune donnée sensible dans
   les logs/audit portail (spec §6.1).

## État des lots

| Lot | Exécuteur | Statut | Commit | Suite complète |
|---|---|---|---|---|
| 1 — migration 0002 + auto-grant post-synchro | Opus 4.8 · high | **✅ VALIDÉ en revue (2026-07-22)** | `4e3207a` (v1.24.0) | ✅ 1090 / 0 échec / 0 skip (1 h 05, Docker) |
| 2 — écran rattachement intranet | Sonnet 5 · medium | **✅ VALIDÉ en revue (2026-07-22)** | `1277f87` (v1.25.0) | ✅ 1096 / 0 échec / 0 skip (54 min, Docker) |
| 3 — publication BL au miroir (migration mirror + sync + liste blanche) | Opus 4.8 · high | **✅ VALIDÉ en revue (2026-07-22)** | `bd02248` (v1.26.0) | ✅ 1119 / 0 échec / 0 skip (1 h 08, Docker) |
| 4 — espace client : listes Produits/BL, tri/filtre, impression | Sonnet 5 · medium | **À LANCER — brief émis** | — | — |
| 5 — recette + doc ops | Sonnet 5 · medium | en attente Lot 4 | — | — |

## Livraison Lot 1 (Opus 4.8 · high)

**Bump 1.24.0** (pyproject + `app/__init__.py` + CHANGELOG + `uv.lock`).

Livrables conformes au brief :
- Migration portail **0002** `portal_organization_clients` (UNIQUE
  `(organization_id, client_name_normalized)`, FK CASCADE, downgrade propre).
  **Hors `REQUIRED_PORTAL_TABLES`** (préférence du brief) : table lue par le seul
  intranet, exigence public retirée + commentaire expliquant l'angle mort
  `information_schema` de la leçon 2026-07-21.
- Domaine : entité `PortalOrganizationClient`, port
  `PortalOrganizationClientRepositoryPort` (list / add / deactivate +
  `list_active_normalized`, JOIN de statut d'entreprise), méthode de port
  `grant_from_sync`.
- Repos SQL : `SqlPortalOrganizationClientRepository` + `grant_from_sync`
  (additif : jamais de réactivation d'un révoqué, aucun contrôle A8 ; verrou +
  contrainte UNIQUE comme filet, `IntegrityError` → `None`).
- Application : `PortalAutoGrantService` **pur** (normaliseur client INJECTÉ —
  garde-fou d'architecture respecté), audit `asset_access.auto_granted` (série
  masquée), idempotent, `AutoGrantSummary` (décompte par entreprise).
- Câblage intranet `app/application/settings/portal_auto_grant.py` branché aux
  **deux** déclencheurs existants (boucle de fond `main.py` + bouton
  « synchroniser maintenant ») : best-effort, no-op si portail non configuré /
  synchro échouée / mappage vide ; `record_system_event` (`system` / info) avec
  le décompte par run.
- Miroir : `MirrorSyncService.run` expose `published_products` (série + client
  RÉELS, pas la valeur d'affichage masquée) — seul point d'accroche, logique de
  publication INCHANGÉE.

Réutilisation du générateur d'`portal_asset_id` opaque existant et de
`source_sync_reference` (provenance « synchro » vs `source_asset_reference`
« manuel » — prêt pour la colonne provenance du Lot 2).

Tests : unitaires service sur fakes (normalisation `'KAISER '`, multi-noms,
multi-org, org / mappage inactifs, idempotence, gardes du câblage) ; intégration
MariaDB (parcours → grants, idempotence, révocation respectée, ré-expédition
additive, multi-tenant, audit série masquée) ; repo (roundtrip mappage +
réactivation `ON DUPLICATE KEY` + JOIN statut, `grant_from_sync` sémantique) ;
concurrence réelle (2+ synchros même clé → 1 seule ligne) ; migration 0002
(head, table créée / supprimée, hors required).

**Écart signalé** : un vrai bug SQL a été attrapé par l'intégration —
`list_active_normalized` réutilisait le `SELECT` non qualifié, rendant `id`
ambigu au JOIN (`ERROR 1052`) ; corrigé en qualifiant les colonnes (`poc.*`).
Aucun autre écart. Suite complète AVEC Docker : **1090 / 0 / 0** en 1 h 05.

## Livraison Lot 2 (Sonnet 5 · medium)

**Bump 1.25.0** (pyproject + `app/__init__.py` + CHANGELOG + `uv.lock` via
`uv sync --extra dev`).

Livrables conformes au brief (tous les ancrages de la revue Lot 1 étaient
exacts — aucune migration nécessaire, port/repo/entité 100% prêts) :
- Service `PortalOrganizationClientService`
  (`app/application/portal/organization_clients.py`) : `attach`/`detach`/
  `list_for_organization`, normaliseur client INJECTÉ (`ClientRepository.normalize`,
  composé dans `portal_admin.py`, jamais importé côté `app/application/portal/*`).
- Erreur domaine `ClientMappingNotFoundError`
  (`app/domain/portal/errors.py`) ; constantes d'audit
  `EVENT_CLIENT_MAPPING_ADDED` / `EVENT_CLIENT_MAPPING_REMOVED` (`rules.py`).
- Routes `POST /admin/portal/organizations/{id}/clients` (rattacher, sélection
  fermée dans le registre `clients` ACTIF via `ClientRepository(db).by_name`) et
  `POST /admin/portal/clients/{mapping_id}/deactivate` (retrait, appartenance
  organisation vérifiée par le repository — même garde que la révocation d'asset).
- Template `admin/portal_organization_detail.html` : bloc « Fiches client
  rattachées » (liste + formulaire d'ajout par `<select>` + retrait) ; colonne
  « Provenance » (badge Manuel/Synchro, dérivé de `source_sync_reference` déjà
  posé par le Lot 1) sur le tableau des produits/bundles attribués ; rappel +
  lien vers `/settings/mirror-sync` (déclencheur EXISTANT, aucun nouveau créé).
- Tests HTTP bout-en-bout ajoutés à `tests/test_portal_admin.py` (rattachement
  réussi, fiche inconnue refusée, réajout idempotent réactive, retrait d'une
  AUTRE entreprise refusé, RBAC opérateur refusé, provenance manuel vs synchro
  affichée) + purge de `portal_organization_clients` ajoutée à la fixture de
  nettoyage inter-tests.

Tests : `ruff check app scripts tests` propre ; `bandit -r app scripts -c
pyproject.toml -ll` 0 issue (identique CI) ; `mypy` zéro erreur attribuée aux
4 fichiers touchés (le reste = baseline pré-existante hors périmètre, notée à
la revue Lot 1) ; `test_portal_architecture.py` 4/4 ; `test_portal_auto_grant.py`
10/10 (non-régression Lot 1) ; `test_portal_admin.py` (Docker/MariaDB réel)
26/26 (6 nouveaux + non-régression Lot 5). **Suite complète AVEC Docker :
1096 / 0 échec / 0 skip en 54 min.**

**Écart signalé** : aucun. Pas de vérification manuelle en navigateur (rendu
HTML relu, pas cliqué en conditions réelles) — jugé suffisant vu la couverture
des tests HTTP bout-en-bout du Lot 2.

## Livraison Lot 3 (Opus 4.8 · high)

**Bump 1.26.0** (pyproject + `app/__init__.py` + CHANGELOG + `uv.lock`).

Livrables conformes au brief :
- **Migration miroir `0004_mirror_delivery_notes`** : `mirror_public_delivery_notes`
  (en-tête : id + n° BL + `payload_json`) et `mirror_public_delivery_note_lines`
  (une ligne par produit : `normalized_serial` — clé de jointure multi-tenant
  avec `portal_asset_access`, jamais affichée — + `bundle_serial` + `payload_json`).
  `IF NOT EXISTS`, downgrade propre (les 2 tables sont INTRODUITES par 0004 :
  leur DROP réverse la migration ; la baseline 0001 reste, elle, non réversible).
  Les 2 tables SONT ajoutées à `REQUIRED_MIRROR_TABLES` (le compte public a
  `GRANT SELECT` au niveau base miroir — pas d'angle mort `information_schema`,
  contrairement à la table portail 0002).
- **Liste blanche BL** : `MirrorSyncService.PUBLIC_DELIVERY_NOTE_FIELDS` (en-tête
  n° commande / date / compteurs ; ligne produit / sous-ensemble / référence /
  désignation) + `clean_public_delivery_note_fields` (OPT-IN strict : aucune clé
  forcée) + colonnes logistiques dynamiques par id de champ
  (`delivery_note_custom_field_ids`, offre = `logistique_displayed_custom_fields`).
  Réglage dans l'écran « Sync SQL » existant, même UX cases à cocher, **défaut =
  rien de coché**.
- **Extension synchro** : `_sync_public_delivery_notes` (DELETE+INSERT). Publie
  TOUS les bons selon la liste blanche ; **liste blanche vide → tables vidées +
  compteur 0**. `rows_json` jamais recopié brut (extraction colonne par colonne) ;
  `created_by_username` jamais publié. Le **label de bundle (= n° commande) n'est
  PAS publié** dans le BL — son exposition reste gouvernée par la fiche bundle
  (`bundle_show_order_number`), pour ne pas contourner ce réglage.
- **Lecture multi-tenant** (`app/domain/public_mirror.py`) :
  `read_public_delivery_notes_for_serials` (bons avec ≥1 ligne accessible,
  `GROUP BY n.id`) et `read_public_delivery_note_detail` (lignes accessibles
  seules + bundles dont ≥1 produit accessible ; `None` générique pour un bon
  inaccessible OU inexistant — anti-énumération). Les deux prennent l'ensemble
  des séries normalisées accessibles (fourni par le portail au Lot 4).

Tests : cleaner/parser purs (opt-in, ordre de sélection, JSON corrompu défensif) ;
synchro Docker (publication selon liste blanche, colonne non cochée ABSENTE
prouvée par requête, `created_by_username` jamais publié, colonne logistique
cochée vs non cochée, liste blanche vide = 0, idempotence) ; lecture multi-tenant
Docker (visible si ≥1 accessible, compteur des seules lignes accessibles, détail
filtré, bon 100 % inaccessible → None, bon absent → None, ensemble vide → None,
filtrage des bundles mixte bundle+solo) ; migration Docker (head 0004, refus →
upgrade → validation → downgrade 0004 seule, autres tables préservées) ;
non-régression recette C8 (schéma miroir attendu étendu aux 2 tables BL).

**Écart signalé** : un vrai bug attrapé par l'intégration Docker —
l'identifiant de révision `0004_mirror_public_delivery_notes` (33 car.) dépassait
`alembic_version.version_num VARCHAR(32)` (`DataError` à l'UPDATE de version) ;
corrigé en `0004_mirror_delivery_notes` (26 car.). Aucun autre écart. Nettoyage
de type inclus (widening `clean_custom_field_ids` → `Sequence[str | int]`,
supprime un mypy résiduel du dépôt sur `fiche_publique.py`). ruff / bandit
(Medium+High = 0) / mypy (fichiers touchés = 0) propres. **Suite complète AVEC
Docker : 1119 / 0 / 0** en 1 h 08.

## Revues coordinateur

### Revue Lot 3 — VALIDÉ (Fable 5, 2026-07-22)

Vérification empirique sur `bd02248` (v1.26.0) :
- Outils re-exécutés : `ruff check app scripts tests` propre ; bandit commande
  CI exacte (`-c pyproject.toml -ll`) : **0 Medium / 0 High** (le `nosec B608`
  de `public_mirror.py` est justifié : le fragment f-string ne contient que des
  noms de placeholders `:sN` générés, toutes les VALEURS passent en paramètres
  liés SQLAlchemy) ; mypy : **178 erreurs contre 179 en baseline** — le
  widening `clean_custom_field_ids` → `Sequence[str | int]` supprime bien une
  erreur résiduelle du dépôt et n'en ajoute aucune (les erreurs restantes sur
  `app_setting_public_sheet.py` / `settings.py` sont le motif mixin
  pré-existant, lignes hors périmètre du lot).
- Tests re-exécutés localement par le coordinateur :
  `test_mirror_sync_characterization.py` 17/17 en 2 s ; les 4 fichiers Docker
  du lot (`test_mirror_migrations.py`, `test_mirror_sync_run_integration.py`,
  `test_public_mirror_delivery_notes.py`, `test_recette_migration_c8.py`)
  **25/25 en 10 min 12 sur MariaDB réelle** — dont les preuves par requête :
  colonne non cochée ABSENTE (`SECRET-FAMILY`/`LEAK-ME` introuvables dans les
  payloads), `created_by_username` jamais recopié, liste blanche vide →
  COUNT(*) = 0 sur les 2 tables, idempotence DELETE+INSERT.
- Relecture code : clé de jointure **cohérente bout en bout** — la synchro
  écrit `normalized_serial` via `_serial_key` = `normalize_serial`
  (`app/core/security.py`), exactement la primitive utilisée par l'auto-grant
  et `portal_asset_access` ; extraction colonne par colonne du snapshot
  (`_parse_delivery_note_snapshot` défensif, jamais de recopie de `rows_json`) ;
  lecteurs multi-tenant avec paramètres liés, `GROUP BY` pour le « ≥1 ligne
  accessible », `None` générique indistinguable (bon absent = bon inaccessible
  = ensemble vide) ; offre de cases logistiques =
  `logistique_displayed_custom_fields` (colle aux données réelles du snapshot) ;
  écran « Sync SQL » sur le pattern existant, n° de BL affiché verrouillé
  (structurel) ; bump 1.26.0 × 3 fichiers + CHANGELOG avec la consigne NAS
  `mirror-migrate upgrade` (0004).

Réponses aux 4 points soulevés par l'exécuteur :
1. **Label de bundle non publié dans le BL : BON ARBITRAGE.** Vérifié dans
   `_sync_public_bundles` : l'exposition du n° de commande du bundle est
   gouvernée par `bundle_show_order_number` — le publier dans le payload BL
   aurait contourné ce réglage. Nuance sans ambiguïté : le n° de commande du
   BON lui-même reste une case cochable distincte (`order_number` d'en-tête),
   décision explicite et séparée du superadmin.
2. **Id de révision raccourci (33 → 26 car. ≤ VARCHAR(32)) : correct** —
   exactement le rôle des tests d'intégration sur base réelle ; la limite est
   consignée dans le docstring de la migration pour les suivantes.
3. **Non-régression `test_recette_migration_c8` étendue aux 2 tables BL :
   conforme** — le schéma attendu en dur reste exhaustif, la chaîne miroir
   0001→0004 est rejouée depuis une base vierge.
4. **Widening `clean_custom_field_ids` : accepté** — prouvé par le décompte
   mypy (179 → 178), sans changement de comportement (les tests de
   caractérisation passent).

**Poussé sur `origin/feat/portail-rattachement-clients`. Lot 4 : brief émis.**

### Revue Lot 2 — VALIDÉ (Fable 5, 2026-07-22)

Vérification empirique sur `1277f87` (v1.25.0) :
- Outils re-exécutés : `ruff check app scripts tests` propre ; bandit commande
  CI exacte (`-c pyproject.toml -ll`) exit 0 ; mypy zéro erreur sur les
  fichiers du lot (baseline inchangée).
- Tests re-exécutés localement : `test_portal_auto_grant.py` +
  `test_portal_architecture.py` 14/14 (non-régression Lot 1) ;
  `tests/test_portal_admin.py` **26/26 en 3 min 12 sur MariaDB réelle
  (Docker)** — les 6 nouveaux tests HTTP bout-en-bout passent chez le
  coordinateur aussi.
- Relecture code : service mince avec normaliseur INJECTÉ (garde-fou archi
  respecté, composition dans `portal_admin.py`) ; sélection FERMÉE dans le
  registre actif vérifiée côté route (`ClientRepository(db).by_name`) ;
  appartenance org du retrait vérifiée en base (WHERE du repo, pas seulement
  l'appelant) ; CSRF + `_guard` au même niveau que les routes voisines ;
  template sur les classes design existantes, `data-confirm` avant retrait
  (avec rappel « droits déjà posés non révoqués »), badge provenance
  Manuel/Synchro dérivé de `source_sync_reference` (jamais posé par un grant
  manuel — dérivation correcte) ; audit `client_mapping.added/removed` sans
  donnée sensible ; bump 1.25.0 × 3 fichiers.

Deux observations SANS correction demandée :
1. `organization_id` du retrait vient du formulaire (pas du chemin) — sans
   risque : la permission `portail.administrer` est globale (pas de scoping
   par org côté admin) et le repo re-vérifie l'appartenance en base.
2. L'exécuteur n'a pas cliqué en navigateur réel (rendu relu + tests HTTP
   bout-en-bout) — accepté ; la recette Lot 5 rejouera le parcours complet
   par routes réelles.

**Poussé sur `origin/feat/portail-rattachement-clients`. Lot 3 : brief émis.**

### Revue Lot 1 — VALIDÉ (Fable 5, 2026-07-22)

Vérification empirique sur `4e3207a` (v1.24.0) :
- `ruff check app scripts tests` : propre. Bandit reproduit à l'identique de la
  CI (`bandit -r app -c pyproject.toml -ll`) : exit 0 ; seuls des B101 `assert`
  LOW conformes à l'idiome existant des repos portail. mypy : zéro erreur sur
  les fichiers du lot (les 179 du dépôt = baseline pré-existante hors périmètre ;
  le job CI `mypy-new-layers` ne cible que les 6 fichiers mission C).
- Tests unitaires re-exécutés localement : `test_portal_auto_grant.py` +
  `test_portal_architecture.py` → 14/14 en 2 s. Intégration/concurrence relus
  ligne à ligne (8 threads réels + Barrier, migration 0002 head, hook miroir
  exposant le client réel même non public) — cohérents avec le 1090/0/0 déclaré.
- Spot-checks code : migration 0002 (UNIQUE + FK CASCADE + downgrade OK),
  `grant_from_sync` (FOR UPDATE + UNIQUE en filet, `IntegrityError` → `None`),
  service pur (normaliseur injecté, dédup (org, série) par run, audit série
  masquée), câblage best-effort aux DEUX déclencheurs, bump 1.24.0 × 3 fichiers.

Réponses aux 4 points soulevés par l'exécuteur :
1. **Table 0002 hors `REQUIRED_PORTAL_TABLES` : VALIDÉ.** Documenter un GRANT
   public serait PIRE (le public n'a pas à lire cette table — moindre
   privilège) ; le contrôle `alembic_version` suffit à prouver 0002 appliquée.
   Choix documenté à 3 endroits + prouvé par test : parfait.
2. **Sémantique `grant_from_sync` (additif, sans A8, révoqué jamais réactivé) :
   c'est bien l'intention.** La divergence vs `grant()` manuel est la décision
   PO §2.3 + §4 (ré-expédition additive) — le test
   `test_grant_from_sync_additif_entre_entreprises` la fige, et le public lit
   par `portal_asset_id` opaque scopé org, donc aucun invariant public cassé.
3. **Événement système `system`/info : VALIDÉ.** Confirmé dans
   `app/core/logging.py` : empreinte par catégorie SEULE → publier en `mirror`
   aurait fusionné le décompte info avec le groupe d'échec miroir.
4. **Bug `id` ambigu au JOIN : bon correctif** (colonnes qualifiées `poc.*`),
   exactement le rôle attendu des tests d'intégration.

Note (aucune correction demandée) : `SELECT ... FOR UPDATE` sur ligne absente
pose des gap-locks MariaDB — un deadlock 1213 reste théoriquement possible
entre deux synchros simultanées. Sans gravité ici : le câblage est best-effort
(warning + passage ignoré) et la synchro suivante répare seule (idempotence).
À garder en tête si un warning « Auto-grant portail post-synchro indisponible »
apparaissait de façon répétée dans les logs.

**Poussé sur `origin/feat/portail-rattachement-clients`. Lot 2 : brief émis.**

## Ancrages vérifiés au lancement (coordinateur, 2026-07-21, sur a15e830 v1.23.3)

- `Serial_Number.client` : `app/domain/models.py:268` (String(150), stampé à
  l'expédition, registre = table `clients` models.py:547).
- Miroir : `app/domain/mirror_sync.py` recopie `client` (l.331/495/564/626) ;
  normaliseur existant `ClientRepository.normalize` (l.611).
- Portail : `PortalAssetAccess` porte DÉJÀ `source_sync_reference`
  (`app/domain/portal/entities.py:82-99`) ; grants manuels =
  `admin_portal_asset_grant` (`app/web/routes/portal_admin.py`) ; dernière
  migration portail = 0001 → cette mission = **0002**.
- Intranet possède `apsys_portal_admin` (DML complet portail) via `.env` —
  l'auto-grant côté intranet ne requiert AUCUN privilège nouveau.
- Bons de livraison : `DeliveryNote` = snapshot interne SANS page publique
  (`app/domain/models.py:729-753`, `rows_json`) ; le miroir ne publie
  aujourd'hui que les bundles (`_sync_public_bundles`, mirror_sync.py:377) →
  la publication BL (Lot 3) est une EXTENSION de la chaîne `alembic/mirror`
  (dernière révision miroir à vérifier au brief Lot 3). Le compte public lit
  déjà tout le miroir (`GRANT SELECT ON apsys_qr_mirror.*`) : aucun grant
  nouveau.

## Notes de calendrier

- Quota GitHub Actions épuisé → CI rouge attendue sur tout push d'ici le
  2026-08-01 ; ne PAS diagnostiquer, ne PAS merger avant le reset.
- PR #51 (v1.23.4) mergera avant cette mission → merge de main à prévoir
  (conflit CHANGELOG attendu, résolution : conserver les deux entrées).
- Production NAS : portail ACTIVÉ le 2026-07-21 (base 0001) — le déploiement
  de cette mission ajoutera `portal-migrate upgrade` (0002), aucun compte SQL
  nouveau.
