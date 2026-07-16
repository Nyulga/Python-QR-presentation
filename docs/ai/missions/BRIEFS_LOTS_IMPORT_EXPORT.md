# BRIEFS EXÉCUTEURS — Mission Import/Export produits

> Un brief = une session exécuteur autonome. Prompt de lancement suggéré au PO :
> « Tu es l'exécuteur du **Lot N** de la mission import/export. Travaille dans
> `D:/feat-import-export` (branche `feat/import-export-produits`). Lis `SKILL.md`,
> `docs/ai/missions/MISSION_IMPORT_EXPORT_PRODUITS_WEB.md`, ton brief dans
> `docs/ai/missions/BRIEFS_LOTS_IMPORT_EXPORT.md` et le STATUS. Exécute uniquement
> ton lot, puis mets à jour le STATUS. »
>
> Commun à tous les lots : lots **séquentiels** (ne pas commencer si le lot précédent
> n'est pas « revu coordinateur » dans le STATUS) ; zéro migration Alembic ; couches
> respectées (routes minces, écritures via `app/application/`, parsing en service
> domaine pur) ; docstrings/commentaires en **français** ; `ruff check` + pytest verts ;
> bump minor + CHANGELOG par lot fonctionnel ; ne PAS toucher au périmètre des autres
> lots ni à l'app mobile.

---

## Lot 1 — Retrait du bouton « Export complet » (Haiku 4.5 · effort low)

**But** : le bouton « Export complet » disparaît de l'onglet Générer, et de LUI SEUL.

- Fichier : `app/templates/serial/generate.html` — retirer les 2 ancres pointant sur
  `/serials/export` (`serial.export_full`).
- NE PAS toucher : la route `/serials/export` elle-même, `manage.html` (onglet Gérer),
  le bouton « Export actifs XLS » de `product/list.html` (remplacé au Lot 3).
- **Acceptation** : la page Générer n'affiche plus le bouton ; l'onglet Gérer exporte
  toujours ; aucun test cassé. Bump patch ou minor léger + CHANGELOG.

## Lot 2 — Historique des générations de séries (Sonnet 5 · effort medium)

**But** : une page dédiée pour retrouver les PDF d'étiquettes / XLS des générations passées.

- Nouvelle route `GET /serials/generations` dans `app/web/routes/serial.py`
  (guard `ADMIN_ROLES`, comme le reste de l'onglet séries) : liste **paginée** des
  `serial_generations` (date, auteur, préfixe, plage n° de série, quantité), tri
  antichronologique.
- Par ligne : bouton **PDF étiquettes** (`GET /serials/generations/{id}/labels`) et
  **XLS** (`GET /serials/generations/{id}/export`) — routes EXISTANTES, ne pas les
  modifier. Le PDF demande le « nom produit » au moment du re-téléchargement
  (comportement actuel conservé, décision Q3) : reprendre le petit formulaire
  famille/saisie libre de `generate.html`.
- Template : imiter la famille visuelle des pages « recherche fiches de fin de fab » /
  « bons de livraison » (chercher `manufacturing` sheets / delivery notes templates).
- Lien d'accès depuis l'onglet Générer (et le menu Séries si un menu existe).
- **Acceptation** : pagination fonctionnelle, re-téléchargement PDF + XLS OK sur une
  génération ancienne, test de route (droits + contenu) ajouté. Bump minor + CHANGELOG.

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
  (→ `/serials/export`) par le nouvel export filtré + le bouton Imprimer.
- **Acceptation** : l'export respecte chaque filtre (tests avec q/famille/sous-ensemble/
  référence), les colonnes suivent la config utilisateur, streaming vérifié (pas de
  matérialisation de liste), vue print lisible. Bump minor + CHANGELOG.

## Lot 4 — Import CSV + Excel, références, fusion, colonnes inconnues, verrou superadmin (Opus 4.8 · effort high)

**But** : l'import devient un flux 2 temps (analyse → validation), accepte `.xlsx`,
comprend référence/désignation, enrichit sans écraser, propose la création des colonnes
inconnues — et n'est accessible qu'au superadmin.

- **4a** : `ExcelParser` frère de `CsvParser` (interface commune, service domaine pur,
  openpyxl en `read_only`, 1re feuille, 1re ligne = entêtes, `.xlsx` seul — décision Q6).
  Dépendance `openpyxl` dans `pyproject.toml` (+ note déploiement : rebuild images).
  Limite de taille : réutiliser `csv_max_bytes` (ou équivalent dédié).
- **4b** : colonnes `reference`/`designation` (+ alias FR/EN, ex. `référence`,
  `désignation`). La référence doit exister au catalogue ET appartenir au sous-ensemble
  de la ligne, sinon ligne rejetée avec message clair ; l'import ne crée JAMAIS de
  référence. Désignation = contrôle (avertissement si divergence catalogue), pas une
  source de vérité. Persistance via le même chemin que `save_scan_item`
  (`products.reference_id`).
- **4c** : fusion non destructive pour un n° de série existant — seules les cellules
  non vides du fichier remplissent les champs VIDES du produit ; jamais d'écrasement
  (décision Q4) ; le récap par ligne dit « créé / enrichi (champs X, Y) / ignoré ».
  Le rejet actuel « Produit deja affecte » devient « enrichi » quand il y a quelque
  chose à compléter, « inchangé » sinon.
- **4d** : flux 2 temps — étape Analyse (upload → prévisualisation : colonnes reconnues,
  colonnes inconnues avec case à cocher « créer comme champ supplémentaire », aperçu
  de quelques lignes, anomalies détectées) puis étape Validation (création des champs
  cochés en portée **référence** — un champ par référence distincte du fichier,
  décision Q5 — puis import des valeurs dans `product_custom_field_values`).
  Ligne sans référence → valeur de colonne inconnue ignorée + signalée au récap.
  Le fichier uploadé entre les 2 temps : re-upload ou stockage temporaire serveur
  (choisir le plus simple et sûr ; documenter le choix). Colonnes non cochées ignorées.
  CSRF sur les 2 POST.
- **4e (D5)** : guards des routes `GET`+`POST /products/import` (et la nouvelle étape
  de validation) → `("superadmin",)` ; bouton d'import de `product/list.html:30`
  affiché seulement pour superadmin ; le refus admin est journalisé par
  `require_web_user` (déjà en place).
- Orchestration en `app/application/` (étendre le module produits existant) ; AUCUN
  commit en présentation ; `ProductImportService` reste le cœur testable.
- **Rétrocompat impérative** : un CSV mobile actuel 6 colonnes passe à l'identique
  (test de non-régression dédié).
- **Acceptation** : tests unitaires parseurs + résolution référence + fusion + création
  de champs ; test droits (admin → 403, superadmin → OK) ; test rétrocompat CSV.
  Bump minor + CHANGELOG.

## Lot 5 — Tests + finitions (Sonnet 5 · effort medium)

**But** : consolider — couverture, docs, déploiement.

- Compléter la couverture : cas limites parseur Excel (cellules vides, types date/nombre,
  feuille vide), fichier mixte multi-références (Q5), désignation divergente (warning),
  export filtré avec colonnes utilisateur non par défaut, droits de TOUTES les nouvelles
  routes.
- CHANGELOG consolidé + bump final ; docstrings français vérifiées.
- Doc de déploiement : note openpyxl dans `docs/PROD_CHECKLIST.md` (rebuild de TOUTES
  les images avant `migrate upgrade` — piège connu NAS).
- Vérifier `ruff check` global + suite pytest complète ; smoke navigateur local
  (parcours import 2 temps + export filtré + historique générations).
- **Acceptation** : suite complète verte, STATUS et fiche mission mis à jour, mission
  prête pour PR (le coordinateur ouvre la PR).
