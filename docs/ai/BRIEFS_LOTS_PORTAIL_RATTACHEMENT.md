# BRIEFS — Mission rattachement automatique portail ↔ fiches client

Un brief par lot, émis par le coordinateur après revue du lot précédent.
Lire d'abord `missions/MISSION_PORTAIL_RATTACHEMENT_CLIENTS.md` (fiche) et
`STATUS_PORTAIL_RATTACHEMENT_CLIENTS.md` (règles + ancrages).

---

## BRIEF LOT 1 — Migration 0002 + auto-grant post-synchro (Opus 4.8 · high) — ÉMIS

**Bump : 1.24.0** (MINOR : migration + comportement nouveau).

### Objectif

Tout produit du miroir public dont le `client` correspond à un nom rattaché à
une entreprise portail active reçoit automatiquement son droit d'accès
(`portal_asset_access`) au passage de la synchro miroir. Additive only.

### Livrables

1. **Migration portail 0002** (`alembic/portal/versions/0002_...`) : table
   `portal_organization_clients` —
   `id` PK · `organization_id` FK `portal_organizations.id` (CASCADE) ·
   `client_name` (VARCHAR 150, saisie d'origine) ·
   `client_name_normalized` (VARCHAR 150, indexée) ·
   `is_active` BOOL défaut 1 · `created_at`/`updated_at` (convention portail).
   Contrainte UNIQUE `(organization_id, client_name_normalized)`.
   Downgrade propre. `REQUIRED_PORTAL_TABLES` mis à jour
   (`app/core/schema_validation.py`) — ⚠️ le compte public ne lisant PAS cette
   table, vérifier que la validation de schéma côté public N'EXIGE PAS de la
   voir (sinon même angle mort que le grant `alembic_version`, leçon
   2026-07-21 : soit la retirer du required côté public, soit documenter le
   GRANT — préférence : ne pas l'exiger côté public).
2. **Domaine** (`app/domain/portal/`) : entité `PortalOrganizationClient`
   (frozen dataclass), port repository (liste par org, liste normalisée
   active globale, add/deactivate), implémentation infrastructure.
3. **Application** (`app/application/portal/`) : service d'auto-grant —
   entrée = lignes miroir publiées `(normalized_serial, client)` du run de
   synchro ; pour chaque correspondance mappage actif × organisation active :
   UPSERT `portal_asset_access` clé `(organization_id, normalized_serial)` :
   absente → créer (générateur d'`portal_asset_id` opaque EXISTANT des grants
   manuels — réutiliser, ne pas dupliquer ; `source_sync_reference` = réf du
   run) ; active → intoucher ; révoquée (`revoked_at`/`is_active=False`) →
   NE JAMAIS réactiver. Transaction en couche application, jamais dans le repo.
4. **Hook post-synchro** : appelé UNIQUEMENT après une synchro miroir RÉUSSIE
   (échec synchro = aucun grant). Brancher au point de déclenchement intranet
   existant de `mirror_sync` — ne PAS modifier la logique de publication du
   miroir elle-même. Si le mappage est vide : no-op silencieux (coût nul).
5. **Journalisation** : audit portail `portal_audit_logs` event
   `asset_access.auto_granted` (metadata : org, compte de série MASQUÉ via
   `rules.mask_serial`, run) + `record_system_event` intranet (catégorie
   existante) avec le décompte de grants posés par run.

### Tests exigés (suite complète AVEC Docker 0/0 à la fin)

- Unitaires domaine : normalisation (casse/espaces type `'KAISER '`),
  correspondance multi-noms, org inactive ignorée, mappage inactif ignoré.
- Intégration (testcontainers) : parcours synchro → grants posés ; idempotence
  (2 runs = zéro doublon) ; révocation manuelle respectée au run suivant ;
  produit ré-expédié autre client = droit ajouté sans retrait de l'ancien ;
  multi-tenant (produit visible chez E seule).
- Concurrence : 2 auto-grants simultanés sur la même clé → 1 seule ligne
  (contrainte UNIQUE + gestion du conflit ; cf. pattern deadlock 1213 C7 —
  retry borné DANS le test seulement si flaky avéré).
- Non-régression : tests portail existants (C5) inchangés et verts.

### Interdits / pièges

- JAMAIS de DELETE+INSERT sur `portal_asset_access` (URLs clientes = ids
  stables). JAMAIS de série en clair dans URLs/logs/audit.
- Aucun droit SQL nouveau pour `apsys_portal_public` (il ne lit pas la
  nouvelle table). Aucun changement `.env*` requis (l'intranet a déjà
  `apsys_portal_admin`).
- Zéro modification de `mirror_sync.py` au-delà du point d'accroche post-succès.
- Pas d'UI dans ce lot (Lot 2). Pas de Legacy (mission E).

### Livraison

Commit unique (pas d'amend), STATUS mis à jour (section Lot 1 : commit, durée
suite, écarts éventuels), en attente de revue coordinateur.

---

## BRIEF LOT 2 — Écran rattachement intranet (Sonnet 5 · medium) — ÉMIS (2026-07-22)

**Bump : 1.25.0** (MINOR : fonctionnalité nouvelle, aucune migration).

### Objectif

Le superadmin rattache des fiches client du registre intranet à une entreprise
portail, depuis la page de détail entreprise existante — l'auto-grant du Lot 1
(déjà livré, VALIDÉ) fait le reste à la synchro suivante. Aucune migration :
la table `portal_organization_clients` (0002) et TOUT le repository
(`add` / `deactivate` / `list_for_organization`, idempotence ON DUPLICATE KEY)
existent déjà — ce lot est de la présentation + un mince service application.

### Ancrages (vérifiés en revue Lot 1)

- Page cible : `admin_portal_organization_detail`
  (`app/web/routes/portal_admin.py:246`, GET
  `/admin/portal/organizations/{organization_id}`).
- RBAC : `_guard` existant de la page (`portal_admin.py:94`,
  `require_web_user(..., permission="portail.administrer")`) — le réutiliser
  tel quel, aucune permission nouvelle.
- Repo prêt : `SqlPortalOrganizationClientRepository`
  (`app/domain/portal_repositories/portal_organization_clients.py`) —
  `add` réactive un rattachement retiré (ON DUPLICATE KEY), `deactivate`
  vérifie l'appartenance org dans le WHERE.
- Normalisation : `ClientRepository.normalize` appelée en couche
  application/présentation INTRANET (jamais importée dans
  `app/application/portal/*` — garde-fou `test_portal_architecture.py`).
- Registre : table `clients` (base principale) — sélection parmi les fiches
  ACTIVES ; le nom stocké = saisie d'origine (`client_name`) + normalisé.
- Provenance d'un droit : `source_sync_reference` (synchro, préfixe
  `mirror-sync `) vs `source_asset_reference` (manuel) sur
  `PortalAssetAccess` — déjà en base, il n'y a qu'à l'AFFICHER.

### Livrables

1. **Bloc « Fiches client rattachées »** sur la page détail entreprise :
   liste des rattachements (nom d'origine + forme normalisée + état), ajout
   par sélection dans le registre `clients` actif (select ou datalist —
   réutiliser le pattern de formulaire existant de la page), retrait
   (= `deactivate`, PAS de suppression). Messages via le paramètre `msg`
   existant. POST → redirect (pattern des autres actions de la page).
2. **Routes** : `POST /admin/portal/organizations/{id}/clients` (ajout) et
   `POST /admin/portal/clients/{mapping_id}/deactivate` (retrait, org vérifiée).
   Guard + rate-limit/CSRF au même niveau que les routes voisines.
3. **Provenance visible** : dans la liste des produits accessibles de la page,
   colonne/badge « manuel / synchro » dérivé des deux champs source.
4. **Audit** : événements portail pour ajout/retrait de rattachement
   (nouvelles constantes `rules.py`, pattern `EVENT_ASSET_AUTO_GRANTED`) —
   metadata SANS donnée sensible (nom de client OK : c'est une donnée
   d'administration intranet, pas une série).
5. Rappel sur la page : « les droits se posent à la prochaine synchro miroir »
   + lien/bouton vers le déclencheur de synchro EXISTANT (ne pas en créer).

### Tests exigés (suite complète AVEC Docker 0/0 à la fin)

- Routes : ajout (normalisation appliquée, doublon idempotent → réactivation),
  retrait, appartenance org (retrait d'un mapping d'une AUTRE org → refus),
  RBAC (sans permission → refus), rendu de la provenance manuel/synchro.
- Non-régression : tests portal_admin existants inchangés et verts.

### Interdits / pièges

- AUCUNE migration, AUCUN droit SQL nouveau, AUCUN changement `.env*`.
- Ne PAS importer `ClientRepository` dans `app/application/portal/*`.
- Ne PAS toucher au service auto-grant ni à `grant_from_sync` (Lot 1 validé).
- Retrait d'un rattachement ≠ révocation des droits déjà posés (décision PO
  §2.3 — le docstring de `deactivate` le rappelle).
- Jamais de série en clair dans l'audit (les rattachements n'en portent pas).

### Livraison

Commit unique (pas d'amend, pas de push), STATUS section Lot 2 remplie
(commit, durée suite, écarts), en attente de revue coordinateur.

## BRIEF LOT 3 — Publication des bons de livraison au miroir (Opus 4.8 · high) — ÉMIS (2026-07-22)

**Bump : 1.26.0** (MINOR : migration miroir + réglage + extension synchro).

### Objectif

Publier les bons de livraison au miroir public derrière une liste blanche de
colonnes DÉDIÉE (même philosophie que la fiche publique : le client ne verra
QUE ce qui est coché), pour que l'espace client (Lot 4) puisse lister les BL —
ceux des bundles ET ceux de produits seuls (décision PO §2.7). Ce lot livre la
DONNÉE + les fonctions de lecture multi-tenant ; l'UI est le Lot 4.

### Ancrages (vérifiés en revue Lot 2)

- Chaîne miroir : `alembic/mirror`, dernière révision
  `0003_mirror_bundle_public_token` → ce lot = **0004**. Contrairement à la
  base portail, les nouvelles tables MIROIR doivent être AJOUTÉES à
  `REQUIRED_MIRROR_TABLES` (`app/core/schema_validation.py:74`) : le compte
  public a un `GRANT SELECT ON apsys_qr_mirror.*` au niveau BASE → pas
  d'angle mort `information_schema`, aucun grant nouveau.
- Pattern liste blanche : `MirrorSyncService.PUBLIC_BUNDLE_FIELDS`
  (`app/domain/mirror_sync.py:92`), `clean_public_bundle_fields` (:199),
  écran réglages `app/web/routes/settings.py:193/215` + traitement du POST
  `app/application/settings/fiche_publique.py:35`
  (`form.getlist("public_bundle_fields[]")`) — dupliquer la MÉCANIQUE pour
  les BL (`PUBLIC_DELIVERY_NOTE_FIELDS` + `clean_public_delivery_note_fields`
  + clé de réglage dédiée + bloc de cases dans le template réglages).
- Source : `DeliveryNote` (`app/domain/models.py:729`) — en-tête `serial`
  (BL-xxxxxx, figure sur le papier du client : PUBLIABLE), `order_number`,
  `product_count`, `bundle_count`, `created_at` ; snapshot `rows_json`
  (structure exacte : `app/domain/repositories/delivery_note.py:36-71`) =
  `{"fields": [{id,label}], "rows": [{serial, product_family, sous_ensemble,
  reference_code, reference_designation, bundle_serial, values: {field_id:
  valeur}}], "bundles": [{serial,label,count}]}`.
  `created_by_user_id`/`created_by_username` : JAMAIS publiés.
- Synchro : nouvelle `_sync_public_delivery_notes(target)` appelée dans le
  `run` existant, pattern `_sync_public_bundles` (`mirror_sync.py:389`) —
  DELETE+INSERT (pattern miroir OK : c'est le PORTAIL qui exige des ids
  stables, pas le miroir), compteur `counts["mirror_public_delivery_notes"]`.
- Lecture publique existante : `app/domain/public_mirror.py` (pattern
  `read_public_bundle_by_token` etc.) — y loger les nouveaux lecteurs.

### Livrables

1. **Migration miroir 0004** : `mirror_public_delivery_notes` (en-tête —
   `serial` UNIQUE + colonnes/payload publiés selon la liste blanche) +
   `mirror_public_delivery_note_lines` (lignes — CHAQUE ligne porte le
   **n° de série produit NORMALISÉ** pour la jointure de visibilité avec
   `portal_asset_access` à la lecture, `bundle_serial` éventuel pour le lien
   fiche bundle, et les valeurs publiées de la ligne). Downgrade propre.
   `REQUIRED_MIRROR_TABLES` mis à jour (ici il le FAUT, cf. ancrages).
2. **Liste blanche BL** : `PUBLIC_DELIVERY_NOTE_FIELDS` (champs d'en-tête
   fixes : n° BL, n° commande, date, compteurs…) + sélection des colonnes
   logistiques dynamiques du snapshot (par id de champ, libellés du
   snapshot) ; nettoyage strict façon `clean_public_bundle_fields` ; réglage
   dans l'écran fiche publique existant, même UX cases à cocher ; **défaut =
   rien de coché** (opt-in explicite, rien ne fuit sans décision PO).
3. **Extension synchro** : publication de TOUS les BL selon la liste blanche
   (le filtrage par entreprise est fait À LA LECTURE, pas à la publication) ;
   liste blanche vide = tables miroir BL vides (+ compteur à 0). Aucune
   modification de la publication produits/bundles existante.
4. **Lecture multi-tenant (consommée par le Lot 4)** — fonctions domaine à
   côté des lecteurs publics existants : lister les BL dont ≥1 ligne
   correspond à un ensemble de séries normalisées accessibles (celles de
   l'entreprise via `portal_asset_access`) ; détail d'un BL ne renvoyant QUE
   les lignes accessibles (et les bundles dont ≥1 produit accessible).
   Réponses génériques (None) pour un BL inaccessible — anti-énumération.
5. **Tests** (suite complète AVEC Docker 0/0) : colonne non cochée ABSENTE
   des tables miroir (prouvé par requête) ; `created_by_username` jamais
   publié quel que soit le réglage ; idempotence DELETE+INSERT ; compteur ;
   lecture multi-tenant (BL visible si ≥1 produit accessible, détail filtré,
   BL 100 % inaccessible invisible, BL mixte bundle+solo) ; liste blanche
   vide = zéro publication ; non-régression synchro produits/bundles et
   auto-grant Lot 1.

### Interdits / pièges

- JAMAIS `rows_json` recopié brut au miroir — uniquement les valeurs des
  colonnes cochées, extraites champ par champ.
- JAMAIS `created_by_username` / `created_by_user_id` côté miroir.
- Aucun droit SQL nouveau, aucun changement `.env*`, aucune migration portail.
- Ne pas toucher `portal_asset_access` ni l'auto-grant (Lots 1-2 validés) ;
  la visibilité BL est DÉRIVÉE à la lecture, jamais matérialisée.
- Pas d'UI espace client dans ce lot (Lot 4) ; le réglage intranet des cases
  à cocher, lui, en fait partie.
- Le déploiement NAS ajoutera `mirror-migrate upgrade` (0004) — à noter dans
  le CHANGELOG (la doc ops complète est le Lot 5).

### Livraison

Commit unique (pas d'amend, pas de push), STATUS section Lot 3 remplie
(commit, durée suite, écarts), en attente de revue coordinateur.

## BRIEF LOT 4 — Espace client : listes, tri, impression (Sonnet 5 · medium) — ÉMIS (2026-07-22)

**Bump : 1.27.0** (MINOR : nouvelles routes espace client).

### Objectif

Donner à l'espace client (`/client`) les deux listes décidées par le PO :
onglet **Produits** (tous les produits accessibles de l'entreprise) et onglet
**Bons de livraison** (BL contenant ≥1 produit accessible — bundles ET
produits seuls), avec tri + filtre + recherche **uniquement sur les colonnes
PUBLIÉES**, et une **vue imprimable de la liste filtrée** (CSS print — PAS
d'export Excel, décision PO). Clic produit → fiche publique existante (id
opaque) ; clic BL → page détail (lignes accessibles seules, liens vers fiches
produit/bundle). Règle absolue inchangée : le client ne voit QUE ce qui est
coché pour la fiche publique / la liste blanche BL.

### Ancrages (vérifiés en revue Lot 3)

- Routes espace client : `app/portal_web/routes.py` — `GET /client` (:233,
  session + `force_password_change` + `_base_context`), `POST /client/search`
  (:272, limiteurs AVANT base + CSRF session), `GET
  /client/assets/{portal_asset_id}` (:328, REVÉRIFIE le droit à chaque
  affichage). Templates : `app/templates/portal/` (home.html, login.html,
  password.html) — MÊME design public. Composition :
  `app/portal_web/composition.py` (`PortalWebServices`, limiteurs
  `RateLimiter` :53-58 — en ajouter pour les nouvelles routes de liste sur le
  même pattern que `asset_view_session_limiter`).
- Droits de l'entreprise : `portal_asset_access.list_for_organization`
  (`app/domain/portal_repositories/portal_asset_access.py:299`) — source de
  l'ensemble des séries normalisées accessibles ET du mapping série →
  `portal_asset_id` opaque (les liens produit n'exposent JAMAIS la série en
  URL).
- Lecteurs BL livrés au Lot 3 (`app/domain/public_mirror.py`) :
  `read_public_delivery_notes_for_serials(normalized_serials)` (en-têtes +
  `accessible_line_count`, payload = `header_fields` + `line_columns` +
  `bundles`) et `read_public_delivery_note_detail(serial, normalized_serials)`
  (lignes accessibles seules, bundles filtrés, `None` générique). Les
  descripteurs `line_columns` du payload donnent l'ordre et les libellés des
  colonnes — NE PAS deviner les libellés côté template.
- Liste produits : réutiliser la lecture miroir des fiches publiques
  existante (`public_mirror.py`, colonnes = liste blanche produits) jointe
  aux droits `list_for_organization` — aucune colonne hors liste blanche.
- Fiche produit/bundle : routes portail existantes par id opaque ; pour un
  bundle du BL, même mécanique d'accès que depuis la fiche produit
  (réutiliser `sanitize_public_bundle` / `bundle_assets_by_family` de
  `app/portal_web/fiche.py` si besoin).
- Anti-énumération : mêmes constantes génériques
  (`GENERIC_NOT_FOUND_MESSAGE`, `GENERIC_NOT_FOUND_REDIRECT`) — un BL
  inexistant, révoqué ou d'une autre entreprise = MÊME réponse.

### Livrables

1. **Onglet Produits** : tableau des produits accessibles, colonnes = liste
   blanche produits publiée au miroir ; tri par colonne, filtre/recherche
   côté serveur SUR CES COLONNES SEULEMENT ; pagination page 50 ; liens fiche
   par `portal_asset_id`.
2. **Onglet Bons de livraison** : tableau des BL visibles
   (`read_public_delivery_notes_for_serials`), colonnes d'en-tête publiées +
   nombre de produits accessibles ; tri/filtre/recherche mêmes règles ;
   pagination page 50 ; clic → détail.
3. **Détail BL** (`GET /client/delivery-notes/{serial}` — le n° de BL figure
   sur le papier du client : PUBLIABLE en URL, contrairement aux séries
   produit) : en-tête publié, lignes accessibles rendues avec les
   `line_columns` du payload, liens produits par id opaque, bundles filtrés
   avec lien fiche bundle ; `None` du lecteur → redirection générique.
4. **Impression** : vue imprimable de la LISTE FILTRÉE COURANTE (CSS
   `@media print` sur la même page — pas de PDF serveur, pas d'export Excel) ;
   l'impression reflète exactement tri + filtres appliqués.
5. **Sécurité** : session obligatoire + `force_password_change` + limiteurs
   (nouveaux `RateLimiter` session/IP sur listes et détail, valeurs alignées
   sur l'existant §11) ; tri/filtre/pagination en GET + query params (pas
   d'état, pas de CSRF nécessaire) ; aucune série produit en URL ni dans le
   HTML hors colonnes publiées.
6. **Tests** (suite complète AVEC Docker 0/0) : multi-tenant (entreprise A ne
   voit ni les produits ni les BL de B — liste ET détail) ; anti-énumération
   (BL inexistant = BL inaccessible = même réponse) ; **aucune colonne non
   publiée dans le HTML rendu (prouvé par test sur le contenu de la réponse,
   type `SECRET-FAMILY`)** ; tri/filtre/pagination ; rate-limit ; parcours
   liste → détail → fiche produit par id opaque ; non-régression
   recherche/fiche existantes.

### Interdits / pièges

- AUCUNE requête vers la base source intranet : l'espace client ne lit QUE le
  miroir + la base portail (comptes/droits) — comme aujourd'hui.
- Pas de série produit brute en URL ni dans le HTML (les `normalized_serial`
  des lignes BL ne sont JAMAIS rendus — seuls les `portal_asset_id` opaques
  sortent).
- Ne pas toucher la synchro, les lecteurs Lot 3, ni l'auto-grant (validés) ;
  si un manque apparaît dans un lecteur, le signaler en écart plutôt que le
  modifier silencieusement.
- Pas d'export Excel (décision PO) ; impression = CSS print de la vue.
- Design = design public ACTUEL (pas de refonte) ; zéro mention Legacy.
- Rate-limiters AVANT tout accès base, réponses génériques (pattern §11).

### Livraison

Commit unique (pas d'amend, pas de push), STATUS section Lot 4 remplie
(commit, durée suite, écarts), en attente de revue coordinateur.

## BRIEF LOT 5 — Recette + doc ops (Sonnet 5 · medium) — ÉMIS (2026-07-22)

**Bump : 1.27.1** (PATCH : recette + documentation, sauf si un correctif de
code sort de la recette — alors MINOR et l'expliquer dans le STATUS).

### Objectif

Clore la mission : prouver le parcours d'acceptation de bout en bout par
routes réelles, livrer la documentation d'exploitation pour le déploiement
NAS, et préparer le brouillon de PR. AUCUNE nouvelle fonctionnalité.

### Ancrages (vérifiés en revue Lot 4)

- Critères d'acceptation : fiche
  `docs/ai/missions/MISSION_PORTAIL_RATTACHEMENT_CLIENTS.md` **§7** (:129).
- Doc ops existante à ÉTENDRE (pas de nouveau fichier) :
  `docs/database/PORTAL_CLIENT_OPERATIONS.md` (créée à la mission espace
  client, PR #41 — structure déploiement/exploitation/dépannage à respecter).
- Checklist prod : `docs/PROD_CHECKLIST.md` = référence unique de déploiement
  (règle mission stabilisation, PR #34) — y ajouter les étapes nouvelles,
  ne pas dupliquer le contenu de PORTAL_CLIENT_OPERATIONS.md (renvoi).
- Chaîne migrations à documenter : portail `alembic upgrade` → 0002
  (`portal_organization_clients`) ; miroir `mirror-migrate upgrade` → 0004
  (`mirror_public_delivery_notes` + lignes). ⚠️ Piège recette connu (mémoire
  PO) : `docker compose build` de TOUTES les images (dont `migrate`) AVANT
  tout `upgrade`.
- Parcours complet livré aux Lots 1-4 : rattachement fiche client (écran
  `admin_portal_organization_detail`, Lot 2) → synchro miroir (auto-grant
  Lot 1 + publication BL Lot 3, réglage liste blanche BL écran Sync SQL) →
  espace client `/client/products`, `/client/delivery-notes`,
  `/client/delivery-notes/{serial}` (Lot 4).

### Livrables

1. **Recette d'acceptation automatisée** : un test (ou module de tests)
   rejouant le §7 de la fiche PAR ROUTES RÉELLES sur Docker — création
   entreprise + rattachement fiche client via l'écran admin (POST réels) →
   synchro miroir réelle (produits + BL, liste blanche BL cochée) → connexion
   espace client → liste produits (tri/filtre) → liste BL → détail BL → fiche
   produit par id opaque → vérifs anti-fuite (colonne non cochée absente,
   série produit absente du HTML, entreprise B ne voit rien). Réutiliser les
   harnais existants ; si un point du §7 n'est pas automatisable, le
   documenter comme étape de recette manuelle chiffrée dans la doc ops.
2. **`docs/database/PORTAL_CLIENT_OPERATIONS.md` étendu** : déploiement
   (ordre exact : build images → migration portail 0002 → mirror-migrate
   0004 → restart), exploitation du rattachement (rattacher/retirer une
   fiche client, lire le badge provenance Manuel/Synchro, sémantique
   additive + « révoqué jamais réactivé », événement système `system`/info
   du décompte auto-grant), réglage liste blanche BL (opt-in, défaut rien),
   dépannage (BL absents côté client = liste blanche vide OU aucun produit
   accessible ; warning « Auto-grant portail post-synchro indisponible » =
   surveiller si répété, cf. note gap-lock revue Lot 1).
3. **`docs/PROD_CHECKLIST.md`** : nouvelles étapes de déploiement de la
   mission (renvoi vers la doc ops pour le détail).
4. **Brouillon de PR** (fichier `docs/ai/PR_DRAFT_PORTAIL_RATTACHEMENT.md`) :
   titre, résumé par lot (SHAs), impacts déploiement, plan de test — le PO
   ouvrira la PR après le reset du quota CI (2026-08-01).
5. **STATUS** : section Lot 5 + suite complète Docker 0/0.

### Interdits / pièges

- AUCUN changement de comportement applicatif (recette + doc seulement) ;
  si la recette révèle un bug, LE SIGNALER en écart dans le STATUS avec le
  correctif minimal proposé — le coordinateur arbitre avant tout correctif
  non trivial.
- Ne rien committer qui contienne l'IP réelle du NAS (placeholder
  192.168.0.10) ni aucun secret — la doc ops référence les variables d'env
  par NOM uniquement.
- Pas de renumérotation de version des lots déjà validés ; CHANGELOG 1.27.1.

### Livraison

Commit unique (pas d'amend, pas de push), STATUS section Lot 5 remplie
(commit, durée suite, écarts), en attente de revue coordinateur — dernière
revue avant la PR unique de la mission.
