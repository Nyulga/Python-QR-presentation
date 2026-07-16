# BRIEFS EXÉCUTEURS — Mission Import/Export produits & Legacy DB (v4)

> Un brief = une session exécuteur autonome. Prompt de lancement suggéré au PO :
> « Tu es l'exécuteur du **Lot N** de la mission import/export. Travaille dans
> `D:/feat-import-export` (branche `feat/import-export-produits`). Lis `SKILL.md`,
> `docs/ai/missions/MISSION_IMPORT_EXPORT_PRODUITS_WEB.md`, ton brief dans
> `docs/ai/missions/BRIEFS_LOTS_IMPORT_EXPORT.md` et le STATUS. Exécute uniquement
> ton lot, puis mets à jour le STATUS. »
>
> Commun à tous les lots : lots **séquentiels** (ne pas commencer si le lot précédent
> n'est pas « revu coordinateur » dans le STATUS) ; couches respectées (routes minces,
> écritures via `app/application/`, parsing en service domaine pur) ; docstrings FR ;
> `ruff check` + pytest verts ; bump minor + CHANGELOG **(pyproject + `app/__init__.py`
> + CHANGELOG — les trois)** ; ne pas toucher au périmètre des autres lots ni à l'app
> mobile. Env de test : `uv sync --extra dev` puis `uv run pytest` (testcontainers).
>
> ⚠️ v4 : les anciens briefs Lot 4 (4a-4e) et Lot 5 v3 sont CADUQUES (pivot PO
> 2026-07-16 — voir fiche §1). Lots 1-2 livrés, conservés ci-dessous pour mémoire.

---

## Lot 1 — Retrait du bouton « Export complet » ✅ livré v1.6.4 (revu)

Voir STATUS. 2 ancres `/serials/export` retirées de `generate.html` uniquement.

## Lot 2 — Historique des générations de séries ✅ livré v1.7.0 (revu)

Voir STATUS. Page `GET /serials/generations` paginée, routes PDF/XLS existantes
réutilisées sans modification.

## Lot 3 — Export XLS + impression de la vue filtrée (Opus 4.8 · effort high)

**But** : depuis la page Produits filtrée, exporter en XLS ou imprimer EXACTEMENT ce
qu'on voit (mêmes filtres, mêmes colonnes).

- Nouvelle route `GET /products/export` (guard `ADMIN_ROLES`) reprenant les paramètres
  de filtre de `GET /products` : `q`, `product_family`, `product_type`, `reference`
  (décision Q1 : PAS de nouveaux filtres).
- Réutiliser l'infra streaming : `_xls_stream`/`_xls_response` (`serial.py` — à extraire
  dans un module partagé si besoin, sans dupliquer) + une variante filtrée de
  `ProductRepository.export_rows_iter` (itérateur, RIEN en mémoire — audit A02).
- Colonnes de l'export = **colonnes configurées de l'utilisateur** (même source que
  l'affichage de `product/list.html`).
- Impression (décision Q2) : vue imprimable navigateur — page épurée de la même
  sélection complète (sans pagination) + CSS `@media print`, bouton « Imprimer » → Ctrl-P.
- Dans `product/list.html` : remplacer le bouton « Export actifs XLS »
  (→ `/serials/export`) par ce nouvel export filtré + le bouton Imprimer.
- **Acceptation** : l'export respecte chaque filtre (tests), colonnes = config
  utilisateur, streaming vérifié, vue print lisible. Bump minor + CHANGELOG.

## Lot 4A — Import catalogue : créer références + désignations (Sonnet 5 · medium)

**But** : un fichier CSV/XLSX crée les références manquantes (avec désignation) dans
les sous-ensembles concernés du Référentiel. C'est le besoin réel du PO (D4-cat).

- **`ExcelParser`** : nouveau service domaine pur (`app/domain/services/`), frère de
  `CsvParser` avec interface commune (il produit la même forme de dicts) ; openpyxl
  en `read_only`, `.xlsx` seul, 1re feuille, 1re ligne = entêtes. Dépendance
  `openpyxl` ajoutée à `pyproject.toml` (+ `uv lock`). Limite de taille réutilisée.
  ⚠️ Ce parseur resservira au Lot 4B — le garder générique (aucune logique catalogue
  dedans).
- Page d'import dans le **Référentiel**, guard **`("superadmin",)`** (D5) : upload
  CSV/XLSX à colonnes `sous_ensemble` (ou `famille` + `sous_ensemble`), `reference`,
  `designation` + alias FR/EN (`sous-ensemble`, `référence`, `désignation`…).
- Traitement par ligne, via la couche `app/application/` en réutilisant le service de
  création de référence du référentiel existant (unicité/validation : NE PAS dupliquer
  les règles — les appeler) :
  - sous-ensemble introuvable → ligne rejetée (message clair) ; l'import ne crée
    JAMAIS de famille/sous-ensemble ;
  - référence déjà présente → « déjà présente », désignation NON modifiée ;
  - doublon dans le fichier → rejeté « doublon fichier » ;
  - sinon → référence créée avec sa désignation.
- Récap complet à l'écran (créées / déjà présentes / rejetées + motif par ligne).
- **Acceptation** : tests parseur Excel (unitaires purs) + import catalogue (les 4
  issues par ligne) + droits (admin → 403, superadmin → OK) + lien UI visible
  superadmin seulement. Bump minor + CHANGELOG.

## Lot 4B — Legacy DB : base séparée + imports Excel gérés par fichier (Opus 4.8 · high)

> ⚠️ **AMENDEMENT MAJEUR 2026-07-16 (2e) — LIRE `ANNEXE_FICHIERS_LEGACY_REELS.md`
> AVANT de figer modèle et parseur.** Les fichiers réels du PO ont été inspectés :
> format **.xlsm** à accepter, **multi-feuilles avec sélection** (2 temps),
> entêtes en ligne 2 (détection 1re ligne non vide), entêtes multi-lignes à
> aplatir, alias du n° de série (`SN/Base`…), lignes fantômes (feuilles à 1M de
> lignes — arrêt après 100 vides consécutives + plafond), colonne `sheet` indexée
> + entêtes par feuille, limite d'upload dédiée (~30 Mo). Les 8 points normatifs
> de l'annexe font partie des critères d'acceptation du lot.

**But** : une base MySQL séparée `apsys_qr_legacy` reçoit les fichiers Excel
historiques, importés et gérés exclusivement par le superadmin.

- **Transposer le pattern portail client** (précédent complet dans le dépôt : base
  dédiée, `app/domain/portal_db.py`, chaîne `alembic/portal`, service compose, envs,
  `docs/database/PORTAL_CLIENT_OPERATIONS.md`) :
  - connexion/session `legacy_db.py` (env dédiées, fail-safe si base absente :
    l'app intranet doit démarrer même sans Legacy configurée — feature flag) ;
  - chaîne **`alembic/legacy`** avec migration 0001 (⚠️ ne RIEN ajouter à
    `alembic/versions` — 0021 réservé mission RBAC) ;
  - compose : service migrate legacy + variables ; `.env.legacy*.example`.
- Modèle (migration legacy 0001) :
  - `legacy_imports` : id, `name` (nom du jeu de données saisi), `filename`,
    `imported_at`, `imported_by_username`, `row_count`, `headers` (JSON, entêtes
    ordonnées du fichier) ;
  - `legacy_rows` : id, `import_id` FK CASCADE, `serial` / `reference` /
    `designation` / **`client`** (extraits si les colonnes existent — alias FR/EN —,
    **indexés** pour la recherche ; `serial` normalisé via `normalize_serial` pour
    permettre une recherche exacte fiable), `data` JSON (LA ligne complète, toutes
    colonnes du fichier telles quelles).
    ⚠️ **Amendement 2026-07-16 (préparation Mission E)** : la colonne `client`
    extraite+indexée et le `serial` normalisé sont OBLIGATOIRES dès la migration
    legacy 0001 — le PO prévoit à terme un miroir public Legacy rattaché aux
    entreprises du portail client avec recherche manuelle par n° de série ;
    ces deux colonnes sont la clé du rattachement futur. Rien d'autre du besoin
    portail n'entre dans ce lot.
- Écrans superadmin (guard `("superadmin",)`, D5) :
  - upload : nom du jeu de données + fichier `.xlsx` (réutilise `ExcelParser` du 4A) ;
  - liste des imports (nom, fichier, date, auteur, nb lignes) ;
  - **remplacement** d'un import (nouveau fichier, mêmes métadonnées mises à jour) et
    **suppression** d'un import — avec confirmation ; P2 : chaque opération ne touche
    QUE le jeu de données visé.
- Écritures via `app/application/` (module legacy dédié) ; CSRF sur les POST ;
  opérations journalisées (`record_system_event` ou équivalent existant).
- **Interdit** : FK/jointure/écran commun avec la base principale ; import legacy
  n'écrit QUE dans `apsys_qr_legacy`.
- **Acceptation** : tests (import d'un xlsx hétérogène → rows+data JSON fidèles ;
  2 imports coexistent ; remplacement ne touche qu'un jeu ; suppression cascade ;
  droits admin → 403) ; l'app démarre sans base legacy configurée. Bump minor +
  CHANGELOG + note ops provisoire (finalisée Lot 5).

## Lot 4C — Consultation Legacy + signalement d'erreur (Sonnet 5 · medium)

**But** : tout utilisateur connecté consulte l'historique Legacy ; il peut signaler
une erreur sur un produit, qui atterrit dans le journal des bugs existant.

- Page « Historique Legacy » (guard `SCAN_ROLES`, **lecture seule**) : recherche
  (n° de série, référence, texte), filtres par jeu de données **et par feuille**
  (= modèle produit — cf. `ANNEXE_FICHIERS_LEGACY_REELS.md`), **colonnes
  dynamiques** = entêtes de la feuille (les valeurs viennent de `data` JSON),
  pagination (pattern Lot 2). Si plusieurs jeux/feuilles mélangés à l'écran :
  colonnes de base (n° série / référence / désignation / client / feuille / jeu)
  + détail par ligne.
- Vue détail d'une ligne (toutes les colonnes du fichier) + bouton
  **« Signaler une erreur »** → crée une entrée dans le système `user_bug_reports`
  EXISTANT (P4) avec contexte : jeu de données, n° de série, référence, page.
  Réutiliser le flux de signalement en place (l'app l'expose déjà à tout utilisateur
  connecté) — ne PAS créer de table ni de page de traitement : ça arrive dans la page
  superadmin existante.
- Menu/entrée de navigation visible pour tous les rôles connectés.
- **Acceptation** : tests (recherche par serial/référence ; colonnes dynamiques
  fidèles aux entêtes ; opérateur peut consulter ET signaler ; opérateur ne voit
  aucun bouton d'écriture ; POST d'écriture legacy en opérateur → 403). Bump minor +
  CHANGELOG.

## Lot 4D — Retrait de l'import production (Sonnet 5 · medium)

**But** : la page Produits n'a plus d'import ; rien d'autre ne change.

- Retirer : routes `GET`+`POST /products/import` (`app/web/routes/product.py`),
  template `product/import.html`, bouton de `product/list.html`, cible raccourci
  `"products/import"` de `home.py` (et toute entrée de raccourcis/menu associée),
  l'orchestration web d'import CSV dans `app/application/product/produits.py`,
  les tests web de l'import.
- **GARDER absolument** : `ProductImportService` + `save_scan_item`
  (`app/domain/services/product_import_service.py`) — **utilisés par l'API mobile**
  (`app/api/routes/product.py:203,222`). Aucun fichier `app/api/` ne doit changer.
- `CsvParser` : grep des usages restants — s'il ne sert plus qu'à l'import web
  supprimé, le retirer aussi (avec son test) ; s'il a d'autres usages, le laisser.
- Vérifier qu'aucun raccourci utilisateur persisté ne casse (la cible supprimée doit
  disparaître proprement des choix ; un raccourci existant pointant dessus → 404
  propre, pas de 500).
- **Acceptation** : `/products/import` → 404 ; suite API mobile intacte (tests
  `app/api` verts sans modification) ; grep `products/import` vide côté app (hors
  CHANGELOG/docs). Bump minor + CHANGELOG.

## Lot 5 — Tests + finitions + ops (Sonnet 5 · medium)

**But** : consolider et préparer le déploiement NAS.

- Couverture transverse manquante : cas limites `ExcelParser` (cellules vides, types
  date/nombre, feuille vide, fichier non-xlsx), import catalogue multi-sous-ensembles,
  legacy volumineux (pagination), droits D5 sur TOUTES les surfaces d'upload.
- CHANGELOG consolidé + bump final ; docstrings FR ; `ruff` global.
- **Doc ops** `docs/database/LEGACY_DB_OPERATIONS.md` (modèle :
  `PORTAL_CLIENT_OPERATIONS.md`) : provisioning `apsys_qr_legacy` sur le NAS,
  variables d'env, service compose, `migrate` legacy, **backup de la nouvelle base**,
  rappel « rebuild TOUTES les images avant migrate » (openpyxl). Mise à jour
  `docs/PROD_CHECKLIST.md`.
- Smoke navigateur : import catalogue → référence visible au Référentiel ; import
  legacy → consultation + signalement → visible page superadmin bugs ; export filtré
  Lot 3.
- **Acceptation** : suite complète verte, docs livrées, STATUS à jour, mission prête
  pour PR (le coordinateur ouvre la PR).
