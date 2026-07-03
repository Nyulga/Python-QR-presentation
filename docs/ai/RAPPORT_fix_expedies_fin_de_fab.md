# Rapport de fix — Produits EXPÉDIÉS qui réapparaissent dans « Fin de fabrication »

> **Pour l'instance Claude qui code le lot 4 (`hardening/lot4-qr-opaque`, v2.25.6).**
> Bug fonctionnel signalé par le PO + régression du renommage statuts (v2.23.0).
> ⚠️ Ces modifs sont **déjà appliquées (non commitées)** dans le working tree par
> une autre instance, MÊLÉES à ton WIP. Soit tu les gardes/intègres telles quelles,
> soit tu reverts ces fichiers et ré-appliques proprement depuis ce rapport. À toi
> de voir selon ton lot. Aucune migration / aucun changement de schéma.

## Symptôme
Sur l'onglet **Fin de fabrication** (web ET mobile), les produits **expédiés**
(statut `Expédié`) apparaissent encore dans la liste « fiches à remplir ».

## Cause racine
La v2.23.0 a fait que l'**expédition pose le statut `Expédié`** (avant : le statut
restait `Fin de fabrication`/`Produit fabriqué`). Or les filtres « fiche à remplir »
excluent seulement `Produit fabriqué` (`statut != FINISHED_MANUFACTURING_STATUS`) →
les produits `Expédié` (et tout statut postérieur : Vendu, Installé…) repassent dans
la liste, car ils ont toujours un contrôle qualité OK.

## Correctif (principe)
Une « fiche à remplir » = **QC OK ET statut == `Fiche de fin de fab`**
(`MANUFACTURING_SHEET_STATUS`). Le filtre **positif** exclut robustement
`Produit fabriqué`, `Expédié`, et tout statut postérieur, au lieu d'un `!=` partiel.

## Changements exacts (before → after)

### 1. `app/domain/repositories/product_query.py`
Dans **`count_manufacturing_sheet_candidates`** ET
**`manufacturing_sheet_candidates_filtered`** (clause `.where(...)`) :
```python
# AVANT
Product.statut != FINISHED_MANUFACTURING_STATUS,
# APRÈS
Product.statut == MANUFACTURING_SHEET_STATUS,
```
Import à ajouter : `MANUFACTURING_SHEET_STATUS` (depuis `app.domain.constants`).
(`FINISHED_MANUFACTURING_STATUS` reste utilisé par `count_ready_for_stock` /
`ready_for_stock_filtered`.)

### 2. `app/api/routes/mobile.py` (liste fin de fab mobile, `pending_rows`)
```python
# AVANT
and row.get("statut") != FINISHED_MANUFACTURING_STATUS
# APRÈS
and row.get("statut") == MANUFACTURING_SHEET_STATUS
```
Import à ajouter : `MANUFACTURING_SHEET_STATUS`.
(NE PAS toucher `ready_stock_rows` qui teste bien `== FINISHED_MANUFACTURING_STATUS`,
ni le garde-fou « statut fin de fab requis » de la mise en stock.)

### 3. `app/api/routes/product.py` (dashboard `needs_manufacturing_sheet`)
```python
# AVANT
payload["needs_manufacturing_sheet"] = bool(
    plan["all_ok"]
    and product.statut != FINISHED_MANUFACTURING_STATUS
)
# APRÈS
payload["needs_manufacturing_sheet"] = bool(
    plan["all_ok"]
    and product.statut == MANUFACTURING_SHEET_STATUS
)
```
(`MANUFACTURING_SHEET_STATUS` est déjà importé dans ce fichier.)

### 4. `app/domain/services/product_import_service.py` (routage scan `scan_status_payload`)
Un produit **expédié** re-scanné ne doit pas retomber sur le contrôle qualité.
Ajouter une branche AVANT le `elif statut == FINISHED_MANUFACTURING_STATUS:` :
```python
elif statut == SHIPPED_STATUS:
    next_action = "view_product"
```
Import à ajouter : `SHIPPED_STATUS`.

### 5. `tests/test_services.py` (couverture)
Ajouter 2 tests sur `scan_status_payload` (le stub `FakeProduct` permet de fixer
`statut`/`emplacement`) :
- statut `MANUFACTURING_SHEET_STATUS` → `next_action == "manufacturing_sheet"` ;
- statut `SHIPPED_STATUS` + emplacement `SHIPPED_LOCATION` → `next_action == "view_product"`.

## Vérification
```bash
ruff check app
pytest -q tests/test_services.py
```
Les listes web/mobile « fin de fab » ne doivent plus contenir de produit `Expédié`.

## Côté app mobile (Android) : AUCUNE APK nécessaire pour ce fix
Correctif **100 % serveur**. L'app n'a pas de filtre local : elle affiche la liste
`pending_products` envoyée par le serveur (corrigée par le point 1/2) et route le scan
sur le `next_action` du serveur (corrigé par le point 4). Le `when` Kotlin gère déjà
`view_product` via sa branche `else → showDashboardScreen`. → une fois ton lot 4
déployé, le mobile se comporte correctement **sans recompiler l'APK**.
(À NE PAS confondre avec l'autre chantier mobile — affichage des champs spécifiques
*par produit* sur fin de fab/logistique — qui lui exige une APK ; sujet séparé.)

## Hors-périmètre / à NE PAS confondre
- Les gardes-fous « statut fin de fab requis » (mise en stock : `mobile.py`,
  `web/routes/manufacturing.py`) restent en `!= FINISHED_MANUFACTURING_STATUS` :
  c'est correct (un expédié ne doit pas entrer en stock).
- Bump de version : à faire dans **ton** lot (2.25.x), pas en 2.23.x.
