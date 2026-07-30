# Base Legacy — exploitation, sécurité, rollback

> Document opérationnel dédié à la mission « import/export produits » (historique
> des anciens numéros de série, importé depuis des classeurs Excel). Complète
> `docs/PROD_CHECKLIST.md` (qui orchestre la mise en production complète) sans le
> remplacer — voir sa section **7ter** pour l'insertion dans la séquence globale
> de déploiement.
>
> Fiche mission complète (arbitrages, plan de lots, structure des fichiers Excel
> réels) : `docs/ai/missions/MISSION_IMPORT_EXPORT_PRODUITS_WEB.md` et
> `docs/ai/missions/ANNEXE_FICHIERS_LEGACY_REELS.md`.

## 1. Résumé architecture

```text
Intranet (apsys-qr)
├── Import Legacy (superadmin)      → base LEGACY DÉDIÉE (apsys_qr_legacy)
│                                      compte apsys_legacy_app (DML sans DDL)
└── Consultation Legacy (tous rôles) → même base, MÊME compte (lecture)
                                        JAMAIS la base PRINCIPALE (apsys_qr)
```

Base MariaDB **totalement séparée** (comme le miroir et le portail), chaîne
Alembic indépendante (`alembic/legacy/`), compte SQL dédié pour l'application
(`apsys_legacy_app`) et un second pour les migrations seules
(`apsys_legacy_migrator`, DDL). Contrairement au portail, la base Legacy n'est
lue/écrite **que par l'intranet** — l'application publique n'y touche jamais,
il n'y a donc qu'un seul compte applicatif (pas de distinction public/admin).

**Interdit absolu** (garde-fou vérifié dans le code et les tests) : aucune FK,
jointure ou écran commun avec la base principale. L'import Legacy n'écrit QUE
dans `apsys_qr_legacy`. Le signalement d'erreur (bouton « Signaler une erreur »
sur une ligne Legacy) est la SEULE passerelle applicative entre les deux mondes,
et elle est à sens unique : elle écrit dans `user_bug_reports` (base
**principale**), jamais l'inverse — la base Legacy ne reçoit jamais rien de la
principale.

## 2. Déploiement (production)

Séquence complète référencée depuis `docs/PROD_CHECKLIST.md` §7ter :

1. **Sauvegarde** complète des bases existantes (principale + miroir + portail
   le cas échéant) avant toute opération — la base Legacy est neuve, rien à
   sauvegarder pour elle la première fois.
2. **⚠️ Rebuild de TOUTES les images Docker AVANT toute migration** — cette
   mission ajoute la dépendance Python `openpyxl` (lecture des classeurs Excel,
   utilisée par l'import catalogue ET l'import Legacy). Piège déjà rencontré sur
   ce projet : si seule l'image applicative est reconstruite et pas celle du
   service `legacy-migrate` (ou l'inverse), l'un des deux services tourne sur
   une image **périmée** sans `openpyxl`, provoquant un `ModuleNotFoundError` au
   premier import de fichier — pas au démarrage, donc facile à manquer en
   vérification rapide.
   ```bash
   docker compose build          # TOUTES les images, y compris migrate/legacy-migrate
   ```
3. **Provisionner** les comptes SQL Legacy et la base `apsys_qr_legacy`
   (`database/provisioning/01_create_accounts.sql.example` §8 — DÉJÀ inclus
   dans le modèle : `apsys_legacy_migrator`, `apsys_legacy_app`, extension du
   compte `apsys_qr_backup`).
4. **Migrer** la base Legacy :
   ```bash
   docker compose run --rm legacy-migrate upgrade
   docker compose run --rm legacy-migrate validate-schema
   ```
5. **Configurer** les variables `APSYS_LEGACY_DB_*` dans `.env` (compte
   `apsys_legacy_app`, lu par l'intranet uniquement — rien à ajouter côté
   `.env.public`, l'app publique ne connaît pas cette base) — voir modèle
   `.env.production.example`.
6. **Redéployer** l'intranet (`apsys-qr`) — au démarrage, si `APSYS_LEGACY_DB_*`
   est configuré, il **refuse de démarrer** tant que la base Legacy n'est pas
   migrée à `head` (même règle F6 étendue que pour le miroir/portail).
   `APSYS_LEGACY_DB_*` absent = fonctionnalité désactivée, démarrage normal
   (aucun impact sur le reste de l'application).
7. **Importer un premier classeur de test** (Administration → Import Legacy),
   vérifier la consultation et le signalement, puis dérouler le scénario terrain
   complet ci-dessous avant d'importer les classeurs réels du PO.

### 2bis. Mise à jour d'une base Legacy DÉJÀ en service

Cas d'une nouvelle révision Legacy (ex. `0002_legacy_corrections`) sur une base
Legacy déjà configurée et peuplée. **L'ordre n'est pas celui qu'on croit** :
`app/main.py` valide au démarrage que la base Legacy est à `head` et **refuse de
démarrer** sinon (`app/core/schema_validation.py`, `REQUIRED_LEGACY_TABLES`).
Migrer *après* avoir relancé l'intranet laisserait donc celui-ci mort entre les
deux étapes.

```bash
docker compose build                                  # 1. images (app + legacy-migrate)
docker compose run --rm legacy-migrate upgrade         # 2. DDL Legacy AVANT le démarrage
docker compose run --rm legacy-migrate validate-schema # 3. contrôle lecture seule
docker compose up -d                                  # 4. seulement maintenant
```

Sauvegarde de `apsys_qr_legacy` préalable obligatoire (§5 Rollback). Une révision
qui ajoute seulement des tables et une colonne NULLABLE ne réécrit aucune donnée
existante, mais la sauvegarde reste la seule porte de sortie d'un `downgrade`.

## 3. Scénario de validation terrain (bout en bout)

### 3a. Import catalogue (Lot 4A — création de références)

- [ ] Superadmin : Référentiel → Personnalisation fiche interne → « Importer un
      catalogue » → uploader un CSV/XLSX avec colonnes `sous_ensemble`,
      `reference`, `designation`.
- [ ] Le récap affiche les références **créées** (nouvelles), **déjà présentes**
      (non écrasées) et **rejetées** (motif clair : sous-ensemble introuvable,
      code manquant, doublon fichier).
- [ ] La référence créée est immédiatement visible dans le Référentiel (carte de
      référence sous le bon sous-ensemble, avec sa désignation).
- [ ] Un admin (non superadmin) ne voit **pas** le bouton d'import et reçoit un
      403 en accès direct à l'URL.

### 3b. Import Legacy (Lots 4B/4C — historique multi-feuilles)

- [ ] Superadmin : Import Legacy → nommer un jeu de données → uploader un
      classeur `.xlsx`/`.xlsm` réel du PO.
- [ ] Écran d'analyse : chaque feuille du classeur apparaît avec son nombre de
      lignes réelles (pas la plage Excel gonflée), sa colonne n° de série
      détectée (le cas échéant), et les feuilles utilitaires (`INDEX`,
      `Listes`…) ne sont **pas** pré-cochées.
- [ ] Sélectionner les feuilles pertinentes → valider → le jeu de données
      apparaît dans la liste avec son nombre de lignes total.
- [ ] **Compter les lignes affichées par feuille et les comparer avec Excel**
      (ouvrir le fichier, `Ctrl+Fin` pour la dernière ligne réelle de chaque
      feuille) — la garantie « zéro perte » n'élimine pas le risque d'un cas
      réel non anticipé ; cette vérification manuelle reste la preuve finale.
- [ ] Tout utilisateur connecté (y compris un simple opérateur) : menu
      « Historique Legacy » → rechercher par n° de série ou référence → la
      ligne apparaît, avec les colonnes dynamiques exactes du fichier d'origine
      quand un jeu + une feuille précis sont sélectionnés.
- [ ] Ouvrir le détail d'une ligne → toutes les colonnes du fichier sont
      visibles (aucune cellule cachée).
- [ ] Cliquer « Signaler une erreur », décrire un problème, valider → message de
      confirmation.
- [ ] Superadmin : Administration → Signalements utilisateurs → le signalement
      apparaît avec le contexte (jeu de données, feuille, n° de série,
      référence) — **relu depuis la base**, pas depuis un champ de formulaire
      (protection anti-forgeage).
- [ ] Un opérateur ne voit **aucun** bouton d'écriture (import, remplacement,
      suppression) sur les pages Legacy ; un POST direct sur une route
      d'écriture Legacy en tant qu'opérateur répond 403.
- [ ] Remplacer un jeu de données existant (nouveau fichier) → seul CE jeu est
      modifié, les autres restent intacts.
- [ ] Supprimer un jeu de données → ses lignes disparaissent (cascade),
      immédiatement absentes de la consultation.

### 3c. Export filtré (Lot 3 — vue produits)

- [ ] Page Produits : appliquer un filtre (famille, sous-ensemble, référence,
      recherche texte) → « Export XLS » → le fichier téléchargé ne contient QUE
      les lignes filtrées, avec les colonnes actuellement affichées à l'écran.
- [ ] « Imprimer » → aperçu navigateur de la même sélection, mise en page propre
      (`Ctrl+P`).

## 4. Sécurité — points non négociables (rappel)

- Tout upload de fichier (catalogue, Legacy) est réservé au **superadmin**
  (décision D5) ; un refus de rôle est journalisé (`record_security_event`,
  même mécanisme que le reste de l'intranet).
- CSRF sur tous les formulaires d'upload et d'écriture Legacy/catalogue.
- La base Legacy n'accepte QUE des classeurs `.xlsx`/`.xlsm` — jamais de macro
  exécutée (`openpyxl` en `read_only=True, data_only=True` : lecture pure des
  valeurs calculées, aucune exécution de code VBA).
- Limite de taille dédiée à l'upload Legacy (`APSYS_LEGACY_UPLOAD_MAX_BYTES`,
  30 Mo par défaut — distincte de `APSYS_CSV_MAX_BYTES`, calibrée pour de petits
  CSV) ; plafond dur de lignes par feuille (`APSYS_LEGACY_MAX_ROWS_PER_SHEET`) et
  détection de fin de données après N lignes vides consécutives
  (`APSYS_LEGACY_EMPTY_ROW_RUN`) pour absorber les plages Excel gonflées (jusqu'à
  ~1 million de « lignes » fantômes observées sur les fichiers réels du PO) sans
  épuiser la mémoire.
- Toute coupure de lecture due au plafond dur est **affichée** à l'écran
  d'analyse (« coupée à la ligne N »), jamais silencieuse — le superadmin doit
  comparer avec Excel avant de valider un import potentiellement tronqué.
- Le signalement d'erreur ne permet aucune injection de contexte : le contexte
  (n° de série, jeu de données, feuille) est relu **en base** depuis
  l'identifiant de la ligne, jamais accepté depuis un champ caché du formulaire.
- **Corriger une ligne** exige la permission dédiée `legacy.corriger`, gardée sur
  la ROUTE autant que sur les boutons (une soumission directe d'URL par un simple
  lecteur est refusée en 403, pas seulement privée de bouton). Cette permission
  n'est accordée à **aucun rôle** au déploiement : le superadmin la détient par
  code, le PO la distribue depuis `/admin/roles`. Elle est distincte de
  `legacy.administrer`, qui est le droit de détruire un jeu de données entier.
- Une correction ne peut viser qu'une colonne **réellement présente** dans la
  ligne ou dans les entêtes de sa feuille : un formulaire ne peut pas inventer de
  colonne. Et aucune correction n'est jamais supprimée (pas de route de
  suppression d'historique), même logique que le journal d'un dossier SAV.
- Le contenu d'un fichier en attente de validation (flux d'import en 2 temps)
  est stocké **dans la base Legacy elle-même** (table `legacy_upload_staging`,
  colonne `LONGBLOB`), jamais sur le système de fichiers — compatible avec un
  conteneur applicatif en lecture seule (`read_only: true`).

## 5. Rollback

| Composant | Procédure de retour arrière |
|---|---|
| Migration base Legacy | `docker compose run --rm legacy-migrate` n'expose pas de commande `downgrade` en CLI de routine (actions disponibles : `current`, `history`, `upgrade`, `stamp`, `validate-schema`) : un retour arrière se joue avec `alembic` en visant `script_location = alembic/legacy`. `0002_legacy_corrections.downgrade()` supprime `legacy_row_corrections` + `legacy_error_reports` et retire `legacy_rows.original_fingerprint` ; `0001_legacy_initial_schema.downgrade()` supprime les 3 tables d'origine (`legacy_imports`, `legacy_rows`, `legacy_upload_staging` — DROP). **Sauvegarde préalable obligatoire** — l'historique importé n'est pas recréable automatiquement (il faudrait ré-importer chaque classeur). ⚠️ Redescendre sous `0002` **perd les valeurs d'origine archivées** : les lignes `legacy_rows` gardent leurs valeurs CORRIGÉES et plus rien ne dit ce que disait le classeur. |
| Application intranet | Redéployer l'image précédente (tag Git antérieur à cette mission) ; la base Legacy neuve reste inerte tant qu'aucun code ne la lit — aucune casse rétroactive sur la base principale. |
| Désactivation SANS rollback | Vider `APSYS_LEGACY_DB_*` dans `.env` et redéployer : la fonctionnalité redevient invisible (menu « Historique Legacy » disparaît, section Administration → Import Legacy affiche un état neutre) SANS supprimer les données — réversible dans les deux sens. **Solution recommandée** si un problème est détecté après ouverture : plus rapide et moins risqué qu'une migration `downgrade`. |
| Import erroné (mauvaises feuilles sélectionnées) | Superadmin : « Remplacer » ce jeu de données avec le bon fichier/la bonne sélection de feuilles (ne touche QUE ce jeu, P2) — ou « Supprimer » puis ré-importer si le nom doit changer aussi. |
| Signalement erroné/spam | Depuis la révision `0002`, les signalements Legacy vont dans leur propre file (table `legacy_error_reports`), plus dans le journal des bugs : rôle portant `legacy.corriger` → menu « Corrections Legacy » → marquer traité, ou rejeter **avec motif** (obligatoire). ⚠️ Les signalements déposés AVANT ce lot restent dans le journal des bugs et n'apparaissent pas dans la nouvelle file — aucune reprise d'historique n'a été faite, volontairement. |
| Correction erronée sur une ligne | On ne supprime jamais une correction : on la corrige à son tour (nouvelle entrée, la précédente passe `superseded`) — pour revenir à la valeur du classeur, corriger la colonne avec cette valeur. L'historique complet reste visible sur la fiche de la ligne. |
| Corrections non réappliquées après une réimportation | Le message de fin de remplacement annonce le nombre de corrections `orphaned` ; la liste et le motif de chacune sont dans « Corrections Legacy ». Elles ne sont **jamais** supprimées et ne se réappliquent **jamais** d'elles-mêmes : c'est une décision humaine. |

## 6. Dépannage courant

| Symptôme | Cause probable | Action |
|---|---|---|
| L'intranet refuse de démarrer, log « Révision en base différente du head attendu » (label `[legacy]`) | Base Legacy configurée (`APSYS_LEGACY_DB_*` présent) mais migration non lancée | `docker compose run --rm legacy-migrate upgrade` avant de redémarrer le service intranet |
| Page « Import Legacy » ou menu « Historique Legacy » affiche « Base Legacy non configurée » | `APSYS_LEGACY_DB_*` absent du `.env` intranet | Fonctionnement dégradé attendu tant que non configuré, pas une erreur — vérifier `.env` si la fonctionnalité doit être active |
| `ModuleNotFoundError: openpyxl` au premier import de fichier (catalogue ou Legacy) | Image applicative ou `legacy-migrate` reconstruite seule sans l'autre → l'une des deux images est périmée | `docker compose build` (TOUTES les images) puis redéployer — cf. §2 point 2 |
| Écran d'analyse : une feuille attendue affiche 0 ligne alors qu'elle contient des données | Entête détectée sur la mauvaise ligne (rare : cellule isolée plus dense que la vraie ligne d'entêtes sur les 10 premières lignes non vides) | Vérifier le n° de ligne d'entêtes affiché à l'analyse ; signaler le fichier au mainteneur si le cas n'est pas couvert par la règle de densité |
| Import très volumineux lent (classeur multi-feuilles de plusieurs Mo) | Normal : lecture séquentielle + résolution des colonnes zéro-perte sur chaque feuille retenue | Comportement attendu pour un import superadmin ponctuel (pas un chemin chaud) ; surveiller si le temps devient gênant en usage réel |
| Recherche Legacy ne trouve pas une valeur visible dans une colonne du fichier | La recherche ne porte QUE sur les colonnes **indexées** (n° de série, référence, désignation, client) — pas sur l'intégralité de `data` JSON (choix de performance) | Utiliser le filtre jeu + feuille pour afficher les colonnes dynamiques et repérer la ligne visuellement ; un besoin de recherche plein-texte devient un candidat de mission ultérieure |

## 7. Dette opérationnelle connue

- **Purge du staging d'upload non planifiée** : `SqlLegacyImportRepository.
  purge_expired_staging()` est appelée en best-effort **uniquement** au moment
  où un superadmin lance un NOUVEL import (`POST /legacy/imports/analyze`),
  jamais par une tâche planifiée. Si l'import en 2 temps est démarré (étape
  « analyse ») puis jamais finalisé (étape « validation »), le fichier reste
  dans `legacy_upload_staging` (colonne `LONGBLOB`, contenu binaire complet)
  jusqu'à `APSYS_LEGACY_STAGING_TTL_MINUTES` (60 min par défaut) **ET** jusqu'au
  prochain import lancé par n'importe quel superadmin. Impact : croissance
  temporaire de la table sur un usage à très faible fréquence (imports
  ponctuels, rarement plusieurs par jour) — pas de fuite de sécurité (le
  contenu reste dans la base Legacy, jamais exposé). Contournement en attendant
  un déclencheur automatique (à planifier si le volume devient significatif) :
  invocation manuelle ponctuelle via
  `docker compose exec apsys-qr python -c "from app.domain.legacy_repositories.legacy_imports import SqlLegacyImportRepository; from app.domain.legacy_db import legacy_engine; SqlLegacyImportRepository(legacy_engine()).purge_expired_staging(60)"`.
  Même logique de dette assumée et documentée que la purge de sessions portail
  (`docs/database/PORTAL_CLIENT_OPERATIONS.md` §7) et le backup non instrumenté
  de la mission journal-bugs — dette structurelle similaire, candidate à une
  tâche planifiée commune si le besoin se généralise.
- **Sauvegarde de la base Legacy** : le service `apsys-backup` inclut désormais
  un dump quotidien de `apsys_qr_legacy` (compte `apsys_qr_backup` étendu, cf.
  §8 du script de provisionnement) — mais AUCUNE restauration automatisée n'est
  fournie pour cette base (contrairement à `apsys_qr_archive`, qui dispose d'un
  service `archive-restore` dédié). En cas de besoin : restaurer manuellement
  le dump (`gunzip < legacy-<horodatage>.sql.gz | docker compose exec -T db
  mariadb -u apsys_legacy_migrator -p apsys_qr_legacy`) après avoir vérifié
  l'intégrité (`gzip -t`) — procédure manuelle, à formaliser si la base Legacy
  devient critique en usage réel.
