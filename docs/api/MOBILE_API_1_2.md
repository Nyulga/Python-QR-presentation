# Contrat API mobile 1.2 (Innled QR)

> **Livrable du Lot C4** (mission durcissement backend). Consommé par le futur
> **Lot D5 Android** (Codex). Décisions figées avec Codex le 2026-07-16
> (`docs/ai/MISSION_PARTAGEE_MOBILE_1_2_CLAUDE_CODEX.md`). Version backend
> introductrice : **1.22.0**.
>
> **Chaque affirmation de ce contrat est adossée à un test** — la colonne
> « Test » de chaque section pointe le fichier qui la vérifie. Rien n'est promis
> ici qui ne soit prouvé côté serveur.
>
> **Invariant de compatibilité** : l'APK **1.1.2 (vc103)** fonctionne SANS
> modification. Tout ce que 1.2 ajoute est **additif** (nouveaux champs, nouveaux
> endpoints, en-tête optionnel) ou **opt-in** (pagination). Les endpoints et
> réponses historiques sont inchangés.

## 1. Détection de capacités (`api_capabilities`)

Le payload de session (`POST /api/mobile/login` **et** `GET /api/mobile/me`)
porte un tableau **additif** `api_capabilities` — des noms de capacités STABLES,
**distincts des permissions RBAC** (« fonction techniquement disponible côté
serveur » vs « utilisateur autorisé »). Une capacité absente = non supportée
(l'APK retombe sur le comportement 1.1.2).

| Capacité | Signification |
|---|---|
| `rbac.permissions` | Le payload expose `permissions: [string]` (déjà en 1.18.0). |
| `products.cursor_pagination` | `/api/mobile/products` accepte la pagination curseur (§2). |
| `batch.scan_check` | `POST /api/mobile/batch/scan/check` disponible (§3.1). |
| `batch.status_transition` | `POST /api/mobile/batch/status` disponible (§3.2). |
| `idempotency.v1` | En-tête `Idempotency-Key` honoré sur les batchs mutants (§4). |
| `scan.return_sav` | Retour SAV au scan d'un produit expédié (§9, addendum C4). |
| `scan.ship` | Action d'expédition proposée au scan d'un produit en stock (§9, C4bis). |

*Test* : `tests/test_mobile_products_pagination.py::test_login_advertises_pagination_capability`
(+ la liste complète est figée dans `app/api/routes/mobile_payloads.py::MOBILE_API_CAPABILITIES`).

## 2. Pagination de `GET /api/mobile/products`

**Réponse legacy par défaut.** Sans paramètre de pagination, la réponse est
**identique** à la 1.1.2 : `products` (liste complète bornée) + `stats` + le
payload de base. Aucun champ `has_more`/`next_cursor` n'apparaît.

**Pagination OPT-IN.** Elle s'active dès qu'un de ces paramètres est présent :

| Paramètre (query) | Rôle |
|---|---|
| `cursor` | Curseur opaque renvoyé par la page précédente (absent = première page). |
| `paginated=1` | Active la pagination sans passer de curseur (première page). |
| `limit` | Taille de page souhaitée, **bornée serveur** à `mobile_products_page_size` (50). |
| `search`, `product_type`, `product_family_id`, `reference_id` | Filtres actifs (voir invalidation). |

En mode paginé, la réponse ajoute (champs **additifs**, le reste du payload de
base est conservé) :

```jsonc
{
  "products": [ /* ≤ page_size éléments, triés id DESC */ ],
  "has_more": true,
  "next_cursor": "<opaque>",   // null sur la dernière page
  "page_size": 50,
  "stats": { ... }
}
```

- **Curseur opaque et signé** : le serveur y encode l'`id` pivot (tri stable
  `id DESC`, page suivante = `id < pivot`) et une empreinte des filtres actifs.
  L'APK le renvoie **tel quel**. Un curseur falsifié/tronqué est rejeté.
- **Invalidation par changement de filtre** : si `search`/`product_type`/famille/
  référence changent entre deux pages, l'empreinte ne correspond plus →
  **HTTP 400** `{"error": "...", "error_code": "cursor_invalid"}`. L'APK repart
  de la première page.
- **Pas de dérive** : la pagination keyset (`id < pivot`) ne saute ni ne duplique
  de ligne quand des produits sont créés pendant le défilement.

*Tests* : `tests/test_mobile_products_pagination.py`
(`test_products_legacy_response_by_default`, `test_products_cursor_paginates_without_gap_or_overlap`,
`test_products_last_page_has_more_false`, `test_products_page_size_is_server_bounded`,
`test_cursor_invalidated_by_filter_change`, `test_cursor_tampered_is_rejected`).

## 3. Endpoints batch

**Format de réponse UNIQUE** pour tous les batchs : un statut global + `results[]`
aligné **exactement sur l'ordre d'entrée**. Chaque résultat :

```jsonc
{
  "client_item_id": "abc",   // écho de l'entrée (peut être null)
  "serial": "SN000123",
  "status": "ok",            // ok | error | not_applied
  "error_code": null,        // code machine si status=error
  "message": ""
}
```

L'**atomicité dépend de l'INVARIANT MÉTIER**, pas d'une règle unique.

### 3.1 `POST /api/mobile/batch/scan/check` — vérification de scans (PARTIEL)

Capacité `batch.scan_check`. Permission `scan.utiliser`. **Lecture seule**,
**succès partiel** : remplace N appels séquentiels à `GET /mobile/scan/check`.

Requête :

```jsonc
{ "csrf_token": "…", "items": [ {"client_item_id":"a","serial":"SN1"}, … ] }
```

Réponse (HTTP 200) : `status` = `ok` si tous les numéros sont exploitables,
`partial` si au moins un est en erreur. Chaque résultat valide porte le payload
de scan sous `data` (même contenu que `GET /mobile/scan/check`) ; un numéro
vide/malformé → `status="error"`, `error_code="invalid_serial"`.

*Test* : `tests/test_mobile_batch.py::test_batch_scan_check_partial_results_preserve_order`.

### 3.2 `POST /api/mobile/batch/status` — transition de statut (TOUT-OU-RIEN)

Capacité `batch.status_transition`. Permission `scan.utiliser`. **Atomique** :
un seul élément invalide ⇒ **AUCUNE écriture**. Idempotent (§4).

Requête :

```jsonc
{
  "csrf_token": "…",
  "target": "stock",                       // "stock" | "return_sav"
  "motif": "",                             // optionnel (return_sav) — motif de lot
  "items": [ {"client_item_id":"a","serial":"SN1", "motif": ""}, … ]
}
```

- **`target = "stock"`** : entrée en stock d'un lot homogène. Chaque produit doit
  être actif, au statut « Produit fabriqué » et porter une fiche de fin de
  fabrication complète (date + ordre).
- **`target = "return_sav"`** (addendum C4) : **retour SAV** d'un lot **expédié**.
  Chaque produit doit être actif et au statut « Expédié » (`SHIPPED_STATUS`) →
  bascule au statut `SAV`. Champ **`motif`** OPTIONNEL (texte libre, borné à 500
  caractères, **journalisé** par produit via `ProductLogger`) : un `motif` porté
  par un item l'emporte sur le `motif` de lot. Permission `scan.utiliser` (alignée
  sur `/mobile/product/save`). Pas de nouveau statut ni d'endpoint dédié : `SAV`
  existe déjà (`app/domain/constants.py`).
- Une cible inconnue → **HTTP 400** `error_code="batch_target_unsupported"`.
  *D'autres cibles pourront s'ajouter de façon additive sans casser ce contrat.*
  Codes d'erreur par élément : `not_found`, `wrong_status`
  (stock : pas « Produit fabriqué » ; return_sav : pas « Expédié »),
  `incomplete_sheet` (stock), `invalid_serial`.
- **Lot entièrement valide** → `status="ok"`, `applied=<n>`, chaque résultat
  `status="ok"`. Les produits sont mis en stock dans **une seule transaction**.
- **Un élément invalide** → `status="rejected"`, **aucune écriture** : les
  éléments fautifs portent `status="error"` + `error_code`
  (`not_found` / `wrong_status` / `incomplete_sheet` / `invalid_serial`), les
  autres `status="not_applied"`.

*Tests* : `tests/test_mobile_batch.py` (`test_batch_status_all_valid_applies`,
`test_batch_status_one_invalid_writes_nothing`,
`test_batch_status_unknown_target_is_400`,
`test_batch_return_sav_transitions_shipped_products`,
`test_batch_return_sav_rejects_non_shipped_all_or_nothing`) ; **atomicité prouvée
en base MariaDB** : `tests/test_mobile_batch_mariadb.py::test_batch_status_rejection_writes_nothing_in_db`,
`::test_batch_status_success_persists_in_db`,
`::test_batch_return_sav_all_or_nothing_in_db` (motif journalisé prouvé en base).

### 3.3 Autres invariants d'atomicité (endpoints existants, rappel de contrat)

Ces flux existaient déjà en 1.1.2 ; leur invariant d'atomicité est **confirmé**
et fait partie du contrat 1.2 (pas de changement de comportement) :

| Flux | Endpoint (inchangé) | Atomicité |
|---|---|---|
| Contrôle qualité en lot | `POST /api/mobile/quality/save` | **Atomique par produit, partiel entre produits** (erreurs par numéro). |
| Fin de fabrication en lot | `POST /api/mobile/manufacturing/save` | Succès partiel par produit. |
| Expédition (bundle/BL) | `POST /api/mobile/ship` | **Tout-ou-rien** (un BL cohérent ou rien). |
| Photos de BL | `POST /api/mobile/delivery-note/{serial}/photo` | Indépendantes, idempotentes par nature. |
| Affectation d'un lot de scans | `POST /api/mobile/scan/save` (`items[]`) | **Comportement 1.1.2 inchangé** : résultats par élément, commit UNIQUE du lot (les éléments valides sont enregistrés même si d'autres échouent). |

> **Note de périmètre (revue coordinateur C4)** : les décisions figées du
> 2026-07-16 mentionnaient une affectation de lot « tout-ou-rien ». La 1.2 ne
> livre PAS de nouvel endpoint batch d'affectation (la liste de capacités figée
> n'en annonçait pas) et ne peut pas changer `/mobile/scan/save` sans casser la
> 1.1.2. Si le Lot D5 a besoin d'une affectation atomique, elle s'ajoutera de
> façon **additive** (nouvelle cible ou endpoint + capacité `batch.assign`) —
> à confirmer par Codex dans le canal partagé.

*Test de l'invariant QC (partiel entre produits) prouvé en base* :
`tests/test_mobile_batch_mariadb.py::test_quality_save_partial_between_products`.

## 4. Idempotence (`Idempotency-Key`)

En-tête **`Idempotency-Key`** (UUID), **optionnel**, honoré sur les batchs
**mutants** (aujourd'hui `POST /api/mobile/batch/status`). Scope
**(utilisateur, endpoint)**. Rétention **7 jours** (`idempotency_retention_days`).

| Situation | Comportement |
|---|---|
| Clé absente | Opération exécutée normalement, **sans** persistance d'idempotence. |
| Clé + **même** corps (rejeu) | Réponse d'origine renvoyée **à l'identique** (octet à octet), en-tête `X-Idempotent-Replayed: true`. L'opération **n'est pas ré-appliquée**. |
| Clé + corps **différent** | **HTTP 409** `error_code="idempotency_payload_mismatch"`. |
| Clé **expirée** (> 7 j) | **HTTP 409** `error_code="idempotency_key_expired"` — **jamais** de ré-exécution silencieuse (réconciliation manuelle). |
| Même clé, **autre utilisateur** | Indépendant (le scope inclut l'utilisateur). |
| Clé non-UUID | **HTTP 400** `error_code="idempotency_key_invalid"`. |

La ligne d'idempotence est écrite dans la **même transaction** que l'opération
(atomicité : les deux persistent ensemble ou pas du tout). Deux rejeux
**concurrents** sont sérialisés par l'unicité `(utilisateur, endpoint, clé)` : le
perdant annule ses écritures et rejoue la réponse gagnante — jamais de double
application.

*Tests* : `tests/test_mobile_idempotency.py` (`test_replay_returns_identical_response`,
`test_same_key_different_payload_conflicts`, `test_expired_key_is_refused`,
`test_key_scope_is_per_user`, `test_missing_key_runs_without_persistence`,
`test_non_uuid_key_is_rejected`) ; **effet unique prouvé en base** :
`tests/test_mobile_batch_mariadb.py::test_batch_status_idempotent_replay_applies_once`.

## 5. Codes d'erreur machine (`error_code`)

Les réponses d'erreur des surfaces 1.2 ajoutent un champ **`error_code`** stable
**en plus** de `error` (message lisible). Les erreurs historiques (1.1.2)
gardent leur payload `{"error": …}` exact (pas de `error_code`).

| `error_code` | HTTP | Endpoint |
|---|---|---|
| `cursor_invalid` | 400 | `/mobile/products` (curseur falsifié ou filtres changés). |
| `batch_target_unsupported` | 400 | `/mobile/batch/status` (cible inconnue). |
| `invalid_serial` | (dans `results[]`) | batchs (numéro vide/malformé). |
| `not_found` / `wrong_status` / `incomplete_sheet` | (dans `results[]`) | `/mobile/batch/status`. |
| `idempotency_key_invalid` | 400 | batchs mutants (clé non-UUID). |
| `idempotency_payload_mismatch` | 409 | batchs mutants (même clé, corps différent). |
| `idempotency_key_expired` | 409 | batchs mutants (clé > 7 j). |

## 6. Permissions canoniques (rappel RBAC)

Les permissions exposées dans `permissions: [string]` (login + `/me`) sont celles
du registre RBAC `app/domain/permissions.py` (mission B). Elles pilotent
l'autorisation ; les capacités (§1) pilotent la disponibilité technique. Règle de
fallback (figée avec Codex) : `rbac.permissions` absent → l'APK retombe sur les
trois rôles historiques ; capacité annoncée mais `permissions` manquant/invalide
→ refus par défaut des actions privilégiées.

## 7. Performances (N+1)

Deux N+1 des flux de lot ont été éliminés (une requête de lot au lieu d'une par
produit pour lire les valeurs de champs personnalisés) : construction du bon de
livraison (`/mobile/ship`) et de la fiche de fin de fabrication
(`/mobile/manufacturing/save`). Mécanisme : `ProductFieldRepository.values_for_products`.

*Tests* : `tests/test_mobile_n1_queries.py`
(`test_values_for_products_is_single_query`,
`test_manufacturing_save_sheet_building_is_not_per_product`).
Mesure avant/après : voir `docs/ai/STATUS_DURCISSEMENT_BACKEND.md` §C4.

## 8. Migrations

| Migration | Contenu |
|---|---|
| `0023_idempotency_keys` | Table `idempotency_keys` (scope user+endpoint, hash du corps, réponse sérialisée, `expires_at`), unicité `(scope_user_id, endpoint, idempotency_key)`, index `expires_at` (purge). |

Aucun index supplémentaire (0024) n'a été nécessaire : voir l'analyse `EXPLAIN`
dans `docs/ai/STATUS_DURCISSEMENT_BACKEND.md` §C4.

*Test migration up/down (MariaDB)* :
`tests/test_mobile_batch_mariadb.py::test_migration_0023_creates_and_reverts`.

## 9. Écran de scan unique : `next_action` et `secondary_actions` (addendum C4)

Le PO a acté un **écran de scan unique** côté mobile. Le serveur reste la source
du routage : la réponse de scan (`GET /mobile/scan/check`, `data` d'un résultat de
`POST /mobile/batch/scan/check`) porte un `next_action` que l'APK mappe vers un
écran. **Table de routage complète** (source : `scan_status_payload`,
`app/domain/services/product_import_service.py`) — **aucune valeur ne change en
1.2**, donc l'APK 1.1.2 est intact :

| `status` | Condition (statut produit) | `next_action` | Écran cible (indicatif) |
|---|---|---|---|
| `new` | numéro inconnu | — | Création / info « inconnu ». |
| `trashed` | en corbeille | — | Info « en corbeille ». |
| `unassigned` | non affecté | `assign_product` | Affectation sous-ensemble. |
| `already_assigned` | « Non conforme » | `non_conforming` | Fiche non-conformité. |
| `already_assigned` | « Expédié » | `view_product` | Fiche produit (+ retour SAV, ci-dessous). |
| `already_assigned` | « Produit fabriqué » hors stock | `move_to_stock` | Mise en stock. |
| `already_assigned` | « Produit fabriqué » en stock | `view_product` | Fiche produit. |
| `already_assigned` | « Fiche de fin de fab » | `manufacturing_sheet` | Fin de fabrication. |
| `already_assigned` | autre (contrôle en cours…) | `quality_control` | Contrôle qualité. |

**`secondary_actions` (champ additif).** Quand le produit scanné est **Expédié**,
la réponse ajoute :

```jsonc
{ "status": "already_assigned", "next_action": "view_product", "secondary_actions": ["return_sav"] }
```

L'APK 1.2 affiche alors une action **« Retour SAV »** qui appelle
`POST /api/mobile/batch/status` avec `target="return_sav"` (§3.2). Le champ est
**absent** pour tout autre statut. Un APK 1.1.2 ignore ce champ inconnu
(`next_action` reste `view_product`, donc comportement identique).

*Tests* : `tests/test_services.py`
(`test_scan_status_payload_shipped_offers_return_sav`,
`test_scan_status_payload_non_shipped_has_no_secondary_actions`) ;
`tests/test_mobile_batch.py::test_scan_check_shipped_exposes_secondary_actions`.

**`secondary_actions: ["ship"]` (C4bis, décision PO 2026-07-23).** Quand le
produit scanné est **en stock** — statut `Produit fabriqué` **et** emplacement
`Stock`, le cas qui donne `next_action = "view_product"` — la réponse ajoute :

```jsonc
{ "status": "already_assigned", "next_action": "view_product", "secondary_actions": ["ship"] }
```

L'APK **1.2.1** affiche alors une action **« Expédier »** qui route vers
l'assemblage d'un **bon de livraison** (`POST /api/mobile/bundle/create` puis
`ship`, §3.3 / endpoints existants inchangés) ; l'éligibilité de lot est filtrée
côté mobile sur ce champ, la validation finale restant celle de
`bundle/create`/`ship`. `ship` et `return_sav` sont **mutuellement exclusifs**
(en stock **ou** expédié, jamais les deux) et le champ reste une **liste**. Le
champ est **absent** pour tout autre cas. Un APK 1.1.2/1.2.0 ignore ce champ
inconnu (`next_action` reste `view_product`, comportement identique).

*Tests* : `tests/test_services.py`
(`test_scan_status_payload_in_stock_offers_ship`,
`test_scan_status_payload_non_stock_has_no_ship`,
`test_scan_status_payload_shipped_never_offers_ship`).
