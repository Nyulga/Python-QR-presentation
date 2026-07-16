# MISSION — Import/Export produits & historique d'impressions (app web Python)

> **Fiche autonome — v3 (GO PO 2026-07-16, recommandations actées).** Branche
> `feat/import-export-produits` basée sur `origin/main` @ `7cf500b` (**v1.6.3**) —
> jamais de commit direct sur `main` ; `main` merge via PR.
> Référence de développement : `SKILL.md` racine.
> Coordination : session **coordinateur (Fable 5)** ; chaque lot est exécuté par une
> **session exécuteur** dédiée dans le worktree `D:/feat-import-export`, modèle selon §5.
> Suivi : `STATUS_IMPORT_EXPORT_PRODUITS.md` · briefs : `BRIEFS_LOTS_IMPORT_EXPORT.md`.
>
> **Re-vérification 2026-07-16** : les commits `d8fa7e2..7cf500b` (merge portail client
> PR #41, fix bundle 410 PR #42, fix seed PR #43) ne touchent PAS le périmètre de cette
> mission (seuls `product/show.html`, le seed et `pyproject.toml` ont bougé). L'état de
> l'existant décrit en §2 reste exact. Base de versionnage : **1.6.3**.

---

## 1. Demandes du PO (recadrées 2026-07-16)

| # | Demande | Précision issue du recadrage |
|---|---|---|
| **D1** | **Supprimer le bouton « Export complet »** des numéros de série dans l'onglet **Générer** | Suppression du bouton UNIQUEMENT dans `generate.html` ; la route `/serials/export` reste (utilisée par l'onglet Gérer et ailleurs). |
| **D2** | **Fenêtre dédiée « historique des impressions »** de numéros de série (comme les bons de livraison et les fins de fab) | Retrouver les **PDF d'étiquettes** (et XLS) des générations passées. |
| **D3** | Onglet **Produits** : après tri/filtre (Réf / client / n° commande / date fab…), **générer un fichier XLS** de la sélection **ou l'imprimer** | L'export actuel « Export actifs XLS » ignore les filtres → l'export/impression doit respecter la **vue filtrée**. |
| **D4** *(recadrage majeur)* | L'**import** de l'onglet Produits doit : **(a)** accepter **CSV ET Excel** ; **(b)** prendre en compte **référence + désignation** ; **(c)** **conserver les informations déjà enregistrées** (ne pas écraser l'existant) ; **(d)** si le fichier contient des **colonnes inconnues**, **proposer de les créer** comme **champs supplémentaires par référence** | Voir §4 — c'est devenu le plus gros lot. |
| **D5** *(ajout PO 2026-07-16)* | L'**import de fichier** (CSV/Excel) est réservé au **superadmin** | Guard des 2 routes `/products/import` : `ADMIN_ROLES` → `("superadmin",)` + masquage du bouton d'import dans `product/list.html` pour les non-superadmin. Deviendra la permission `produits.importer` dans la mission RBAC (`MISSION_ROLES_PERSONNALISABLES.md`). |

---

## 2. État de l'existant (vérifié dans le code)

### Onglet Générer / séries (`app/web/routes/serial.py`, `app/templates/serial/generate.html`)
- Le bouton **« Export complet »** (`serial.export_full` → `GET /serials/export`) apparaît
  dans `generate.html` (2 occurrences). La même route sert « Export actifs/corbeille » de
  l'onglet **Gérer** (`manage.html`) et le bouton « Export actifs XLS » de la page Produits.
- Les générations sont **déjà persistées** : tables `serial_generations` +
  `serial_generation_items`, et il existe déjà par génération :
  `GET /serials/generations/{id}/labels` (**PDF étiquettes L6008**) et
  `GET /serials/generations/{id}/export` (XLS). **Il ne manque QUE la vue liste/historique**
  (aujourd'hui seule « la dernière génération » est proposée à l'écran).
- Le nom produit imprimé sur l'étiquette est passé **au moment de l'impression**
  (paramètre `produit`, famille OU saisie libre) — il n'est **pas mémorisé** par génération.

### Page Produits (`GET /products`, `app/templates/product/list.html`)
- Filtres existants : recherche texte `q` (n°, référence, désignation, statut, client…),
  **famille** (`product_family`), **sous-ensemble** (`product_type`), **référence**
  (`reference`) + pagination + **colonnes configurables** par utilisateur
  (dont réf, désignation, client, date fab…).
- ⚠️ Le bouton « Export actifs XLS » de cette page pointe sur `/serials/export` =
  **export TOTAL** qui **ignore les filtres courants**.
- Infra d'export **XLS en streaming** réutilisable : `_xls_stream`/`_xls_response`
  (`serial.py`), couplée à `ProductRepository.export_rows_iter` (audit A02 : rien en mémoire).
- **Client, n° de commande, date fab ne sont PAS des filtres** aujourd'hui (seulement des
  colonnes + la recherche texte attrape le client). Cf. décision Q1.

### Import CSV actuel (`/products/import`, `CsvParser`, `ProductImportService`)
- Colonnes reconnues : `serial, produit, statut, client, date_fab, commentaire`
  (+ alias ; délimiteur `,`/`;` auto ; UTF-8-sig ; limite `csv_max_bytes`).
- **Ni `reference` ni `designation`** : la référence n'est PAS importable aujourd'hui.
- Les **colonnes inconnues sont silencieusement ignorées**.
- Un n° **déjà affecté est REJETÉ** (« Produit deja affecte ») → l'import ne sait
  **pas enrichir** un produit existant (cf. décision Q4).
- Récap total/enregistrés/rejetés + détail ligne par ligne, déjà en place.
- Guard actuel : `ADMIN_ROLES` sur les 2 routes (`app/web/routes/product.py` ~286/305) ;
  lien UI = bouton dans `product/list.html:30` + cible de raccourci `home.py:50` (D5).

### Modèle de données — points clés pour D4
- `ProductCustomField` porte **déjà** une portée **référence** (`reference_id`, v2.31.0,
  en plus de `category_id` sous-ensemble) → **créer une « colonne » par référence =
  créer un champ personnalisé scoped référence : AUCUNE migration**.
- Les valeurs vivent dans `product_custom_field_values` (existant).
- `products.reference_id` existe ; le save (`save_scan_item`) sait le persister depuis
  la v1.0.1 (PR #38).
- **Dépendances Python : AUCUNE bibliothèque Excel** (`openpyxl` absent de `pyproject.toml`)
  → l'ajouter (lecture `.xlsx`) = **rebuild des images Docker au déploiement NAS**
  (⚠️ piège connu : `docker compose build` de TOUTES les images avant `migrate upgrade`).

---

## 3. Lots

### Lot 0 — Setup ✅ (fait par le coordinateur, 2026-07-16)
Worktree `D:/feat-import-export` + branche `feat/import-export-produits` depuis
`origin/main` @ `7cf500b` ; commit de cette fiche + STATUS + briefs + fiche RBAC.

### Lot 1 (= D1) — Retrait du bouton « Export complet » de l'onglet Générer
- Retirer les ancres `/serials/export` de `generate.html` uniquement.
- Zéro back. Iso-fonctionnel partout ailleurs.

### Lot 2 (= D2) — Historique des générations de séries (fenêtre dédiée)
- Nouvelle page `GET /serials/generations` (même famille visuelle que la recherche des
  fiches de fin de fab / bons de livraison) : liste paginée des générations (date, auteur,
  préfixe, plage, quantité) avec par ligne : **PDF étiquettes** + **XLS** (routes existantes).
- Champ « nom produit » pour l'étiquette au moment du re-téléchargement (comportement
  actuel conservé — décision Q3).
- Lien d'accès depuis l'onglet Générer (et/ou le menu Séries).

### Lot 3 (= D3) — Export XLS + impression de la VUE FILTRÉE des produits
- Nouvel export `GET /products/export` qui **reprend exactement les filtres de la page**
  (`q`, famille, sous-ensemble, référence) et produit le XLS en **streaming**
  (réutilise `_xls_stream` + un `export_rows_iter` filtré).
- Colonnes de l'export = **les colonnes configurées de l'utilisateur** (cohérence à l'écran).
- **Impression** : vue imprimable de la même sélection (page épurée + CSS print → Ctrl-P) —
  décision Q2.
- Remplacer le bouton « Export actifs XLS » (qui exporte tout) par ce nouvel export filtré.

### Lot 4 (= D4 + D5) — Import CSV **+ Excel**, avec références, fusion et création de colonnes
Le plus gros lot, découpé en 5 sous-parties :

- **4a — Lecture Excel** : accepter `.xlsx` (openpyxl, 1re feuille, 1re ligne = entêtes)
  en PLUS du CSV. Même pipeline aval (le parseur produit les mêmes dicts). Nouvelle
  dépendance `openpyxl` (pyproject + note de déploiement rebuild). `.xlsx` seul — décision Q6.
- **4b — Colonnes référence/désignation** : reconnaître `reference` (code) et
  `designation` (+ alias FR/EN). Résolution : la référence doit **exister au catalogue et
  appartenir au sous-ensemble de la ligne** (l'import ne crée JAMAIS de référence —
  cohérent avec tout le reste de l'app) ; sinon ligne rejetée avec message clair.
  La désignation sert de **contrôle** (avertissement si elle ne correspond pas à celle du
  catalogue), pas de source de vérité.
- **4c — Fusion non destructive** : pour un n° de série **déjà existant**, l'import
  **complète sans écraser** : seules les cellules **non vides** du fichier remplissent les
  champs **vides** du produit ; les valeurs déjà enregistrées sont **conservées** ;
  le récap liste ce qui a été complété/ignoré par ligne. Pas de mode « écraser » — décision Q4.
- **4d — Colonnes inconnues → proposition de création** : l'import devient **2 temps** :
  1. **Analyse** : upload → écran de prévisualisation qui liste les colonnes inconnues et
     propose, case à cocher par colonne, de **créer le champ supplémentaire** (portée
     **référence** — pour chaque référence distincte présente dans le fichier, décision Q5) ;
  2. **Validation** : création des champs cochés (via le modèle existant, aucune migration)
     puis import des valeurs dans `product_custom_field_values`.
  Les colonnes non cochées sont ignorées (comportement actuel).
- **4e (= D5) — Verrou superadmin** : guard des 2 routes `/products/import` →
  `("superadmin",)` ; bouton d'import de `product/list.html` affiché seulement si
  `user.role == "superadmin"` ; test de droits (admin → 403 journalisé, superadmin → 200).

### Lot 5 — Tests + finitions
- Tests : parseur Excel, résolution référence/désignation, fusion non destructive,
  création de champs + valeurs, export filtré, droits d'accès sur les nouvelles routes
  (dont 4e).
- CHANGELOG + bump version Python (minor), doc de déploiement (dépendance openpyxl).

---

## 4. Décisions PO (GO 2026-07-16 — recommandations actées)

| # | Question | Décision actée |
|---|---|---|
| **Q1** | D3 : filtres supplémentaires client / n° commande / date fab ? | **Vue filtrée actuelle uniquement** (livrable vite) ; les 3 filtres restent une option future si besoin réel. |
| **Q2** | D3 : « imprimer » = vue navigateur ou PDF serveur ? | **Vue imprimable navigateur** (Ctrl-P), fidèle aux colonnes choisies. |
| **Q3** | D2 : mémoriser le nom produit imprimé par génération ? | **Re-saisie** à chaque re-téléchargement (zéro migration). |
| **Q4** | D4c : mode « écraser » optionnel ? | **Non** — compléter les champs vides uniquement, jamais d'écrasement. |
| **Q5** | D4d : colonne inconnue créée pour chaque référence du fichier ? | **Oui** — champ créé par référence rencontrée ; ligne sans référence → valeur ignorée (signalée au récap). |
| **Q6** | D4a : `.xls` binaire (Excel ≤ 2003) nécessaire ? | **Non** — `.xlsx` seul (openpyxl). |

---

## 5. Modèle & effort par lot (exécution par sessions exécuteurs)

| Lot | Modèle exécuteur | Effort | Pourquoi |
|---|---|---|---|
| 0 — Setup | ✅ fait (coordinateur Fable 5) | — | Mécanique. |
| 1 — Retrait bouton (D1) | **Haiku 4.5** | **low** | 2 ancres de template à retirer, zéro back. |
| 2 — Historique générations (D2) | **Sonnet 5** | **medium** | Route + template sur données/routes existantes, pattern « recherche fin de fab » à imiter. |
| 3 — Export/impression filtrés (D3) | **Opus 4.8** | **high** | Toucher au repo requêtes (filtres → itérateur streaming), cohérence colonnes utilisateur, CSS print. |
| 4 — Import Excel/réf/fusion/colonnes (D4+D5) | **Opus 4.8** | **high** | Le cœur : flux 2 temps avec prévisualisation, sémantique de fusion, résolution catalogue, création de champs scoped référence. Risque métier le plus élevé (écrasement de données = irréversible). |
| 5 — Tests + finitions | **Sonnet 5** | **medium** | Suite de tests ciblée sur pattern existant. |

Protocole : **un seul exécuteur à la fois** sur le worktree ; lots séquentiels ; le
coordinateur relit le diff + fait tourner les tests à chaque fin de lot avant de lancer
le suivant. Escalade : un lot Sonnet remonte à Opus si une décision d'architecture
surgit ; les sous-tâches mécaniques des lots Opus peuvent descendre à Haiku.

---

## 6. Garde-fous & invariants

- **Zone** : `app/` (web/domain/application/templates) + tests + CHANGELOG. **Alembic : aucune
  migration attendue** (les modèles nécessaires existent) — si une migration s'avérait
  nécessaire, STOP et demande au PO (numérotation à coordonner ; 0021 est réservé à la
  mission RBAC).
- **SOLID/SKILL** : parsing fichier = service domaine pur testable (`CsvParser` étendu ou
  `ExcelParser` frère + interface commune) ; écritures via la couche `app/application/`
  (zéro commit en présentation — garde-fou vague3 actif) ; routes minces.
- **Jamais d'écrasement silencieux de données produit** (D4c) ; l'import ne crée **jamais**
  de référence au catalogue ; création de champs = action **explicitement cochée** par
  l'utilisateur (2 temps).
- **Rétrocompatibilité** : les CSV mobiles actuels (6 colonnes) continuent de passer à
  l'identique. **Aucun impact app mobile** sur toute la mission.
- Versionnage : bump **minor** Python par livraison de lot fonctionnel + CHANGELOG,
  base **1.6.3**.
- Vérification : suite pytest (MariaDB testcontainers en CI, 743 tests verts au départ)
  + smoke navigateur local.
- **Déploiement** : nouvelle dépendance `openpyxl` → **rebuild de TOUTES les images Docker
  avant `migrate upgrade`** (piège connu du NAS documenté dans PROD_CHECKLIST).
