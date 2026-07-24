# Brief backend — C4bis : action serveur « expédition » au scan (capacité `scan.ship`)

> Émis par la coordination mobile (Claude Fable 5) le 2026-07-23. **Lot BACKEND** (duo backend),
> premier des deux lots de la mini-mission logistique (cf. `docs/ai/CADRAGE_LOGISTIQUE_C4BIS.md`).
> Le lot mobile le consomme ensuite (cible APK 1.2.1). Aucun secret / URL / IP dans le lot.

## 0. But

Rendre la logistique (bon de livraison / expédition) de nouveau atteignable **sans réintroduire le
picker de mode**, en exposant côté serveur une action d'expédition sur un produit **en stock** —
strictement parallèle à `return_sav` (produit expédié). **Extension additive du contrat C4** : aucun
nouvel endpoint mutant, aucune migration, `next_action` inchangé, compat 1.1.2/1.2.0 intacte.

## 1. Modèle / effort recommandés

**Claude Opus 4.8, effort medium.** Changement petit et bien cerné (une capacité, une ligne
`secondary_actions`, tests de contrat, docs), mais correctness backend + non-régression 1.1.2
importent. Escalader au coordinateur si un point du contrat paraît ambigu.

## 2. Périmètre (strictement additif)

1. **Capacité** `scan.ship` ajoutée au tuple `MOBILE_API_CAPABILITIES`
   (`app/api/routes/mobile_payloads.py`) — après `scan.return_sav`, avec commentaire.
2. **`secondary_actions: ["ship"]`** émis dans `scan_status_payload`
   (`app/domain/services/product_import_service.py`) **uniquement** pour un produit **en stock** :
   `statut == FINISHED_MANUFACTURING_STATUS` **et** `emplacement == STOCK_LOCATION` (le cas qui donne
   aujourd'hui `next_action = "view_product"`). Champ **additif** ; `next_action` reste `view_product`.
   - ⚠️ Ne pas toucher la branche `return_sav` (produit `SHIPPED_STATUS`) ni aucune valeur de
     `next_action` existante. Les deux `secondary_actions` sont **mutuellement exclusifs** (stock vs
     expédié) — un produit n'est jamais les deux.
   - Si `secondary_actions` finit par porter plusieurs origines un jour, garder une **liste** (ne pas
     réécrire en champ scalaire).
3. **Aucun nouvel endpoint** : l'expédition réutilise `POST /api/mobile/bundle/create` (+ `ship`)
   existants, inchangés. L'éligibilité de lot est filtrée côté mobile (données de scan) ; la
   validation finale reste celle de `bundle/create`/`ship`. Ne rien ajouter là.
4. **Aucune migration Alembic** (pas de changement de schéma).

## 3. Tests (obligatoires, parallèles à l'existant)

Dans `tests/test_services.py` (à côté de `test_scan_status_payload_shipped_offers_return_sav` et
`test_scan_status_payload_routes_to_stock_when_finished`) :

- `test_scan_status_payload_in_stock_offers_ship` : produit `Produit fabriqué` + emplacement `Stock`
  → `next_action == "view_product"` **et** `secondary_actions == ["ship"]`.
- `test_scan_status_payload_non_stock_has_no_ship` : produit `Produit fabriqué` **hors** stock
  (`next_action == "move_to_stock"`) → **pas** de `secondary_actions` (ou absent).
- Vérifier qu'un produit **expédié** garde `secondary_actions == ["return_sav"]` (non-régression) et
  **jamais** `ship`.
- Test d'annonce de capacité : le payload de session (login + `/me`) contient `scan.ship` dans
  `api_capabilities` (parallèle au test d'annonce existant).

Lancer **toute la suite** `pytest -q` (la CI fait ruff + pytest + alembic check). Zéro régression.

## 4. Docs

`docs/api/MOBILE_API_1_2.md` :
- §1 (tableau des capacités) : ajouter la ligne `scan.ship` — « Action d'expédition proposée au scan
  d'un produit en stock (§9) ».
- §9 : ajouter, après le bloc `return_sav`, un paragraphe **`secondary_actions: ["ship"]`** décrivant
  qu'un produit **en stock** l'expose, que l'APK 1.2.1 route vers l'assemblage d'un bon de livraison
  (`bundle/create` + `ship`), et qu'un APK antérieur ignore le champ (`next_action` reste
  `view_product`). Pointer le test.

## 5. Versioning

Bump backend selon [[versioning-rule]] : `pyproject.toml` + `app/__init__.py` + `CHANGELOG`.
**⚠️ Coordination de version** : d'autres lots backend sont en vol (correctif miroir statut
`v1.32.0` `mirror-statut`, SAV/RMA, refonte accès public). **Ne pas figer un numéro qui entre en
collision** : prendre le prochain minor disponible **au moment de l'intégration** en fonction de
l'état réel de `main`, et le signaler dans la note de livraison (le coordinateur tranche l'ordre
d'intégration si deux lots visent le même numéro).

## 6. Interdits / garde-fous

- Pas de nouvel endpoint, pas de migration, pas de DDL au boot (Alembic seule source de schéma).
- Ne pas modifier `next_action` ni la branche `return_sav`.
- Ne pas toucher `mirror_sync`/`public_main`/`scripts/`/`alembic/` sans nécessité.
- Pas de `git add -A` ; indexer seulement les fichiers du lot. Branche parallèle, jamais de commit
  direct sur `main`. Aucun push sans revue indépendante + GO PO.

## 7. Livraison attendue

Fichiers touchés, branche/HEAD/parent, diff exact ; `pytest -q` complet vert ; ruff vert ; version
bumpée (numéro à confirmer, cf. §5) ; entrée `MOBILE_API_1_2.md` ; note de livraison dans le canal
backend. Puis arrêt sur « Revue C4bis ».

## 8. Suite (hors ce lot)

Après intégration de C4bis : **lot mobile** (duo mobile) consommant `scan.ship` — politique
`canOfferShip` (parallèle `canOfferReturnSav`), plan `CommonShip` dans `UniversalBatchActionPlanner`,
routage **solo et lot** vers l'écran/adaptateur logistiques existants (`bundle/create` + `ship`),
gardes + tests, APK **1.2.1**. Brief mobile émis séparément après « Revue C4bis » GO.
