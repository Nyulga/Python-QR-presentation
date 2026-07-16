# MISSION — Import/Export produits, historique d'impressions & Legacy DB (app web Python)

> **Fiche autonome — v4 (PIVOT PO 2026-07-16 après-midi).** Branche
> `feat/import-export-produits` basée sur `origin/main` @ `7cf500b` (v1.6.3).
> Référence de développement : `SKILL.md` racine.
> Coordination : session **coordinateur (Fable 5)** ; exécution par **sessions
> exécuteurs** dans le worktree `D:/feat-import-export`, un lot à la fois.
> Suivi : `STATUS_IMPORT_EXPORT_PRODUITS.md` · briefs : `BRIEFS_LOTS_IMPORT_EXPORT.md`.
>
> **Historique de la fiche** : v2 = cadrage initial ; v3 = GO PO + D5 superadmin ;
> **v4 = recadrage majeur du PO** : l'import « fusion non destructive dans la base de
> production » (ancien Lot 4 / D4) est **ABANDONNÉ avant démarrage**. Remplacé par :
> import **catalogue** (création de références), base **Legacy** séparée pour
> l'historique, et **retrait** de l'import production. Les Lots 0-3 (D1-D2-D3) sont
> inchangés — 0-2 livrés et revus, 3 en cours.

---

## 1. Demandes du PO

| # | Demande | État |
|---|---|---|
| **D1** | Supprimer le bouton « Export complet » de l'onglet Générer | ✅ Lot 1 livré (v1.6.4) |
| **D2** | Fenêtre dédiée « historique des impressions » de numéros de série (PDF étiquettes + XLS des générations passées) | ✅ Lot 2 livré (v1.7.0) |
| **D3** | Export XLS **ou** impression de la **vue filtrée** de l'onglet Produits | 🔄 Lot 3 en cours |
| **D4-cat** *(pivot 2026-07-16)* | L'import doit **créer les références + désignations** dans les **sous-ensembles concernés** (CSV et Excel) — c'était le besoin réel derrière l'ancien D4 | Lot 4A |
| **D6-legacy** *(pivot 2026-07-16)* | Les **numéros de série historiques** (anciens fichiers Excel) vont dans une **base séparée « Legacy DB »** : import Excel **superadmin uniquement**, **consultation seule** pour les autres rôles, **bouton « signaler une erreur »** sur chaque produit consulté | Lots 4B + 4C |
| **D-retrait** *(pivot 2026-07-16)* | L'import CSV actuel de la page Produits (affectation en masse dans la base de production) **est retiré** | Lot 4D |
| **D5** | Tout **import de fichier** est réservé au **superadmin** | S'applique aux imports catalogue (4A) et Legacy (4B) |

### Décisions PO actées (pivot 2026-07-16)

| # | Question | Décision |
|---|---|---|
| P1 | Où vivent les données Legacy ? | **Base MySQL physiquement séparée** (pattern portail client : base dédiée, chaîne Alembic dédiée, service compose dédié). |
| P2 | Ré-import d'un fichier Excel Legacy ? | **Par fichier, gérés** : chaque import = un jeu de données nommé (date, auteur, fichier) ; le superadmin liste, supprime ou remplace UN import sans toucher aux autres. |
| P3 | Import CSV production actuel ? | **Retiré** (la création de produits reste : scan, génération, mobile — inchangés). |
| P4 | Canal du bouton « signaler une erreur » Legacy ? | **Journal des bugs existant** (`user_bug_reports`, page de traitement superadmin déjà en place), avec le contexte du produit legacy. |

### Défauts coordinateur (annoncés, appliqués sauf contrordre)

- Import catalogue : une référence **déjà existante** est signalée « déjà présente » et
  **non modifiée** (sa désignation n'est pas écrasée) — pas d'écrasement silencieux.
- Nom de la base Legacy : **`apsys_qr_legacy`**.
- Consultation Legacy : **tous les rôles connectés** (SCAN_ROLES) ; écriture/gestion :
  superadmin. (Futures permissions RBAC : `legacy.consulter` / `legacy.administrer`.)
- Anciennes décisions toujours valables : Q2 impression = vue navigateur (Lot 3),
  Q6 Excel = `.xlsx` seul (openpyxl).
- Décisions caduques avec le pivot : Q4 (fusion non destructive), Q5 (champs par
  référence à l'import) — l'ancien Lot 4 (4a-4e v3) n'existe plus.

---

## 2. État de l'existant (vérifié dans le code, complété au pivot)

### Acquis Lots 1-2 (livrés, revus)
- `generate.html` sans « Export complet » ; page `GET /serials/generations` paginée
  (PDF étiquettes + XLS par génération, routes existantes réutilisées).

### Import actuel (à retirer — Lot 4D)
- Routes web `GET`+`POST /products/import` (`app/web/routes/product.py` ~286/305,
  `ADMIN_ROLES`), template `product/import.html`, bouton `product/list.html:30`,
  cible raccourci `home.py:50`, orchestration web dans
  `app/application/product/produits.py` (fonction d'import CSV).
- ⚠️ **`ProductImportService.save_scan_item` est UTILISÉ PAR L'API MOBILE**
  (`app/api/routes/product.py:203,222` — scan/batch) : le service et
  `app/domain/services/product_import_service.py` **restent**. Seule la surface web
  disparaît. Vérifier les usages réels de `CsvParser` avant toute suppression.

### Référentiel / catalogue (pour 4A)
- Références = `product_references` rattachées aux sous-ensembles (`categories`),
  gérées par les pages Référentiel (`app/web/routes/referentiel.py`, `ADMIN_ROLES`).
- L'import catalogue crée des références LÀ, via la couche `app/application/`
  (réutiliser le service de création existant du référentiel — ne pas dupliquer les
  règles d'unicité/validation).

### Multi-bases & migrations (pour 4B)
- Le dépôt gère DÉJÀ plusieurs bases avec chaînes Alembic séparées :
  `alembic/versions` (principale — **0020** dernier, **0021 réservé mission RBAC**),
  `alembic/mirror`, `alembic/portal`. → la Legacy DB suit le même pattern :
  **chaîne `alembic/legacy` dédiée**, env `.env.legacy-migrate` etc., service compose.
- Précédent complet à imiter : le portail client (base `apsys_qr_portal`,
  `docs/database/PORTAL_CLIENT_OPERATIONS.md` pour l'ops NAS).

### Divers
- Excel : `openpyxl` toujours absent → ajouté au Lot 4A (rebuild images au déploiement).
- Signalement : `user_bug_reports` (migr. 0019) + page superadmin de traitement,
  réutilisables avec un contexte « legacy ».

---

## 3. Lots (v4)

### Lots 0-3 — inchangés
0 ✅ setup · 1 ✅ D1 (v1.6.4) · 2 ✅ D2 (v1.7.0) · 3 🔄 D3 (export/impression vue
filtrée — brief v3 toujours valable).

### Lot 4A (= D4-cat) — Import catalogue : créer références + désignations
- `ExcelParser` (openpyxl, `.xlsx`, 1re feuille, entêtes ligne 1) **service domaine
  commun** (interface partagée avec `CsvParser`) — il servira aussi au Lot 4B.
- Page d'import dans le **Référentiel** (superadmin — D5) : fichier CSV/XLSX à
  colonnes `sous_ensemble` (ou `famille`+`sous_ensemble`), `reference`, `designation`
  (+ alias FR/EN). Récap par ligne : créée / déjà présente (non modifiée) / rejetée
  (sous-ensemble inconnu, doublon fichier, données vides).
- Création via le service référentiel existant (couche application, zéro commit en
  présentation). L'import catalogue ne crée PAS de sous-ensembles ni de familles.

### Lot 4B (= D6-legacy socle) — Base Legacy séparée + import Excel par fichier
- Base **`apsys_qr_legacy`** : connexion/session dédiée (pattern `portal_db.py`),
  chaîne **`alembic/legacy`** (0001), service compose + env + doc provisioning.
- Modèle : `legacy_imports` (id, nom, fichier d'origine, date, auteur, nb lignes,
  entêtes ordonnées) + `legacy_rows` (import_id FK, `serial` (normalisé) /
  `reference`/`designation`/`client` extraits et indexés pour la recherche +
  **`data` JSON** = toutes les colonnes du fichier telles quelles). Les fichiers
  Excel hétérogènes passent sans schéma rigide.
  *(Amendement 2026-07-16 : `client` indexé + `serial` normalisé = préparation de
  la future **Mission E** — miroir public Legacy rattaché aux entreprises du
  portail, recherche manuelle par n° de série côté client. Voir
  `BACKLOG_MISSION_E_LEGACY_PORTAIL.md`. Rien d'autre de E n'entre en mission A.)*
- Écrans superadmin : upload (nom du jeu de données + fichier `.xlsx`), liste des
  imports (date/auteur/lignes), suppression et remplacement d'UN import (P2).
  Écriture 100% superadmin (D5).
- AUCUN lien (FK, jointure, écran commun) avec les tables de production.

### Lot 4C (= D6-legacy consultation) — Consultation + signalement d'erreur
- Page « Historique Legacy » **lecture seule, tous rôles connectés** : recherche
  (n° de série, référence, client…), filtre par jeu de données, tableau à **colonnes
  dynamiques** (les entêtes du fichier d'origine), pagination.
- Fiche/ligne produit legacy : bouton **« Signaler une erreur »** → crée un
  signalement dans le **journal des bugs existant** (P4) avec contexte (jeu de
  données, n° de série, ligne) ; visible dans la page de traitement superadmin.

### Lot 4D (= D-retrait) — Retrait de l'import production
- Retirer : routes web `/products/import` (GET+POST), `product/import.html`, bouton
  `product/list.html`, cible raccourci `home.py`, orchestration web d'import CSV dans
  `app/application/product/produits.py`, tests web associés.
- **GARDER** : `ProductImportService`/`save_scan_item` (API mobile), et `CsvParser`
  s'il a d'autres usages (à vérifier par grep — sinon le retirer aussi).
- L'exigence v3 « compat CSV mobile 6 colonnes » tombe avec la surface web (l'API
  mobile ne passe pas par là).

### Lot 5 — Tests + finitions + ops
- Couverture transverse : parseur Excel (cas limites), import catalogue (créée/
  présente/rejetée), legacy (import par fichier, remplacement, suppression, recherche,
  colonnes dynamiques, droits lecture vs écriture), signalement, absence de l'import
  production (404), droits superadmin partout où D5 s'applique.
- CHANGELOG + bump minor + docstrings FR.
- **Doc ops NAS** (sur le modèle `PORTAL_CLIENT_OPERATIONS.md`) :
  provisioning `apsys_qr_legacy`, service compose, env, `migrate` legacy, **backup de
  la nouvelle base**, rappel rebuild TOUTES images avant migrate (openpyxl).

---

## 4. Modèle & effort par lot (v4)

| Lot | Modèle exécuteur | Effort | Pourquoi |
|---|---|---|---|
| 3 — Export/impression filtrés (D3) | **Opus 4.8** | **high** | (en cours — inchangé) |
| 4A — Import catalogue | **Sonnet 5** | **medium** | Parseur + réutilisation du service référentiel existant, récap simple. Escalade Opus si le service référentiel se prête mal à la réutilisation. |
| 4B — Legacy socle (base + import) | **Opus 4.8** | **high** | Nouvelle base + chaîne Alembic + modèle souple JSON + gestion des jeux de données : décisions d'architecture, pattern portail à transposer. |
| 4C — Consultation + signalement | **Sonnet 5** | **medium** | Page read-only + branchement journal des bugs existant. |
| 4D — Retrait import production | **Sonnet 5** | **medium** | Suppression chirurgicale : la frontière web/mobile du service partagé demande de l'attention (grep des usages, tests à adapter). |
| 5 — Tests + finitions + ops | **Sonnet 5** | **medium** | Consolidation sur patterns existants. |

Ordre : 3 → 4A → 4B → 4C → 4D → 5 (4D peut passer avant 4B/4C si on veut retirer
vite ; 4C exige 4B). Un exécuteur à la fois, revue coordinateur entre chaque lot.

---

## 5. Garde-fous & invariants (v4)

- **Base principale : AUCUNE migration** (0021 reste réservé à la mission RBAC).
  La Legacy DB a sa **propre chaîne** `alembic/legacy` — toute migration ailleurs = STOP PO.
- **Production intouchée par le Legacy** : aucune FK/jointure/écran mélangeant les
  deux ; l'import legacy n'écrit QUE dans `apsys_qr_legacy`.
- **API mobile intouchée** : `save_scan_item` et les routes `/api/mobile/*` ne bougent
  pas (Lot 4D = surface web uniquement). **Aucun impact APK.**
- Import catalogue : ne crée ni famille ni sous-ensemble ; n'écrase jamais une
  désignation existante.
- D5 : tout upload de fichier = superadmin (`("superadmin",)`), refus journalisé.
- SOLID/SKILL : parseurs = services domaine purs ; écritures via `app/application/` ;
  routes minces ; docstrings FR.
- Versionnage : bump minor par lot fonctionnel + CHANGELOG (pyproject + `__init__.py`).
- Déploiement : openpyxl (rebuild toutes images) + nouvelle base à provisionner
  (doc Lot 5) — rien à déployer avant la fin de mission.
