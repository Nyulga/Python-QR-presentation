# Brouillon de PR — Mission « rattachement automatique portail ↔ fiches client »

> Ce fichier est un BROUILLON pour le PO : il ouvrira la vraie PR GitHub une
> fois le quota GitHub Actions réinitialisé (2026-08-01, cf. STATUS §Notes de
> calendrier). Branche source : `feat/portail-rattachement-clients` (depuis
> `a15e830`, v1.23.3) → cible `main`. Aucun `gh pr create` exécuté par cet
> exécuteur, aucun push — revue coordinateur en attente sur ce Lot 5.

## Titre proposé

```
feat(portail): rattachement auto entreprise ↔ fiches client + listes espace client (v1.24.0 → v1.27.1)
```

## Résumé

Aujourd'hui, une entreprise portail devait être rattachée **manuellement,
produit par produit**, à des numéros de série (« Accès clients »). Cette
mission automatise ce rattachement : une entreprise portail référence un ou
plusieurs **noms de fiches client** du registre intranet ; à chaque synchro
miroir réussie, tout produit expédié à ce client reçoit automatiquement son
droit d'accès portail (`portal_asset_access`), sans double saisie. Les
affectations manuelles restent disponibles en complément et les révocations
manuelles sont toujours respectées (jamais réactivées par une synchro).

Dans la foulée, le PO a demandé l'extension de l'espace client (`/client`)
avec deux listes calquées sur l'intranet — **Produits** et **Bons de
livraison** — triables/filtrables, avec impression de la vue filtrée.

Cinq lots, coordination Fable 5, chaque lot revu et poussé séparément après
revue :

| Lot | Contenu | SHA (poussé) | Version |
|---|---|---|---|
| 1 | Migration portail `0002` (`portal_organization_clients`), domaine/ports/repos, service d'auto-grant + hook post-synchro (best-effort) | `4e3207a` | 1.24.0 |
| 2 | Écran intranet « Fiches client rattachées » sur la fiche entreprise (attacher/retirer, badge provenance Manuel/Synchro) | `1277f87` | 1.25.0 |
| 3 | Publication des bons de livraison au miroir : migration `alembic/mirror` `0004`, liste blanche BL dédiée (opt-in), lecture multi-tenant | `bd02248` | 1.26.0 |
| 4 | Espace client — onglets Produits/Bons de livraison, tri/filtre/recherche/pagination, impression CSS, détail BL, navigation par id opaque | `ab069b7` | 1.27.0 |
| 5 | Recette d'acceptation par routes réelles (Docker), doc ops étendue, PROD_CHECKLIST, ce brouillon de PR | *(ce commit)* | 1.27.1 |

## Architecture retenue (rappel arbitrage coordinateur)

Le rattachement est **matérialisé à la synchro** (pose des lignes
`portal_asset_access` manquantes), pas « dynamique pur » — parce que :
1. Les URLs du portail reposent sur `portal_asset_id` opaque déjà porté par
   `portal_asset_access` (jamais la série en clair) ;
2. `PortalAssetAccess.source_sync_reference` existait déjà dans le schéma
   0001, conçu pour ce cas d'usage ;
3. La synchro miroir tourne côté intranet, qui a déjà le compte
   `apsys_portal_admin` (DML complet portail) — aucun privilège nouveau,
   aucun assouplissement de l'étanchéité entre bases.

La visibilité des bons de livraison est, elle, **dérivée à la lecture** (≥1
produit accessible), jamais matérialisée dans `portal_asset_access`.

## Changements par domaine

### Base de données (2 migrations, chaînes indépendantes)

- `alembic/portal/versions/0002_portal_organization_clients.py` : table
  `portal_organization_clients` (rattachement entreprise ↔ nom de client,
  UNIQUE `(organization_id, client_name_normalized)`). **Hors**
  `REQUIRED_PORTAL_TABLES` (le compte public ne la lit pas — choix
  documenté, évite un GRANT public inutile).
- `alembic/mirror/versions/0004_mirror_delivery_notes.py` : tables
  `mirror_public_delivery_notes` + `mirror_public_delivery_note_lines`
  (publication BL selon liste blanche). **Incluses** dans
  `REQUIRED_MIRROR_TABLES` (le compte public a déjà `GRANT SELECT` base
  entière).

### Domaine / Application

- `app/domain/portal/` : entité `PortalOrganizationClient`, port repository.
- `app/domain/portal_repositories/portal_organization_clients.py` : repo SQL
  (`add` idempotent/réactivant, `deactivate` scopé org, `grant_from_sync`
  additif — jamais de réactivation d'un droit révoqué).
- `app/application/portal/auto_grant.py` : `PortalAutoGrantService` pur
  (normaliseur injecté), idempotent, audité (série masquée).
- `app/application/portal/organization_clients.py` : service intranet
  attach/detach/list.
- `app/application/settings/portal_auto_grant.py` : câblage best-effort aux
  deux déclencheurs de synchro existants (boucle de fond + bouton manuel).
- `app/domain/mirror_sync.py` : `PUBLIC_DELIVERY_NOTE_FIELDS` +
  `clean_public_delivery_note_fields` + `_sync_public_delivery_notes`
  (DELETE+INSERT, opt-in strict, jamais `rows_json` brut, jamais
  `created_by_username`).
- `app/domain/public_mirror.py` : `read_public_products_for_serials`,
  `read_public_delivery_notes_for_serials`, `read_public_delivery_note_detail`
  (multi-tenant, `None` générique anti-énumération).
- `app/application/portal/catalog.py` : `PortalCatalogService` (agrège droits
  + lecteurs miroir, tri/filtre/pagination EN MÉMOIRE — limite assumée,
  documentée, revisiter si un client dépasse plusieurs milliers d'assets).

### Présentation

- `app/web/routes/portal_admin.py` : routes `POST .../clients` (rattacher)
  et `POST .../clients/{id}/deactivate` (retirer) ; template
  `admin/portal_organization_detail.html` (bloc rattachement + badge
  provenance).
- `app/web/routes/settings.py` + `app/application/settings/fiche_publique.py` :
  réglage BL dans l'écran Sync SQL existant (mêmes cases à cocher que
  produits/bundles).
- `app/portal_web/routes.py` : `GET /client/products`,
  `GET /client/delivery-notes`, `GET /client/delivery-notes/{serial}` ;
  6 nouveaux `RateLimiter` dédiés.
- `app/static/css/pages/portal-catalog.css` : vue imprimable (`@media
  print`).

### Tests (par lot, détail dans `STATUS_PORTAIL_RATTACHEMENT_CLIENTS.md`)

- Unitaires domaine/service sur fakes (normalisation, multi-org, idempotence).
- Intégration Docker/MariaDB réelle par lot (migrations, synchro, auto-grant,
  lecteurs multi-tenant) — voir sections « Livraison Lot N » du STATUS pour
  le détail des suites et compteurs.
- HTTP bout-en-bout avec services/lecteurs injectés (`test_portal_admin.py`,
  `test_portal_web_catalog.py`, `test_portal_web_auth.py`).
- **Nouveau (Lot 5)** : `tests/test_recette_acceptance_portail_rattachement.py`
  — recette PAR ROUTES RÉELLES sur 3 bases MariaDB réelles simultanées
  (principale + portail + miroir, testcontainers), AUCUN service/lecteur
  injecté côté espace client : prouve le parcours complet de bout en bout
  (création entreprise → rattachement → synchro réelle → connexion cliente →
  listes → détail BL → fiche produit → révocation → re-synchro sans
  réactivation), les colonnes non publiées absentes, le multi-tenant, et
  l'anti-énumération. Détail exact des routes/requêtes exercées et des
  résultats observés : STATUS §Livraison Lot 5.

## Impacts déploiement (NAS)

Aucun changement de comportement pour un déploiement qui n'active QUE le
portail existant (mission « espace client » antérieure) — cette mission
**étend** le portail, elle ne le remplace pas.

1. `docker compose build` (toutes les images) **avant** toute migration —
   piège connu, rappelé dans la doc ops.
2. `docker compose run --rm portal-migrate upgrade` (→ 0002).
3. `docker compose run --rm mirror-migrate upgrade` (→ 0004 — déjà comprise
   dans la commande existante du §7 `PROD_CHECKLIST.md`, rien de nouveau à
   taper).
4. Redéployer intranet + app publique.
5. **Aucun nouveau compte SQL, aucun nouveau GRANT.**
6. Fonctionnalité inerte tant que : (a) aucun rattachement de fiche client
   n'est créé, et (b) aucune case du réglage BL n'est cochée (opt-in strict
   des deux côtés) — un déploiement « silencieux » ne change rien pour les
   clients déjà actifs.

Procédure complète, scénario de validation terrain, dépannage :
`docs/database/PORTAL_CLIENT_OPERATIONS.md` (§2, §3bis, §3ter, §6).

## Plan de test pour la revue de la PR

1. Relire les 5 sections « Livraison Lot N » de
   `docs/ai/STATUS_PORTAIL_RATTACHEMENT_CLIENTS.md` (écarts signalés et
   arbitrages déjà tranchés par le coordinateur).
2. Rejouer `tests/test_recette_acceptance_portail_rattachement.py` seule
   (Docker requis, ~6-7 min avec 3 conteneurs MariaDB) pour une preuve rapide
   du parcours complet.
3. Suite complète AVEC Docker (0 échec / 0 skip attendu) avant merge —
   `ruff check app scripts tests`, `bandit -r app scripts -c pyproject.toml
   -ll` (0 Medium/High), `mypy` sans nouvelle erreur.
4. Dérouler le scénario de validation terrain de
   `PORTAL_CLIENT_OPERATIONS.md` §3 sur le NAS après déploiement, avant
   d'ouvrir à un vrai client.

## Points de vigilance pour le reviewer

- **Tri/filtre/pagination du catalogue client EN MÉMOIRE (pas SQL)** — accepté
  par le coordinateur en revue Lot 4 comme limite assumée (volume modeste par
  client), seuil de revisite documenté (plusieurs milliers d'assets).
- **`normalized_serial` ajouté aux lignes du détail BL** (extension du
  lecteur Lot 3, ratifiée en revue Lot 3/4) : clé strictement interne,
  retirée avant tout rendu, deux tests dédiés le prouvent (service + HTML).
- **Table `portal_organization_clients` volontairement hors
  `REQUIRED_PORTAL_TABLES`** (le compte public ne la lit pas) — choix
  documenté à 3 endroits (migration, schema_validation, STATUS Lot 1).
- **Retrait d'un rattachement ≠ révocation des droits déjà posés** (décision
  PO §2.3) — rappelé dans le docstring `deactivate` ET dans la doc ops §3bis ;
  un reviewer habitué à un modèle « cascade » doit lire cet arbitrage avant
  de le signaler comme un bug.
- **Aucune vérification manuelle en navigateur réel** pour les gabarits des
  Lots 2/4 (rendu HTML relu + tests HTTP bout-en-bout) — le Lot 5 comble
  partiellement ce point en rejouant le parcours par vraies requêtes HTTP
  (pas de navigateur, mais plus proche des conditions réelles que les tests à
  services injectés des lots précédents).
- **Warning best-effort « Auto-grant portail post-synchro indisponible »** :
  normal s'il apparaît isolément (gap-lock MariaDB théorique entre deux
  synchros simultanées, cf. revue Lot 1) ; à surveiller seulement s'il se
  répète — documenté dans la doc ops §6.
- **Quota GitHub Actions épuisé jusqu'au 2026-08-01** : la CI sera rouge sur
  le push de cette branche jusqu'au reset — ne pas diagnostiquer, ne pas
  merger avant.
