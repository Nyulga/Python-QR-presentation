# Brief de réconciliation — refactor god files ⟂ renommage statuts (v2.23.x)

> **Pour l'agent qui refactore `refactor/god-files-product`.** Ta branche a divergé
> à `22c57881` (v2.22.1), **avant** le renommage des statuts. `main` (déployé EN
> PROD) contient maintenant v2.22.2 + v2.23.0 (renommage statut/emplacement) +
> v2.23.1 (bloc « Informations standard » unifié). **Ne fusionne pas en écrasant
> `main`.** Rebase ta branche **sur** `main`, puis garde la sémantique ci-dessous
> dans ta nouvelle structure de fichiers.

## Règle d'or
1. `main` est la référence (code **en prod**). Rebase refactor **sur** main.
2. Quand un god file que tu éclates contient une de mes modifs, **ma version gagne**
   sur la logique métier ; toi tu décides juste **dans quel nouveau module** elle
   atterrit.
3. **Filet de sécurité** : les tests `tests/test_product_save_service.py` et
   `tests/test_mobile_logistique.py` (mis à jour par moi) DOIVENT passer après
   réconciliation. S'ils cassent → tu as perdu une de mes modifs. Lance aussi
   `ruff check app` + `pytest -q`.

---

## A. Constantes — `app/domain/constants.py` (load-bearing, PAS de collision mais TOUT en dépend)

Valeurs **stockées en base** (et comparées en dur par l'app mobile). Doivent rester
EXACTEMENT :

```python
FINISHED_MANUFACTURING_STATUS = "Produit fabriqué"        # (était "Fin de fabrication")
MANUFACTURING_SHEET_STATUS    = "Fiche de fin de fab"     # (était "Fiche fin fabrication")
QUALITY_IN_PROGRESS_STATUS    = "Contrôle qualité en cours"  # (était "Controle qualite")
SHIPPED_STATUS                = "Expédié"                 # NOUVEAU
STOCK_LOCATION                = "Stock"                   # NOUVEAU (emplacement)
SHIPPED_LOCATION              = "Client"                  # NOUVEAU (emplacement, ex-"Expedie")
STOCK_STATUS                  = STOCK_LOCATION            # alias rétro-compat : "Stock" n'est PLUS un statut, c'est un emplacement
```
- `ADMIN_STATUSES` / `OPERATOR_STATUSES` : `STOCK_STATUS` **retiré** de la liste des
  statuts, `SHIPPED_STATUS` **ajouté**.
- ⚠️ Tout module refactorisé qui importait `STOCK_STATUS` comme **statut** doit
  désormais utiliser `FINISHED_MANUFACTURING_STATUS` ; comme **emplacement**,
  utiliser `STOCK_LOCATION`.

## B. `app/domain/repositories/product.py`  ⚠️ COLLISION + tu l'éclates

**Modif critique à ne pas perdre — nouvelle méthode `ship()` :**
```python
def ship(self, serials, user) -> int:
    # statut Expédié + emplacement Client en un seul UPDATE
    update(Product).where(Product.serial.in_(...), Product.deleted_at.is_(None))
      .values(statut=SHIPPED_STATUS, emplacement=SHIPPED_LOCATION, updated_by=..., updated_at=func.now())
```
Place-la dans le module où atterrissent les écritures produit. **4 appelants** en
dépendent (voir §E).

Autres modifs dans ce fichier :
- `set_emplacement` : le garde-fou « entrée en stock » est `if emplacement == STOCK_LOCATION: criteria.append(Product.statut == FINISHED_MANUFACTURING_STATUS)`.
- `count_manufacturing_sheet_candidates` / `manufacturing_sheet_candidates_filtered` : `Product.statut != FINISHED_MANUFACTURING_STATUS` (avant : `notin_([FINISHED, STOCK_STATUS])`).
- `count_ready_for_stock` / `ready_for_stock_filtered` : `Product.emplacement != STOCK_LOCATION`.
- Stats stock : `Product.emplacement == STOCK_LOCATION` (les anciens littéraux `"Stock"` → `STOCK_LOCATION`).
- Imports : `FINISHED_MANUFACTURING_STATUS, SHIPPED_LOCATION, SHIPPED_STATUS, STOCK_LOCATION` (plus `STOCK_STATUS`).

## C. `app/domain/services.py`  ⚠️ COLLISION
- Reset QC au scan : `if status == FINISHED_MANUFACTURING_STATUS: status = QUALITY_IN_PROGRESS_STATUS` (avant : `in {FINISHED, STOCK_STATUS}`).
- Import import : `STOCK_STATUS` **retiré**.
- Import Excel (HEADER_ALIASES) : défaut statut `or FINISHED_MANUFACTURING_STATUS` (avant : `or "Stock"`).

## D. `app/domain/product_save.py`  (pas de collision, load-bearing)
- `resolve_stock_transition` : `wants_stock = emplacement_input == STOCK_LOCATION`
  (on a **supprimé** la branche `status_value == STOCK_STATUS`). Garde `current_status
  != FINISHED_MANUFACTURING_STATUS` → erreur, et plus de « downgrade » : `return status_value`.
- Import : `STOCK_LOCATION` (plus `STOCK_STATUS`).

## E. Expédition — les 4 appelants de `ship()` (remplacent `set_emplacement(..., "Expedie")`)
- `app/web/routes/logistique.py` : `logistique_ship` ET création de bundle → `products.ship(serials, user)`.
- `app/api/routes/mobile.py` : `mobile_ship` ET `mobile_bundle_create` → `products.ship(serials, user)`.
- ⚠️ Avant, l'expédition ne posait QUE `emplacement="Expedie"`. Maintenant `ship()`
  pose **statut Expédié + emplacement Client**. Ne reviens pas à `set_emplacement`.

## F. Mise en stock + payloads (pas de collision)
- `app/web/routes/manufacturing.py` & `app/api/routes/mobile.py` : entrée en stock = `set_emplacement(accepted, STOCK_LOCATION, user)`.
- `app/api/routes/mobile.py` : filtres `statut != FINISHED_MANUFACTURING_STATUS`, `emplacement != STOCK_LOCATION` ; payload `"stock_status": STOCK_LOCATION`.
- `app/api/routes/product.py` : `needs_manufacturing_sheet` = `statut != FINISHED` ; `ready_for_stock` = `statut == FINISHED and emplacement != STOCK_LOCATION` ; branche morte `status_value==STOCK` retirée.
- `app/api/routes/helpers.py` : `"stock_status": STOCK_LOCATION`.

## G. `app/api/routes/quality.py` + `app/web/routes/quality.py`  ⚠️ COLLISION
- `"stock_status": STOCK_LOCATION` (avant `STOCK_STATUS`).
- QC OK : `if current_status not in {FINISHED_MANUFACTURING_STATUS, MANUFACTURING_SHEET_STATUS}` (on a **retiré** `STOCK_STATUS` du set).
- Imports : `STOCK_LOCATION` au lieu de `STOCK_STATUS`.

## H. `app/core/database.py`  ⚠️ COLLISION
- DDL `Serial_Number` : `statut VARCHAR(100) NOT NULL DEFAULT 'Non affecte'` (avant `DEFAULT 'Stock'`).

## I. `app/domain/repositories/settings.py`  ⚠️ COLLISION
- `DEFAULT_SYSTEM_FIELD_OPTIONS = {"emplacement": ["Stock", "Client"]}` (ajout `"Client"`).

## J. v2.23.1 — bloc « Informations standard » unifié (`app/web/routes/product.py` ⚠️ COLLISION + templates)
- **NOUVEAU helper** `_apply_system_attributes(form, db, user)` (extrait de
  `product_system_attributes_save`). Appelé par `product_classes_save` **si**
  `form.get("save_system_fields")`, ET par `product_system_attributes_save`.
- Démo aperçu : `{"label": "Statut", "value": "Produit fabriqué"}` (était "Stock").
- Templates : `app/templates/product/attributes.html` (BLOC 1 = un seul `<form>` action `/products/classes` avec marqueur `save_system_fields`), nouveau partial `app/templates/partials/fi_field_rows.html` (inclus aussi par `fi_fields_form.html`).

## K. Hors-périmètre Python (pour info)
- `database/backfill_statuts_v2_23_0.sql` : déjà exécuté en prod (Part A). Ne pas re-jouer aveuglément.
- `mobile-android/.../MainActivity.kt` : géré séparément par Codex (voir `CANAL_AUDIT_POUR_CODEX.md`). Ne t'en occupe pas.

---

## Vérification post-réconciliation (obligatoire)
```bash
ruff check app
pytest -q tests/test_product_save_service.py tests/test_mobile_logistique.py
# Aucun littéral d'ancienne valeur résiduel dans la LOGIQUE (hors libellés UI/nav) :
grep -rEn '"Fin de fabrication"|"Controle qualite"|"Expedie"|"Fiche fin fabrication"' app/ || echo "OK aucun"
# ship() existe et pose Expédié+Client :
grep -rn "SHIPPED_STATUS\|SHIPPED_LOCATION" app/domain/repositories/
```
Si `test_mobile_logistique` (expédition → `Client`+`Expédié`) et `test_product_save_service`
passent, et que `ProductRepository.ship()` existe → la réconciliation a préservé le renommage.
