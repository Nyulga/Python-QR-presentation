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

## BRIEF LOT 3 — Publication des bons de livraison au miroir (Opus 4.8 · high) — à émettre après revue Lot 2

Esquisse : migration `alembic/mirror` (tables `mirror_public_delivery_notes` +
lignes, réf. bundles/produits par n° de série normalisé) ; liste blanche de
colonnes BL côté intranet (réglage de publication, même principe/pattern que
`PUBLIC_BUNDLE_FIELDS` / `clean_public_bundle_fields`) ; extension
`_sync_public_delivery_notes` dans le run de synchro existant (DELETE+INSERT,
compteur dans `counts`) ; JAMAIS `rows_json` brut ni `created_by_username`.
Décision PO : BL des bundles ET BL de produits seuls. Multi-tenant à la
lecture : BL visible si ≥1 produit accessible ; détail = lignes accessibles
seulement. Bump 1.26.0.

## BRIEF LOT 4 — Espace client : listes, tri, impression (Sonnet 5 · medium) — à émettre après revue Lot 3

Esquisse : onglets Produits / Bons de livraison dans l'espace client
(design public actuel) ; tri + filtre + recherche uniquement sur les colonnes
PUBLIÉES ; pagination (page 50, pattern C4) ; vue imprimable de la liste
filtrée (CSS print, PAS d'export Excel — décision PO) ; clic produit → fiche
publique (route portail existante, id opaque) ; clic BL → détail (produits +
bundles → fiches publiques) ; rate-limit session existant appliqué aux
nouvelles routes ; tests verrous type C5 (multi-tenant, anti-énumération,
aucune colonne non publiée dans le HTML — prouvé par test). Bump 1.27.0.

## BRIEF LOT 5 — Recette + doc ops (Sonnet 5 · medium) — à émettre après revue Lot 4

Esquisse : suite complète Docker, parcours d'acceptation §7 de la fiche rejoué
via routes réelles (expédition → synchro → liste → impression → fiche),
`PORTAL_CLIENT_OPERATIONS.md` (déploiement 0002 + mirror-migrate +
exploitation du rattachement + dépannage), `PROD_CHECKLIST.md`, brouillon PR.
Bump patch si recette/doc seule.
