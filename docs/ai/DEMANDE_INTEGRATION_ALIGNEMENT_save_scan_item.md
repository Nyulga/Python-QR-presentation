# Demande d'intégration back-end — `save_scan_item` doit persister `reference_id`

> Émise par l'instance **alignement mobile** (Lot 1, branche `feat/alignement-mobile-python`).
> Concerne UNIQUEMENT le back-end Python. **L'instance back/Alembic vérifie, applique et
> committe.** Aucune migration. Changement minimal et rétrocompatible.

## Contexte

Le Lot 1 mobile ajoute le choix de la **référence** dans le flux d'**affectation de lot**
(avant QC). L'app envoie désormais, par article, un champ `reference_id` dans le payload de
`POST /api/mobile/scan/save` (DTO `SaveScanItem`) :

```json
{ "serial": "0000027", "produit": "Tête T4", "sous_ensemble_id": 12,
  "reference_id": 34, "statut": "Contrôle qualité en cours", "date_fab": "…" }
```

**Sans le complément ci-dessous, ce `reference_id` est ignoré au save de lot** (le produit
reste sans référence → le QC ne peut pas résoudre les règles propres à la référence).

## Constat

- `POST /mobile/scan/save` → `enregistrer_scans_mobiles` → `ProductImportService.save_scan_item`.
- `save_scan_item` construit le dict passé à `products.upsert_admin(...)` /
  `upsert_operator(...)` **sans** clé `reference_id`
  (`app/domain/services/product_import_service.py`, ~L160-190).
- Or l'upsert lit déjà la référence : `ProductRepository._assignment_values(data)`
  (`app/domain/repositories/product_write.py:56`) fait
  `reference_id = int(str(data.get("reference_id") or "0").strip() or "0") or None`
  et l'inclut dans la ligne persistée.

**⇒ Il suffit d'ajouter la clé `reference_id` au dict que `save_scan_item` transmet à
l'upsert. `_assignment_values` s'occupe du parsing/validation. Aucune autre modification.**

## Patch demandé (2 dicts, 1 clé chacune)

Dans `app/domain/services/product_import_service.py`, méthode `save_scan_item`, ajouter
`"reference_id": item.get("reference_id"),` aux **deux** payloads d'upsert :

```python
        if policy.is_admin:
            self.products.upsert_admin(
                {
                    "serial": serial,
                    "produit": product_name,
                    "sous_ensemble_id": resolved_category_id,
                    "product_family_id": resolved_family_id,
                    "reference_id": item.get("reference_id"),   # ← AJOUT (alignement mobile)
                    "statut": status,
                    ...
                }
            )
        else:
            self.products.upsert_operator(
                {
                    "serial": serial,
                    "produit": product_name,
                    "sous_ensemble_id": resolved_category_id,
                    "product_family_id": resolved_family_id,
                    "reference_id": item.get("reference_id"),   # ← AJOUT (alignement mobile)
                    "statut": status,
                    ...
                }
            )
```

## Garanties / non-régression

- **Rétrocompatible** : un ancien client mobile n'envoie pas `reference_id` → `item.get(...)`
  vaut `None` → `_assignment_values` le convertit en `None` → comportement historique
  inchangé (aucune référence posée).
- **Pas de migration** : la colonne `products.reference_id` existe déjà (utilisée par
  `/mobile/product/save` et le web).
- **Cohérence** : c'est exactement le mécanisme déjà utilisé par `/mobile/product/save`
  (affectation unitaire) ; on l'étend au save de lot.

## Test suggéré (back)

Ajouter un cas à la suite `save_scan_item` : un item avec `reference_id` d'une référence
active du sous-ensemble ⇒ le produit persisté a bien `reference_id` renseigné, et
`QualityControlRuleRepository.active_by_product_ids([product])` renvoie les règles scopées
référence (le chaînage QC-par-réf est alors effectif de bout en bout).

## Effet attendu côté produit

Une fois ce patch en place + l'APK Mobile **1.1.0 (vc101)** déployé : l'affectation de lot
pose la référence, et le contrôle qualité présente les **étapes propres à la référence**
(fin des « étapes QC génériques qui n'existent pas »).
