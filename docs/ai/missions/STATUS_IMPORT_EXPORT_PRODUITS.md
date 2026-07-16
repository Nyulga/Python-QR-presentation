# STATUS — Mission Import/Export produits (feat/import-export-produits)

> Tenu à jour par **chaque session** (coordinateur et exécuteurs) à la fin de son
> intervention. Fiche mission : `MISSION_IMPORT_EXPORT_PRODUITS_WEB.md` ·
> briefs : `BRIEFS_LOTS_IMPORT_EXPORT.md`.

## Règles de la mission (rappel exécuteurs)

1. Lire `SKILL.md` racine + la fiche mission + le brief de son lot AVANT de coder.
2. **Un seul exécuteur à la fois** sur ce worktree — vérifier ici que le lot précédent
   est marqué « revu coordinateur » avant de commencer.
3. Commits sur `feat/import-export-produits` uniquement (jamais `main`),
   messages en français, format `feat|fix|chore(scope): description — vX.Y.Z`.
4. Bump **minor** + CHANGELOG à chaque lot fonctionnel livré (base 1.6.3).
5. `ruff check` propre + suite pytest verte avant de marquer le lot livré.
6. Mettre à jour le tableau ci-dessous + la section « Journal » en fin de lot.

## Avancement

| Lot | Contenu | Modèle | Statut | Version | Revue coordinateur |
|---|---|---|---|---|---|
| 0 | Setup worktree + fiches | Fable 5 (coordinateur) | ✅ livré 2026-07-16 | — (docs only) | — |
| 1 | Retrait bouton « Export complet » (D1) | Haiku 4.5 | ✅ livré 2026-07-16 | 1.6.4 | ✅ 2026-07-16 |
| 2 | Historique générations séries (D2) | Sonnet 5 | ✅ livré 2026-07-16 | 1.7.0 | ✅ 2026-07-16 |
| 3 | Export XLS + impression vue filtrée (D3) | Opus 4.8 | ✅ livré 2026-07-16 | 1.8.0 | ✅ 2026-07-16 |
| 4A | Import catalogue : créer réf + désignations (D4-cat) | Sonnet 5 | ✅ livré 2026-07-16 | 1.9.0 | ✅ 2026-07-16 |
| 4B | Legacy DB : base séparée + imports Excel gérés (D6) | Opus 4.8 | ✅ livré 2026-07-16 | 1.10.0 | ✅ 2026-07-16 |
| 4C | Consultation Legacy + signalement erreur (D6) | Sonnet 5 | ✅ livré 2026-07-16 | 1.11.0 | ✅ 2026-07-16 (1 correctif) |
| 4D | Retrait import production (D-retrait) | Sonnet 5 | ✅ livré 2026-07-16 | 1.12.0 | ✅ 2026-07-16 |
| 5 | Tests + finitions + doc ops NAS (base legacy) | Sonnet 5 | ✅ livré 2026-07-16 | 1.13.0 | ✅ 2026-07-16 |

> ⚠️ **PIVOT v4 (PO, 2026-07-16 après-midi)** : l'ancien Lot 4 (import production
> fusion non destructive + colonnes inconnues) est ABANDONNÉ avant démarrage.
> Voir fiche mission v4 §1 (D4-cat, D6-legacy, D-retrait, décisions P1-P4).

> ✅ **MISSION COMPLÈTE 2026-07-16** : les 9 lots (0 → 5) sont livrés. Reste
> uniquement la **revue coordinateur du Lot 5** puis l'ouverture de la PR
> (coordinateur). Version finale : **1.13.0** (base 1.6.3 au départ).

## Journal

- **2026-07-16 — Revue Lot 5 (coordinateur, Fable 5)** : ✅ APPROUVÉ sans correctif —
  **MISSION A COMPLÈTE (9/9 lots livrés et revus), prête pour PR.**
  Vérifié : 56 tests re-joués verts sur les 3 suites enrichies, ruff global
  propre, `docker compose config` valide (stubs env), bump 1.13.0 complet,
  doc ops `LEGACY_DB_OPERATIONS.md` + PROD_CHECKLIST §7ter + provisioning §8 +
  dump backup Legacy câblé (pattern PR #44). Le smoke navigateur en conditions
  réelles (serveur + MariaDB éphémères) a validé les 3 parcours de bout en bout,
  dont le correctif anti-forgeage du 4C. Gap backup portail détecté au passage :
  traité HORS mission (PR #44, vérifiée et ouverte par le coordinateur).
  Dette assumée documentée : purge du staging d'upload best-effort (même nature
  que la dette sessions portail). ⚠️ Coordination merge : PR #44 et cette branche
  touchent le même bloc compose (service backup) — le second à merger portera un
  petit conflit, résolution par le coordinateur.

- **2026-07-16 — Lot 5 (Sonnet 5, DERNIER LOT)** : couverture transverse +
  documentation d'exploitation NAS pour la base Legacy + smoke navigateur des
  3 parcours principaux. Commit `a9a947d` v1.13.0.
  - **Couverture transverse** (+41 tests, lacunes du brief comblées une à une) :
    - `ExcelParser.read_sheet` : feuille vide (`headers=[]`), nom de feuille
      inconnu, cellules **date/nombre** (restitution texte, `str(date(...))`/
      `str(float)`, zéro exception), fichier `.xlsx` au contenu **corrompu**
      (extension correcte, octets invalides → exception capturée par les
      routes, message utilisateur lisible, **jamais un 500** — vérifié aux
      2 points d'entrée : catalogue ET Legacy) ;
    - Import catalogue **multi-sous-ensembles** : test dédié vérifiant que
      chaque référence créée dans une même passe est rattachée au **bon**
      `sous_ensemble_id` (zéro contamination croisée entre lignes) ;
    - Historique Legacy **volumineux** : pagination sur 150 lignes
      (`_PER_PAGE=100`), page 1/2 cohérentes, dernière ligne absente de la
      1re page (seed direct via repository pour la vitesse, pas de génération
      Excel) ;
    - **Droits D5 sur TOUTES les surfaces d'écriture Legacy** : seul
      `/legacy/imports/analyze` était testé jusqu'ici → ajout explicite de
      `/legacy/imports/confirm` et `/legacy/imports/{id}/delete` refusant un
      admin (403, CSRF valide fourni pour isoler le refus de rôle).
  - **Documentation d'exploitation NAS** (modèle `PORTAL_CLIENT_OPERATIONS.md`,
    adapté : base Legacy = **intranet uniquement**, un seul compte applicatif
    `apsys_legacy_app` — pas de distinction public/admin comme le portail) :
    - `docs/database/LEGACY_DB_OPERATIONS.md` (nouveau) : architecture,
      séquence de déploiement (rappel **critique** rebuild TOUTES les images
      avant migration — `openpyxl`), scénario de validation terrain complet
      (3a catalogue, 3b Legacy multi-feuilles, 3c export filtré), sécurité,
      rollback (downgrade = DROP des 3 tables dont `legacy_upload_staging`),
      dépannage, **dette opérationnelle documentée** (purge du staging
      d'upload non planifiée — best-effort au prochain import seulement, même
      nature que la dette de purge de sessions déjà actée pour le portail) ;
    - `docs/PROD_CHECKLIST.md` : nouvelle **§7ter** + entrée `.env.legacy-migrate` ;
    - `docs/database/SQL_PRIVILEGES_MODEL.md` : comptes `apsys_legacy_app`
      (DML) / `apsys_legacy_migrator` (DDL) + règle d'isolation (règle 7) ;
    - `database/provisioning/01_create_accounts.sql.example` §8 : base +
      2 comptes + extension `apsys_qr_backup` (lecture seule) ;
    - `.env.production.example` : bloc `APSYS_LEGACY_DB_*` (désactivé par
      défaut) + limites d'import explicites (taille/lignes/TTL) ;
    - `docker-compose.yml` + `.env.backup.example` : dump quotidien Legacy
      ajouté au service `apsys-backup` (même schéma que le dump archive :
      hôte partagé `db`, compte/base dédiés) — testé (`docker compose config
      --quiet` = exit 0).
  - **⚠️ Gap pré-existant repéré EN PASSANT** (hors périmètre de cette
    mission, **signalé séparément via tâche indépendante**, pas corrigé ici) :
    le service `apsys-backup` ne dumpait **jamais** la base **portail**
    malgré des droits SQL déjà accordés au compte de sauvegarde
    (`GRANT SELECT ON apsys_qr_portal.*`, §7d du script de provisionnement)
    et une doc (`SQL_PRIVILEGES_MODEL.md`) qui laissait croire le dump actif —
    le script bash du service ne contenait aucune commande `mariadb-dump`
    pour le portail. Corrigé pour Legacy dans ce lot (dump réellement câblé,
    pas seulement les droits SQL) ; la même correction pour le portail est
    proposée comme tâche indépendante (spawn_task).
  - **Smoke navigateur** (environnement réel : conteneur MariaDB éphémère +
    `uvicorn` local, PAS les fixtures pytest — preuve indépendante) : les
    3 parcours du brief vérifiés de bout en bout :
    1. **Import catalogue** → `SMK001` créée → visible immédiatement au
       Référentiel (carte de référence + aperçu de fiche) ;
    2. **Import Legacy multi-feuilles** (classeur 2 feuilles, dont une
       utilitaire `INDEX` non pré-cochée) → analyse → sélection → import →
       recherche (`LEG001` trouvé) → détail (toutes colonnes) → signalement
       → **visible dans « Signalements utilisateurs »** avec le contexte
       exact (jeu de données, feuille) relu depuis la base (correctif anti-
       forgeage du Lot 4C confirmé fonctionnel en conditions réelles) ;
    3. **Export XLS filtré** (Lot 3) : produit hors-filtre absent du fichier
       téléchargé (vérifié par grep), colonnes = colonnes affichées à
       l'écran ; **vue imprimable** filtrée également vérifiée.
    Environnement smoke entièrement nettoyé après usage (conteneur Docker
    supprimé, `launch.json` local non committé — contenait des secrets de
    test).
  - Ruff propre (`app/`, `tests/`, `scripts/`). Bump 1.12.0 → **1.13.0**.
    **Suite complète : 824 passed, 1 échec flaky non lié**
    (`test_portal_repositories.py::test_grant_concurrence_reelle_un_seul_gagnant`
    — deadlock MariaDB explicite sous charge threads réelle, **même test déjà
    signalé flaky à la revue Lot 4D** ; ré-exécuté seul → vert ; `git diff
    --stat` sur les fichiers portail = vide, zéro lien avec ce lot ; candidat
    de stabilisation C7 déjà noté par le coordinateur, hors périmètre import/
    export). **Mission COMPLÈTE — prête pour PR** après revue de ce dernier lot.

- **2026-07-16 — Revue Lot 4D (coordinateur, Fable 5)** : ✅ APPROUVÉ sans correctif.
  Suppression chirurgicale conforme : `grep products/import` vide dans `app/`,
  `git diff app/api/` = **zéro ligne**, `importer_produits` conservé (partagé
  avec `POST /api/mobile/csv/import` — bonne trouvaille du grep préalable),
  `CsvParser`/`save_scan_item` intacts, registre de raccourcis nettoyé avec
  filtrage silencieux des préférences persistées. Re-vérifié : 17 tests verts
  (7 retrait + contrat mobile + save_scan_item + le test portail signalé flaky,
  vert ici → flakiness confirmée, PAS une régression ; sa stabilisation =
  candidat C7). Ruff propre, bump 1.12.0 complet. Feu vert Lot 5 (dernier lot).

- **2026-07-16 — Lot 4D (Sonnet 5)** : retrait de l'import CSV production côté
  web (D-retrait) — l'onglet Produits n'a plus d'import ; le besoin réel est
  couvert par le catalogue (4A) et la base Legacy (4B/4C). Commit `f7e95fe`
  v1.12.0.
  - `app/web/routes/product.py` : retrait `GET`+`POST /products/import`
    (→ **404** vérifié GET+POST, y compris pour un rôle ex-autorisé) ; imports
    `ProductImportService`/`importer_produits` nettoyés (inspection ligne à
    ligne de chaque symbole avant suppression — `ProductLogger`/
    `CategoryRepository`/`RolePolicy` gardés, utilisés ailleurs dans le fichier).
  - `product/import.html` supprimé ; bouton « Importer CSV » retiré de
    `product/list.html` ; entrée `"products/import"` retirée du mapping de
    redirection PHP historique (`home.py` — `?r=products/import` retombe
    proprement sur `/`, 308 vérifié) ; clé `products.import` retirée du
    **registre de raccourcis** (`shortcuts.py`) — une préférence utilisateur
    déjà persistée sur cette clé disparaît **silencieusement** (filtrage
    existant du registre, `is_allowed`/`validate_preferences`), zéro
    exception, testé explicitement.
  - **Conservé intact, zéro fichier `app/api/` modifié** : `ProductImportService`,
    `save_scan_item`, `CsvParser` (toujours utilisé par le service), et
    `importer_produits` (couche application, **appelé par
    `POST /api/mobile/csv/import`** — trouvaille du grep préalable : cette
    fonction est partagée web/API, donc gardée dans
    `app/application/product/produits.py`, seul son import dans la route web
    supprimée). `git diff --stat -- app/api/` confirmé vide.
  - 7 tests dédiés (`tests/test_products_import_removed.py`) : 404 GET+POST,
    bouton absent, redirection PHP gracieuse, clé retirée du registre,
    préférence persistée filtrée sans erreur, symboles API mobile présents.
    Suite API mobile (33 tests) + `test_save_scan_item_reference.py` rejoués
    verts en ciblé avant la suite complète.
  - **Suite complète : 815 passed, 1 échec** — `test_portal_repositories.py::
    test_grant_concurrence_reelle_un_seul_gagnant` (race condition, sensible à
    la charge), **flaky confirmé** : ré-exécuté seul → vert ; `git diff --stat`
    sur les fichiers portail = vide (zéro lien avec ce lot). Ruff propre. Bump
    1.11.0 → **1.12.0**. Prêt pour revue coordinateur.

- **2026-07-16 — Revue Lot 4C (coordinateur, Fable 5)** : ✅ APPROUVÉ avec 1 correctif
  appliqué par le coordinateur. Conforme au brief : lecture seule réelle (guards
  `SCAN_ROLES` sur les 3 routes, écriture Legacy restée superadmin, test 403
  opérateur avec CSRF valide), colonnes dynamiques par feuille + clés `data`
  supplémentaires affichées (zéro cellule cachée), signalement via `signaler_bug`
  existant SANS nouvelle table (base principale, jamais la base Legacy).
  **Correctif de revue (anticipe le critère C6 « aucune injection de contexte ») :**
  le contexte du signalement (n° série/référence/jeu/feuille) venait de champs
  cachés du FORMULAIRE → désormais relu EN BASE depuis `row_id`
  (`legacy_consult.py` + `row_detail.html`) ; un client ne peut plus forger un
  contexte mensonger. Re-vérifié : 10 tests verts après correctif, ruff propre.
  Choix « recherche sur colonnes indexées seulement » VALIDÉ (perf ; plein-texte
  sur `data` JSON = candidat C6/Mission E si besoin réel). Feu vert Lot 4D.

- **2026-07-16 — Lot 4C (Sonnet 5)** : consultation de l'historique Legacy
  (lecture seule, **tous rôles connectés** `SCAN_ROLES`) + signalement d'erreur
  branché sur le journal des bugs **existant** (P4). Commit `52b8d31` v1.11.0.
  **Suite complète verte : 809 passed, 0 échec** (+10 tests 4C).
  - Page `GET /legacy` : recherche paginée (serial/réf/désignation/client
    **indexés**), filtres **jeu de données + feuille**, **colonnes dynamiques** =
    entêtes exactes de la feuille (valeurs depuis `data` JSON) quand jeu+feuille
    sélectionnés, sinon colonnes de base (série/réf/désignation/client/feuille/
    jeu). Pagination façon Lot 2. Vue détail `GET /legacy/rows/{id}` = toutes les
    colonnes (ordre entêtes + clés `data` supplémentaires, jamais de cellule
    cachée).
  - Signalement `POST /legacy/report-error` (`SCAN_ROLES`, CSRF) : **réutilise**
    `signaler_bug` (aucune table ni page de traitement créée — le superadmin
    traite dans `/admin/user-bug-reports` existant) ; la description est
    préfixée du **contexte** (jeu, feuille, n° série, référence). Écrit dans la
    base **principale** (`user_bug_reports`), **jamais** dans la base Legacy.
  - Repository : `search_rows`/`count_search` (colonnes indexées + filtres
    jeu/feuille) + `get_row`. Nav « Historique Legacy » tous rôles (`base.html`) ;
    lien « Gérer les imports » (écriture) admin seulement ; écriture Legacy
    (import/remplacement/suppression) **reste superadmin** (Lot 4B).
  - 10 tests (`tests/test_legacy_consult.py`) : recherche serial/référence +
    filtre feuille, `get_row` fidèle, consultation opérateur, colonnes
    dynamiques, détail, signalement opérateur → **entrée `user_bug_reports`
    créée** (compte main DB), description requise, opérateur **sans** bouton
    d'admin, POST d'écriture Legacy opérateur → **403** (CSRF valide fourni pour
    isoler le refus de rôle). Ruff propre. Prêt pour revue coordinateur.
  - Note : recherche sur les colonnes **indexées** seulement (pas de LIKE sur le
    `data` JSON complet — perf ; les 4 champs indexés couvrent série/réf/client/
    désignation). Choix à valider en revue si une recherche « plein texte » sur
    toutes les colonnes du fichier devient nécessaire (C6/Mission E).

- **2026-07-16 — Revue Lot 4B (coordinateur, Fable 5)** : ✅ APPROUVÉ sans correctif.
  Le lot le plus lourd de la mission, livré avec les 4 amendements intégrés (chacun
  son commit correctif — exemplaire). Contre-vérifications indépendantes :
  (1) **Test d'acceptation sur les 3 classeurs RÉELS du PO : PASSÉ** —
  TP470N&472N détectée (8 051 lignes, `Serial Number`), TP470B&472B (2 264),
  **total 37 422 lignes** (fourchette prédite ~37 500), 38+7+2 feuilles détectées,
  feuilles utilitaires non pré-cochées ; (2) **fidélité verbatim** : `'KAISER '`
  conservé avec son espace final, entêtes ligne 2, dates lisibles ;
  (3) **isolation** : zéro référence aux modèles de la base principale dans tout
  le code legacy, `alembic/versions` INTACT (0021 toujours libre pour le RBAC),
  chaîne `alembic/legacy` 0001 dédiée ; (4) guards `("superadmin",)` + CSRF sur
  les 3 POST, transactions atomiques par `engine.begin()` dans le repository
  legacy (session dédiée, pas de commit en présentation) ; (5) 42 tests re-joués
  verts (24 legacy + 18 catalogue/parseur partagé), ruff propre, bump 1.10.0
  complet. Décision staging validée (table `legacy_upload_staging` token+TTL,
  compatible conteneur read-only). ℹ️ À suivre (non bloquant) : analyse du
  classeur 7,1 Mo passée de 46 s à 75 s avec la règle d'entêtes dense + verbatim —
  acceptable pour un import superadmin, à surveiller au C6. Feu vert Lot 4C.

- **2026-07-16 — Lot 4B (Opus 4.8)** : base Legacy séparée `apsys_qr_legacy` +
  import Excel **multi-feuilles en 2 temps** (D6-legacy socle). Commit `c5f4eda`
  v1.10.0. **Suite complète verte : 796 passed, 0 échec** (30 min, 3 modules
  testcontainers MariaDB : portal + legacy migrations + legacy import).
  - **⚠️ 2 amendements reçus EN COURS de lot** (via le PO/coordinateur), traités
    avant tout commit — rien de figé prématurément :
    1. **Préparation Mission E** : `serial` NORMALISÉ (`normalize_serial`) +
       `client` extrait+indexé **dès la migration 0001** (clé du futur miroir
       public Legacy rattaché au portail). Appliqué.
    4. **Bug entêtes RÉEL** (test à blanc coordinateur sur les 3 classeurs du PO,
       docs `ebf26e5` → **correctif `7e5c68d`**) : sur `TP470*/TP472*`, des
       cellules parasites `T4` (cols 18-22) en **ligne 1** étaient prises pour
       entêtes → ~**10 300 produits perdus**. Règle corrigée : entêtes = **ligne
       la plus dense parmi les ~10 premières lignes non vides** (égalité → la
       1re) ; les lignes non vides au-dessus = décor (ignorées, `header_row`
       affiché). Reco UX appliquée : feuille à 0 ligne **non pré-cochée**
       (`5915908`/`ebf26e5` mentionnaient aussi `INDEX` à décocher manuellement —
       alias `sn` légitime, laissé au PO). Test dédié bug T4 ajouté.
    3. **Garantie « ZÉRO PERTE »** (principe directeur PO normatif, docs
       `5915908`, reçu après le 1er commit du lot → **correctif `b8ed9c9`** avant
       revue) : colonne **sans entête mais avec données → entête synthétique
       `colonne_N`** (plus jamais ignorée) ; valeurs `data` **verbatim** (espace
       final significatif « KAISER » conservé ; `_cell_text` strippé réservé à
       `parse()`/Lot 4A) ; **coupure de lecture affichée** à l'analyse (plafond
       `max_rows` → « coupée à la ligne N », jamais silencieuse ; l'arrêt
       anti-lignes-fantômes reste une fin de données normale) ; **ligne d'entêtes
       retenue affichée** (décor au-dessus visible, exception #5) ; test
       d'acceptation de **fidélité cellule à cellule**. `read_sheet` renvoie
       désormais un `SheetReadResult`.
    2. **ANNEXE_FICHIERS_LEGACY_REELS.md** (structure réelle des 3 fichiers PO) :
       refonte **complète** du modèle et du parseur — `.xlsx` ET `.xlsm` ;
       entête = 1re ligne **non vide** (ligne 2 chez INNLED) ; entêtes aplaties
       (`Serial\n Number`) ; **lignes fantômes** bornées (plage Excel gonflée à
       ~1M) ; **multi-feuilles** (1 feuille = 1 modèle) ; colonne `sheet`
       indexée + `headers` **par feuille** ; **import 2 temps** (analyse →
       cases à cocher par feuille, pré-cochage si n° série détecté → validation)
       avec **stockage temporaire serveur** entre les 2 étapes (**décision PO** :
       table `legacy_upload_staging` keyée par token + TTL — pas de FS,
       compatible conteneur `read_only`) ; alias n° série élargis (`SN/Base`,
       `SN/Plate`…), n° secondaires (`SN/Cell1..3`) conservés dans `data` ;
       limite d'upload dédiée (30 Mo). Tout refait et testé.
  - **Pattern portail transposé** : `legacy_db.py` (moteur mis en cache /
    feature flag) ; chaîne **`alembic/legacy`** (0001, `target_metadata=None`,
    SQL explicite) ; runner `scripts/legacy_migrate.py` ; `validate_legacy_schema`
    + `REQUIRED_LEGACY_TABLES` (3 tables) ; `app/main.py` valide au boot **si
    configurée** (prod). **AUCUNE migration base principale** (0021 réservé RBAC).
  - **Couches** : repository SQL `SqlLegacyImportRepository` (paquet séparé
    `legacy_repositories/`, transactions atomiques, staging) ; application
    `app/application/legacy/` (analyse multi-feuilles + import/remplacement/
    suppression + extraction) ; routes minces `legacy_admin.py`
    (`("superadmin",)`, CSRF, 2 POST analyze/confirm). Parseur `ExcelParser`
    étendu (générique) **sans toucher `parse()`** (Lot 4A) ; `read_rows`
    (mono-feuille, ajouté puis rendu caduc par l'annexe) **retiré** ; méthode
    `sheet_headers` inutilisée retirée (zéro code mort).
  - **Interdits respectés** : aucune FK/jointure/écran commun avec la production ;
    l'import n'écrit QUE dans `apsys_qr_legacy` ; API mobile intouchée.
  - Déploiement : service compose `legacy-migrate` + `.env.legacy-migrate.example`
    (doc ops NAS complète au Lot 5). `uv.lock` = simple bump (openpyxl déjà en
    place depuis 4A). Ruff propre. Prêt pour revue coordinateur.
  - Smoke : analyse multi-feuilles vérifiée (entête ligne 2 détectée, feuille
    `INDEX` non pré-cochée, accents préservés) ; état neutre sans base OK ;
    flux 2 temps analyse→validation prouvé bout en bout sur MariaDB réel.

- **2026-07-16 — Revue Lot 4A (coordinateur, Fable 5)** : ✅ APPROUVÉ sans correctif.
  (1) Réutilisation réelle des règles du référentiel : `ReferenceRepository.add`
  re-vérifie lui-même l'unicité (code unique dans TOUT le catalogue, docstring du
  repo) → le pré-check `by_code` + le filet `created_ref is None` sont alignés,
  zéro duplication de règle ; (2) `ExcelParser` vraiment générique (aucune logique
  catalogue, read_only, entêtes normalisées) → réutilisable tel quel au 4B ;
  (3) transaction portée par la couche application (commit si ≥1 création,
  rollback sinon — garde-fou vague3 respecté), route mince, CSRF avant rôle,
  guard `("superadmin",)` GET+POST, borne `csv_max_bytes`, xlsx corrompu géré ;
  (4) openpyxl en dépendance principale avec note de déploiement dans pyproject ;
  `uv.lock` désormais TRACKÉ (1er commit — accepté : reproductibilité des builds).
  Re-vérifié empiriquement : 30 passed (18 nouveaux + 12 non-régression
  références), ruff propre, bump 1.9.0 complet. Feu vert Lot 4B.

- **2026-07-16 — Lot 4A (Sonnet 5)** : import catalogue — un fichier CSV/XLSX crée
  les références manquantes dans les sous-ensembles **existants** du référentiel
  (D4-cat). Réservé au superadmin (D5).
  - Domaine : `ExcelParser` (`app/domain/services/excel_parser.py`) et
    `GenericCsvParser` (`generic_csv_parser.py`) — parseurs **purs et génériques**
    (entêtes normalisées -> dict, AUCUNE logique catalogue) ; `.xlsx` en
    `read_only` (openpyxl, nouvelle dépendance `pyproject.toml`+`uv.lock`).
    Gardés génériques exprès (brief 4A) pour être réutilisés tels quels au Lot 4B.
  - Application : `importer_references_catalogue`
    (`app/application/catalogue/references_import.py`) — traite chaque ligne
    (créée / déjà présente / rejetée) en appelant **directement**
    `ReferenceRepository.add`/`.by_code` (mêmes règles d'unicité que le
    référentiel manuel, zéro duplication — pas d'escalade Opus nécessaire, le
    repo expose déjà la primitive par-référence adéquate). Sous-ensemble résolu
    par nom (contrainte UNIQUE existante sur `Category.nom`, donc pas
    d'ambiguïté) ; jamais de création de famille/sous-ensemble ; une référence
    déjà présente n'est **jamais** modifiée (désignation conservée) ; doublon
    fichier rejeté après la 1re occurrence ; commit unique si ≥1 création,
    rollback sinon.
  - Routes minces `GET`+`POST /products/references/import`
    (`app/web/routes/referentiel.py`, guard `("superadmin",)` — pas `ADMIN_ROLES`,
    conforme D5) : upload (CSV ou XLSX selon extension), récap complet
    créées/présentes/rejetées avec motif par ligne. Réutilise
    `settings.csv_max_bytes`.
  - `product/references_import.html` (formulaire + modal récap, même famille
    visuelle que l'import CSV produit existant) ; `product/attributes.html` :
    bouton d'accès affiché **uniquement** si `user.role == "superadmin"`.
  - 18 tests dédiés (`tests/test_catalog_import.py`) : parseurs (entêtes,
    cellules vides/numériques, BOM/délimiteur), les 4 issues par ligne
    (créée/présente/rejetée/doublon), non-écrasement désignation existante,
    aucune création de sous-ensemble, droits (admin → 403 **avec CSRF valide**
    pour isoler du refus CSRF — la garde vérifie le jeton avant le rôle, comme
    le reste de `referentiel.py` ; superadmin → 200), lien UI masqué pour
    l'admin, CSV et XLSX bout en bout, extension non supportée rejetée.
  - ⚠️ Piège rencontré (documenté pour la suite) : `uv sync` (sans `--extra dev`)
    **désinstalle** les dépendances dev (pytest/ruff/testcontainers) — toujours
    `uv sync --extra dev` dans ce worktree.
  - **Suite complète verte : 775 passed, 0 échec** (24 min, testcontainers
    MariaDB). `ruff check app/ tests/…` propre. Smoke manuel (dump HTML du
    récap) : ligne créée, ligne rejetée « Code de référence manquant », ligne
    rejetée « Sous-ensemble « X » introuvable » — tous corrects. Bump 1.8.0 →
    **1.9.0** (pyproject + `__init__` + CHANGELOG). `uv.lock` commité cette fois
    (dépendance réellement ajoutée, contrairement aux lots précédents où il
    restait un artefact local hors-périmètre). Commit `7556fd2`. Prêt pour
    revue coordinateur.

- **2026-07-16 — Revue Lot 3 (coordinateur, Fable 5)** : ✅ APPROUVÉ sans correctif.
  Points contrôlés : (1) exactitude des filtres — l'itérateur réutilise
  `_active_search_criteria` (@staticmethod, appel non-lié correct) = la MÊME source
  que la page, pas une réimplémentation ; (2) streaming réel — lecture par lots
  LIMIT/OFFSET + `expunge` + enrichissement tamponné à 500, prouvé par le test
  « générateur paresseux » ; (3) colonnes = config utilisateur via
  `TableColumnLayoutRepository` (source unique écran/export/impression) ; (4) refactor
  `serial.py` → primitives partagées `xls_export.py` sans changement de comportement
  (test_export_streaming vert) ; (5) guards `ADMIN_ROLES`, borne print 5000, JS
  externe (CSP) ; (6) `list.html` : ancien « Export actifs XLS » (/serials/export)
  remplacé, les 2 nouveaux boutons portent les filtres courants. Re-vérifié
  empiriquement : 21 passed (9 nouveaux + streaming + séries), ruff propre, bump
  1.8.0 complet. Feu vert Lot 4A.

- **2026-07-16 — Lot 3 (Opus 4.8)** : export XLS + vue imprimable de la **vue
  produits filtrée** (mêmes filtres + colonnes utilisateur qu'à l'écran).
  - Domaine : `ProductRepository.export_active_filtered_iter` (itérateur filtré
    **par lots**, réutilise `_active_search_criteria`, forme identique à
    `active_list` — enrichissement Réf/Désignation + valeurs perso possibles).
  - Présentation partagée : primitives XLS (échappement + enveloppe HTML +
    streaming) extraites dans `app/web/routes/xls_export.py` ; **serial.py
    refactoré pour les réutiliser (zéro duplication)** — sortie **byte-identique**
    (seules les frontières de chunk changent), comportement séries inchangé.
  - Application : `app/application/product_export.py` (colonnes visibles via
    `TableColumnLayoutRepository`, mise en forme cellules par `kind`, exclusion
    « Action », enrichissement **par lot** → mémoire bornée, streaming +
    matérialisation impression).
  - Routes minces : `GET /products/export` (streaming, `ADMIN_ROLES`) +
    `GET /products/print` (page épurée autonome, borne 5000 lignes, décision Q2).
  - `product/print.html` + `static/js/product-print.js` (bouton Imprimer → JS
    **externe** car CSP `script-src 'self'` interdit l'inline) + `@media print`.
  - `list.html` : « Export XLS » + « Imprimer » portant les filtres courants,
    remplacent l'ancien « Export actifs XLS » (qui ignorait les filtres, → tout).
  - 9 tests dédiés (droits admin 403, filtres q/famille/sous-ensemble/référence,
    colonnes utilisateur + champ perso masqué, enrichissement réf, exclusion
    « Action », export = **générateur paresseux**, impression + troncature).
  - **Suite complète verte : 745 passed, 12 skipped, 0 échec** (27 min,
    testcontainers MariaDB). `ruff check app/ tests/…` propre. Rendu de la vue
    imprimable inspecté (entêtes sans « Action », réf enrichie, tri
    antichronologique). Bump 1.7.0 → **1.8.0** (pyproject + __init__ + CHANGELOG).
    Commit `87c1c7d`. Prêt pour revue coordinateur.
  - ⚠️ Note pivot v4 : le Lot 3 (D3) n'est pas affecté par le pivot ; il portait
    déjà sur l'onglet Produits **production** (export/impression), pas sur l'import.

- **2026-07-16 (après-midi) — PIVOT v4 (coordinateur, Fable 5, sur recadrage PO)** :
  l'import production (ancien Lot 4) ne répondait pas au besoin réel. Nouvelle cible :
  **4A** import catalogue (créer réf+désignations, superadmin), **4B** base MySQL
  séparée `apsys_qr_legacy` (pattern portail, chaîne `alembic/legacy`, imports Excel
  par jeu de données gérés superadmin), **4C** consultation tous rôles + bouton
  « signaler une erreur » branché sur le journal des bugs existant, **4D** retrait de
  l'import production (⚠️ `save_scan_item` reste — API mobile). Fiche v4 + briefs v4
  réécrits. Lots 1-3 non affectés (3 en cours au moment du pivot).

- **2026-07-16 — Revue Lot 2 (coordinateur, Fable 5)** : ✅ APPROUVÉ sans correctif.
  Diff conforme au brief : repo pur (`count_all`/`list_paginated`), route mince
  read-only guardée `ADMIN_ROLES`, pagination bornée (page clampée 1..total_pages),
  routes `labels`/`export` existantes NON modifiées, formulaire « nom produit »
  fidèle au comportement Générer (datalist familles + saisie libre, param `produit`
  conforme à la signature de la route). Cohérence droits vérifiée :
  `find_for_export` autorise tout admin/superadmin → aucun 404 surprise depuis la
  page (elle-même ADMIN_ROLES). Bump complet (pyproject + __init__ + CHANGELOG,
  leçon Lot 1 appliquée). Re-vérifié empiriquement : 9 passed (5 nouveaux + 4
  non-régression), ruff propre. Au passage : comparaison de rôles en dur dans
  `find_for_export` (couche domaine) ajoutée aux pièges de la fiche RBAC. Feu vert Lot 3.

- **2026-07-16 — Lot 2 (Sonnet 5)** : nouvelle route `GET /serials/generations`
  (`ADMIN_ROLES`) + `SerialGenerationRepository.count_all`/`.list_paginated`
  (tri `created_at desc, id desc`) + template `serial/generations.html`
  (famille visuelle imitée : `ds-panel`/`ds-table` de `logistique/delivery_notes.html`,
  pager `pg-pager` de `quality/passed.html`) + lien d'accès dans l'en-tête de
  `generate.html`. Routes `labels`/`export` par génération réutilisées
  **sans modification**. 5 tests dédiés (guard rôle 403, état vide, contenu,
  tri antichronologique, pagination 51 générations → 2 pages) + non-régression
  `test_serials_generate_route.py` (4/4). **Suite complète verte : 707 passed,
  41 skipped, 0 échec** (22 min, testcontainers MariaDB). `ruff check` propre
  sur les fichiers modifiés (baseline projet = 4 erreurs pré-existantes dans
  `docs/`, hors périmètre). Commit `f744480` v1.7.0. Prêt pour revue coordinateur.

- **2026-07-16 — Revue Lot 1 (coordinateur, Fable 5)** : ✅ APPROUVÉ avec 1 correctif.
  Diff conforme (2 ancres `/serials/export` retirées de `generate.html` seul ;
  `manage.html`, `/serials/export-last` et la route intacts). Oubli corrigé par le
  coordinateur : `app/__init__.py` resté à 1.6.3 → 1.6.4 (c'est LA version affichée
  UI/API/journal des bugs — rappel exécuteurs : le bump = pyproject **+ __init__.py**
  + CHANGELOG). Vérifié : parse Jinja du template, `tests/test_serials_generate_route.py`
  4 passed (env uv + testcontainers opérationnel dans le worktree). Feu vert Lot 2.

- **2026-07-16 — Lot 1 (Haiku 4.5)** : suppression des 2 ancres `/serials/export` de
  `app/templates/serial/generate.html`. Zéro back. Commit `cf162c5` v1.6.4.
  Vérif : manage.html exporte toujours (lignes 19, 23), route inchangée.
  Prêt pour revue coordinateur.

- **2026-07-16 — Lot 0 (coordinateur, Fable 5)** : worktree `D:/feat-import-export`
  créé depuis `origin/main` @ `7cf500b` (v1.6.3). Fiche mission v3 (D5 ajouté,
  décisions Q1-Q6 actées par le PO), briefs des lots 1-5, et fiche de la mission
  suivante `MISSION_ROLES_PERSONNALISABLES.md` committées. État de l'existant
  re-vérifié contre `origin/main` : périmètre intact malgré le merge du portail
  client (PR #41/#42/#43).
