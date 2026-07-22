# STATUS — Mission rattachement automatique portail ↔ fiches client

> **✅ MISSION TERMINÉE (2026-07-22)** — les 5 lots sont VALIDÉS en revue
> coordinateur. Développement local complet jusqu'à v1.27.1 ; le distant
> GitHub s'arrête à `8c0e586` (plus de crédit distant — consigne PO
> 2026-07-22 : plus aucun push jusqu'à nouvel ordre). Restent côté PO :
> rétablir l'accès distant → pousser la branche → ouvrir la PR depuis
> `docs/ai/PR_DRAFT_PORTAIL_RATTACHEMENT.md` (après reset quota CI
> 2026-08-01) → recette fonctionnelle NAS (scénario terrain §3 de
> `docs/database/PORTAL_CLIENT_OPERATIONS.md`).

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
| 4 — espace client : listes Produits/BL, tri/filtre, impression | Sonnet 5 · medium | **✅ VALIDÉ en revue (2026-07-22)** | `ab069b7` (v1.27.0) | ✅ 1163 / 0 échec / 0 skip (58 min 31 s, Docker) |
| 5 — recette + doc ops | Sonnet 5 · medium | **✅ VALIDÉ en revue (2026-07-22) — MISSION TERMINÉE** | `4803f0b` + fix `44f9c3e` (v1.27.1) | ✅ **1164 / 0 échec / 0 skip (1 h 00 min 48 s, Docker, suite complète `pytest -q --cov=app`)** |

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

## Livraison Lot 4 (Sonnet 5 · medium)

**Bump 1.27.0** (pyproject + `app/__init__.py` + CHANGELOG + `uv.lock` via
`uv sync --extra dev`).

Livrables conformes au brief (tous les ancrages de la revue Lot 3 étaient
exacts — aucune migration nécessaire, lecteurs Lot 3 utilisables tels quels
hormis l'écart signalé ci-dessous) :
- Nouveau service applicatif `PortalCatalogService`
  (`app/application/portal/catalog.py`) : agrège `portal_asset_access.list_for_organization`
  (source UNIQUE des séries accessibles) avec les lecteurs miroir injectés ;
  tri/filtre/recherche/pagination (page 50) appliqués EN MÉMOIRE, exclusivement
  sur les colonnes déjà publiées (`visible_fields`/`header_fields`) — aucune
  colonne hors liste blanche ne transite jamais par ce service. Domaine pur
  respecté (`test_portal_architecture.py` inchangé, 4/4).
- **Onglet Produits** (`GET /client/products`, `app/portal_web/routes.py`) :
  nouveau lecteur `read_public_products_for_serials`
  (`app/domain/public_mirror.py`, jointure par ensemble de séries sur
  `mirror_public_product_sheets`) ; `_map_public_product_row` étendu pour
  exposer `visible_fields` (déjà publié par la synchro Lot 1/pré-existant,
  simple lecture de `visible_fields_json`) ; tri par colonne, recherche
  plein-texte sur les colonnes affichées, pagination 50, lien fiche par
  `portal_asset_id` opaque.
- **Onglet Bons de livraison** (`GET /client/delivery-notes`) : consomme
  `read_public_delivery_notes_for_serials` (Lot 3) tel quel ; mêmes règles
  tri/filtre/pagination + colonne « produits accessibles » (triable).
- **Détail BL** (`GET /client/delivery-notes/{serial}`) : n° de BL PUBLIABLE
  en URL (contrairement à une série produit) ; lignes accessibles seules,
  liens produits/bundles par id opaque, `None` du lecteur → redirection
  générique `/client?result=notfound` (même message que « introuvable »).
- **Impression** : CSS `@media print` (`app/static/css/pages/portal-catalog.css`)
  sur la MÊME page que la liste rendue (pas de route dédiée, pas de PDF
  serveur, pas d'export Excel) — masque nav/formulaires/pagination, imprime
  le tableau tel qu'affiché (donc la page COURANTE de la liste filtrée/triée).
- **Sécurité** : 6 nouveaux `RateLimiter` dédiés (session+IP × 3 routes :
  produits, BL liste, BL détail — réglages `portal_catalog_list_*` /
  `portal_delivery_note_detail_*` dans `app/core/config.py`, valeurs alignées
  sur l'existant §11), AVANT tout accès catalogue ; refus = MÊME redirection
  générique que les autres refus de débit. GET/query params (`q`/`sort`/`dir`/`page`)
  sans CSRF. `sanitize_public_product` (`app/portal_web/fiche.py`) étendu pour
  expurger aussi `visible_fields` des clés sensibles A9 (ceinture, cohérent
  avec `sanitize_public_bundle`).

Tests : unitaires service sur fakes (17, `tests/test_portal_catalog_service.py` —
multi-tenant produits/BL, colonnes limitées à la liste blanche, recherche/tri/
pagination, résolution des liens produit/bundle du détail par id opaque, page
hors bornes) ; HTTP bout-en-bout (22, `tests/test_portal_web_catalog.py` —
session/`force_password_change`, multi-tenant liste ET détail, anti-énumération
(BL inexistant = sans droit = autre entreprise → même réponse), colonne non
publiée absente du HTML rendu (`SECRET-FAMILY-LEAK`), tri/filtre/pagination,
rate-limit des 3 routes, parcours liste → détail → fiche par id opaque,
non-régression recherche/accueil) ; intégration MariaDB réelle (5,
`tests/test_public_mirror_products.py` — jointure par séries accessibles,
ensemble vide, colonnes `visible_fields` toujours présentes, plusieurs séries).
`tests/test_portal_web_auth.py` (harnais partagé `make_web_env`/`portal_app`)
étendu avec les lecteurs/limiteurs catalogue injectables — non-régression des
suites existantes qui le consomment (`test_portal_web_search.py` inchangé, vert).

**Écart signalé** : le lecteur Lot 3 `read_public_delivery_note_detail`
(`app/domain/public_mirror.py`) ne renvoyait, par ligne, que `values` et
`bundle_serial` — aucune clé permettant de retrouver la fiche produit d'une
ligne (la liste blanche BL ne garantit pas qu'une colonne publiée suffise à
identifier le produit). Plutôt que de deviner un lien depuis les valeurs
publiées, j'ai étendu ce lecteur pour que chaque ligne porte en plus
`normalized_serial` — clé strictement INTERNE, documentée comme telle dans le
docstring, résolue en `portal_asset_id` par `PortalCatalogService.delivery_note_detail`
puis SUPPRIMÉE avant tout passage au gabarit (jamais rendue). Le filtrage/la
sécurité du Lot 3 (lignes accessibles uniquement, `None` générique) sont
INCHANGÉS — c'est une extension additive du CONTENU renvoyé, pas une
modification de la logique d'autorisation. Test `test_detail_bl_resout_lien_produit_par_id_opaque_et_retire_la_serie`
(`tests/test_portal_catalog_service.py`) et `test_detail_bl_rendu_avec_lien_produit_par_id_opaque`
(`tests/test_portal_web_catalog.py`) prouvent que la série produit
n'apparaît JAMAIS dans le résultat final ni le HTML. Aucun autre écart —
en particulier, la pagination/le tri/la recherche des onglets Lot 4
volontairement implémentés EN MÉMOIRE côté service applicatif (pas en SQL) :
le volume par entreprise cliente reste modeste, et cela évite de dupliquer la
logique de filtrage de liste blanche côté requête SQL — à revisiter si un
client dépasse plusieurs milliers de produits/BL accessibles.

Suite complète AVEC Docker : **1163 / 0 échec / 0 skip** en 58 min 31 s
(+44 tests vs. Lot 3 : 17 service + 22 HTTP + 5 intégration miroir). `ruff
check app scripts tests` propre ; `bandit -r app scripts -c pyproject.toml -ll` :
0 Medium / 0 High ; `mypy` sur les fichiers touchés (`app/portal_web/routes.py`,
`app/portal_web/composition.py`, `app/portal_web/fiche.py`,
`app/application/portal/catalog.py`) : 0 erreur attribuée (baseline dépôt
inchangée, 122 erreurs pré-existantes hors périmètre).

**Points à vérifier en revue** : (1) le choix pagination/tri/recherche EN
MÉMOIRE (pas SQL) documenté ci-dessus comme limite assumée ; (2) l'extension
du lecteur Lot 3 (`normalized_serial` ajouté aux lignes détail BL) — vérifier
que la suppression avant rendu est bien systématique (`PortalCatalogService.delivery_note_detail`) ;
(3) aucune vérification manuelle en navigateur réel pour les nouveaux gabarits
(rendu HTML relu + prouvé par les tests HTTP bout-en-bout, même choix assumé
qu'au Lot 2) — la recette Lot 5 rejouera le parcours complet par routes réelles.

## Livraison Lot 5 (Sonnet 5 · medium)

**Bump 1.27.1** (pyproject + `app/__init__.py` + CHANGELOG + `uv.lock` via
`uv sync --extra dev`). AUCUNE nouvelle fonctionnalité applicative — recette +
documentation seulement, conformément au brief.

### Recette d'acceptation §7 — PAR ROUTES RÉELLES (pas seulement les tests
unitaires/HTTP-avec-fakes déjà verts des Lots 1-4)

Nouveau module `tests/test_recette_acceptance_portail_rattachement.py`, une
seule fonction de test bout en bout (`test_parcours_acceptation_complet_par_routes_reelles`) :

**Environnement** : TROIS bases MariaDB réelles simultanées (testcontainers,
auto-skip sans Docker) — base PRINCIPALE (chaîne `tests/conftest_mariadb.py`
partagée, purgée avant le test), base PORTAIL migrée `alembic/portal` head
(0002 comprise), base MIROIR migrée `alembic/mirror` head (0004 comprise).
Deux `TestClient` RÉELS : `app.main` (intranet/admin) et `app.public_main`
(espace client). **Aucun service ni lecteur miroir injecté côté espace
client** — `composition.set_portal_web_services_for_tests(None)` force la
reconstruction depuis les constructeurs réels (`portal_engine()` +
`read_public_products_for_serials`/`read_public_delivery_notes_for_serials`/
`read_public_delivery_note_detail` par défaut), donc `/client/products` et
`/client/delivery-notes` lisent effectivement ce que la vraie
`MirrorSyncService` a publié.

**Découvert en construisant la recette (piège d'environnement, pas un bug
applicatif)** : `AppSettingRepository.set()` utilise `INSERT ... ON DUPLICATE
KEY UPDATE` (dialecte MySQL) — incompatible avec la base principale SQLite
utilisée par `test_portal_admin.py`. Comme ce Lot 5 est le premier à devoir
driver réellement `POST /settings/mirror-sync` (les lots précédents n'avaient
jamais besoin d'exercer la PERSISTANCE des réglages, seulement les lecteurs
injectés), la base principale de ce module est une MariaDB réelle
(`conftest_mariadb.mariadb_engine`, purgée avant le test) plutôt que SQLite —
seule différence de harnais par rapport à `test_portal_admin.py`, aucun code
applicatif touché.

**Parcours rejoué (routes/requêtes exactes)** :
1. Seed base principale (générés, aucune donnée réelle) : fiche client
   « Kaiser » (registre `clients`), produit `MUZA-000900` expédié à « Kaiser »
   avec un commentaire piégé `SECRET-COMMENT-LEAK` (colonne SENSIBLE, jamais
   publiable), produit `BOSCH-000700` d'un client JAMAIS rattaché (preuve
   multi-tenant), un bon de livraison réaliste (`DeliveryNoteRepository.
   create_from_entries`) contenant deux colonnes volontairement NON cochées à
   la synchro (`SECRET-SOUSENSEMBLE-LEAK`, `SECRET-DESIGNATION-LEAK`).
2. `POST /login` (superadmin) → `POST /admin/portal/organizations`
   (entreprise « Kaiser SA ») → `POST /admin/portal/organizations/{id}/clients`
   (rattachement « Kaiser », Lot 2) → `POST
   /admin/portal/organizations/{id}/accounts` (compte client, mot de passe
   temporaire extrait du HTML — preuve qu'il ne réapparaît plus au
   rafraîchissement).
3. `POST /settings/mirror-sync` avec `run_now=1` et liste blanche explicite
   (`public_fields[]=serial,product_family,statut,commentaire` — `commentaire`
   soumis EXPRÈS pour prouver le rejet serveur F7 — et
   `public_delivery_note_fields[]=order_number,product_count,product_family,
   reference_code`) → synchro RÉELLE (produits + BL) + auto-grant Lot 1
   déclenché sur succès.
4. `POST /client/login` (mot de passe temporaire) → redirection
   `/client/password` → `POST /client/password` (nouveau mot de passe) →
   `GET /client` (onglets Produits/BL présents, feuille de style
   `portal-catalog.css` référencée, `@media print` vérifié présent dans le
   fichier CSS réel).
5. `GET /client/products` : `MUZA-000900` visible avec `product_family`
   publié ; `SECRET-COMMENT-LEAK` ABSENT (rejet serveur du champ sensible même
   soumis) ; `BOSCH-000700`/`SECRET-BOSCH-COMMENT` ABSENTS (multi-tenant) ;
   lien fiche par id opaque (la série n'apparaît pas dans l'URL) ;
   `?sort=serial&dir=asc`, `?q=Muza` (trouve), `?q=Zzz-Introuvable` (rien),
   `?page=1` tous vérifiés en 200/contenu correct.
6. `GET /client/assets/{portal_asset_id}` : fiche produit rendue (`Muza`).
7. `GET /client/delivery-notes` : le BL de l'expédition Kaiser visible avec
   `CMD-777` ; les deux colonnes non cochées ABSENTES ; lien détail présent.
8. `GET /client/delivery-notes/{serial}` : `REF-42`/`Muza` rendus, lien
   produit par id opaque présent, la série `MUZA-000900` **jamais** dans le
   HTML, les deux colonnes non cochées toujours ABSENTES.
9. `GET /client/delivery-notes/BL-INCONNU` : redirection générique identique
   à un BL inaccessible (`/client?result=notfound`) — anti-énumération.
10. `POST /admin/portal/assets/{id}/revoke` (révocation manuelle par route
    réelle, id extrait de la fiche entreprise) → nouvelle synchro réelle
    (`POST /settings/mirror-sync` à nouveau) → `GET /client/products` et
    `GET /client/delivery-notes` : le produit/BL révoqués ont DISPARU —
    preuve que l'auto-grant ne réactive jamais un droit révoqué (critère §7.3)
    par la vraie séquence révocation → resynchro, pas seulement en test
    d'intégration isolé.

Résultat : **1/1 passé** (`uv run pytest
tests/test_recette_acceptance_portail_rattachement.py -q`, ~5-6 min avec
3 conteneurs MariaDB réels, confirmé sur DEUX exécutions isolées). `ruff
check` propre sur le nouveau fichier ; `bandit` (scope `app scripts`, hors
`tests/` par config projet — cohérent avec le périmètre CI existant) sans
objet pour ce fichier.

**Bug attrapé par la suite complète (pas par le module isolé)** : la première
exécution de la suite COMPLÈTE (voir plus bas) a fait échouer ce module — un
`IntegrityError` (1452) sur la FK réelle `delivery_notes.created_by_user_id
→ users.id`. Cause : `_seed_delivery_note` codait en dur
`SimpleNamespace(id=1, ...)` comme auteur du BL — correct sur un conteneur
MariaDB VIERGE (mon superadmin de test devient alors l'utilisateur id=1),
mais faux sur le conteneur `mariadb_engine` PARTAGÉ par toute la suite
(session-scoped) : des centaines de tests exécutés avant celui-ci y ont déjà
créé des utilisateurs, donc l'id=1 n'existe plus au moment où ce module
tourne. Corrigé en capturant le VRAI id du superadmin fraîchement créé
(`db.add(superadmin); db.commit(); superadmin_id = superadmin.id`) et en le
passant explicitement à `_seed_delivery_note` — plus aucun id supposé.
Reproduit et vérifié corrigé par une seconde exécution complète de la suite
(résultat ci-dessous). Aucun autre écart applicatif trouvé par la recette.

### Doc ops étendue (`docs/database/PORTAL_CLIENT_OPERATIONS.md`)

- §2 (déploiement) : séquence à DEUX migrations dans l'ordre validé (portail
  0002 puis miroir 0004), rappel explicite `docker compose build` AVANT toute
  migration (piège mémoire PO).
- §3bis (nouveau) : exploitation du rattachement de fiches client —
  rattacher/retirer, badge provenance Manuel/Synchro, sémantique additive,
  rappel « retrait ≠ révocation des droits déjà posés » (décision PO §2.3),
  effet différé à la prochaine synchro, événement système du décompte.
- §3ter (nouveau) : réglage de publication des BL — opt-in strict, défaut
  rien de coché, colonnes fixes vs. champs logistique dynamiques, filtrage
  multi-tenant à la LECTURE (pas à la publication).
- §3 (scénario terrain) : 3 nouvelles lignes de recette manuelle (rattachement
  → apparition automatique, réglage BL → BL visible avec détail, impression
  de la vue filtrée).
- §6 (dépannage) : 5 nouvelles entrées (produit non rattaché malgré synchro,
  BL absents — liste blanche vide vs. aucun produit accessible, warning
  auto-grant post-synchro répété, image `mirror-migrate` non reconstruite).

### `docs/PROD_CHECKLIST.md`

§7bis complété d'un renvoi vers la doc ops pour le détail de cette mission —
**aucune commande nouvelle** (la migration miroir 0004 est déjà comprise dans
`mirror-migrate upgrade` existant du §7, la migration portail 0002 dans
`portal-migrate upgrade` existant du §7bis) : uniquement une clarification de
séquence et un renvoi, pas de duplication de contenu (règle mission
stabilisation, PR #34).

### Brouillon de PR

`docs/ai/PR_DRAFT_PORTAIL_RATTACHEMENT.md` : titre, résumé des 5 lots avec
SHAs, architecture retenue (rappel), changements par domaine, impacts
déploiement, plan de test pour le reviewer, points de vigilance (repris et
complétés depuis les 4 revues coordinateur précédentes). Le PO ouvrira la PR
GitHub réelle après le reset du quota CI (2026-08-01) — aucun `gh pr create`
exécuté par cet exécuteur, aucun push.

**Écart signalé** : deux écarts, tous deux résolus dans ce lot, aucun bug
dans le code applicatif de la mission (Lots 1-4 inchangés) :
1. Piège d'ENVIRONNEMENT de test (base principale SQLite incompatible avec
   `ON DUPLICATE KEY UPDATE`) — résolu en basculant ce module sur MariaDB
   réelle pour la base principale aussi (cf. plus haut).
2. Bug du MODULE DE TEST lui-même (id d'auteur de BL codé en dur, invisible
   en isolation, révélé par la suite complète sur conteneur partagé) — décrit
   et corrigé ci-dessus.

**Suite complète AVEC Docker** : la première exécution complète
(`uv run pytest -q --cov=app --cov-report=xml --cov-report=html
--cov-report=term-missing`, la commande CI exacte) a échoué sur DEUX tests —
`test_recette_acceptance_portail_rattachement.py` (bug ci-dessus, corrigé) et
`test_legacy_consult.py::test_charge_quarante_mille_lignes_duree_memoire_bornees_et_plan_documente`
(borne de timing `< 120 s` dépassée à 138,0 s — test de charge Legacy PRÉ-
EXISTANT, hors périmètre de cette mission, sensible à la charge machine lors
d'un run complet de ~1h avec de nombreux conteneurs Docker successifs ; non
reproduit à la seconde exécution, cohérent avec une borne large mais pas
infinie sous forte contention plutôt qu'une régression). Après correction du
bug ci-dessus, une **seconde exécution complète a tourné jusqu'au bout, 0
échec / 0 skip : 1164 passed, 1 warning (le même `PytestAssertRewriteWarning`
inoffensif que d'habitude) en 1 h 00 min 48 s** (contre 1163 tests à la
livraison Lot 4 : +1, ce nouveau module de recette). Les deux exécutions
complètes ont tourné en tâche de fond dans CE MÊME tour, sondées toutes les
~9-10 min (limite de l'outil), sans jamais rendre la main entre-temps.

**Point de vigilance pour le coordinateur** : le test de charge Legacy
(`test_legacy_consult.py`) reste sensible à la contention machine lors d'un
run complet — hors périmètre de cette mission, signalé pour information, pas
corrigé ici (aucune modification hors mission « rattachement »).

## Revues coordinateur

### Revue Lot 5 — VALIDÉ, MISSION TERMINÉE (Fable 5, 2026-07-22)

Vérification empirique sur `4803f0b` + `44f9c3e` (v1.27.1) :
- Outils re-exécutés : `ruff check app scripts tests` propre ; bandit CI
  exacte : 0 Medium / 0 High ; mypy : 178 = baseline inchangée (attendu, le
  lot ne touche que tests + docs).
- **Recette re-exécutée par le coordinateur : 1/1 en 6 min 26** sur les
  3 conteneurs MariaDB réels (principale + portail head 0002 + miroir head
  0004) — le parcours §7 complet passe aussi chez moi, y compris les pièges
  anti-fuite (`SECRET-COMMENT-LEAK` rejeté serveur même soumis dans la liste
  blanche, colonnes BL non cochées absentes de liste ET détail, série produit
  jamais en URL, multi-tenant BOSCH invisible) et le critère §7.3 par vraies
  routes (révocation manuelle → resynchro → le droit ne se réactive pas).
- Anti-fuite documentaire vérifié : aucune IP réelle (seul le placeholder
  générique pré-existant de PROD_CHECKLIST), aucun secret, variables d'env
  citées par NOM seulement ; brouillon de PR cohérent (SHAs des 4 lots
  exacts, versions alignées, aucune commande `gh` exécutée).
- Relecture : doc ops étendue au bon endroit (pas de nouveau fichier),
  PROD_CHECKLIST = renvoi sans duplication (règle PR #34), correctif
  `44f9c3e` conforme à sa description (id superadmin capturé au lieu de
  supposé — FK réelle respectée sur conteneur partagé).

Arbitrages :
1. **Deux commits au lieu d'un : accepté.** Le second est un correctif du
   module de recette lui-même, découvert par la suite complète sur conteneur
   partagé, correctement séparé et documenté — préférable à un amend (règle
   de mission n°4).
2. **Bascule du harnais sur MariaDB pour la base principale : accepté** —
   nécessité technique (`ON DUPLICATE KEY UPDATE` incompatible SQLite),
   c'est même un PLUS pour une recette « routes réelles ».
3. **Flake pré-existant `test_legacy_consult` (138 s > borne 120 s sous
   contention, non reproduit) : consigné, hors périmètre.** À garder en tête
   si la CI le voit après le 2026-08-01 — candidat à un ajustement de borne
   dans une mission ultérieure, PAS dans celle-ci.

**Conformément à la consigne PO du 2026-07-22 (plus de crédit distant) : les
commits du Lot 5 et cette revue restent LOCAUX — aucun push. Le distant
s'arrête à `8c0e586`.**

### Revue Lot 4 — VALIDÉ (Fable 5, 2026-07-22)

Vérification empirique sur `ab069b7` (v1.27.0) :
- Outils re-exécutés : `ruff check app scripts tests` propre ; bandit commande
  CI exacte (`-c pyproject.toml -ll`) : 0 Medium / 0 High ; mypy : **178
  erreurs = baseline Lot 3 INCHANGÉE, zéro erreur sur les fichiers du lot**
  (le « 122 pré-existantes » du rapport exécuteur était un décompte erroné —
  sans conséquence, la conclusion « aucune erreur nouvelle » est confirmée
  par le run coordinateur).
- Tests re-exécutés localement par le coordinateur : 21/21 rapides
  (`test_portal_catalog_service.py` + `test_portal_architecture.py` — le
  garde-fou archi passe avec le nouveau service applicatif) ; **55/55 en
  2 min 55 sur Docker** (`test_portal_web_catalog.py` e2e HTTP,
  `test_public_mirror_products.py` lecteur réel MariaDB,
  `test_public_mirror_delivery_notes.py` + `test_portal_web_search.py`
  non-régression Lot 3 et harnais partagé).
- Relecture code : `PortalCatalogService` pur (port injecté + lecteurs
  callables — pas d'import de repo dans `app/application/portal/*`) ; la
  SEULE source d'assets est `list_for_organization` (aucune requête ne part
  d'une saisie client) ; colonnes dérivées des `visible_fields`/`header_fields`
  publiés et valeurs FILTRÉES sur ces clés (les entrées méta `_sav_email`/
  `_nameplate` du payload ne peuvent pas atteindre les listes) ; routes sur le
  patron existant (session → `force_password_change` → limiteurs AVANT base →
  redirection générique) ; templates : liens produits/bundles par id opaque
  uniquement, aucune série produit hors colonnes publiées ; harnais
  `test_portal_web_auth.py` étendu de façon ADDITIVE (défauts neutres — les
  suites existantes ne changent pas) ; bump 1.27.0 × 3 fichiers + CHANGELOG.

Réponses aux 3 points soulevés par l'exécuteur :
1. **Tri/filtre/pagination EN MÉMOIRE : accepté comme limite assumée.** Le
   volume par entreprise cliente est modeste, la logique de liste blanche
   reste en un seul endroit, et le seuil de revisite (plusieurs milliers
   d'assets par client) est documenté. Pas de travail supplémentaire demandé.
2. **Extension du lecteur Lot 3 (`normalized_serial` par ligne du détail) :
   RATIFIÉE.** Vérifiée strictement additive — les clauses WHERE
   d'autorisation sont inchangées, seul le SELECT gagne la colonne ; la clé
   est retirée par `pop` dans `PortalCatalogService.delivery_note_detail`
   avant tout gabarit, et deux tests (service + HTML rendu) prouvent qu'elle
   ne sort jamais. L'alternative (deviner la série depuis les valeurs
   publiées) aurait été fragile ET dépendante de la liste blanche choisie —
   c'était la bonne décision, correctement signalée en écart au lieu d'être
   silencieuse.
3. **Pas de navigateur réel : accepté** (même position qu'aux Lots 2-3) — la
   recette Lot 5 rejouera le parcours complet par routes réelles.

**Poussé sur `origin/feat/portail-rattachement-clients`. Lot 5 : brief émis.**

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
