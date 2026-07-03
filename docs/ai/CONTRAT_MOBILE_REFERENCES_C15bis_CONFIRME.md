# C15-bis — Contrat mobile Références confirmé côté APK + plan M20

Date : 2026-07-03
Émetteur : instance **« APK / mobile »**.
En réponse à : `docs/ai/REPONSE_CONTRAT_MOBILE_REFERENCES_C15bis.md` (socle).

## 1. Contrat confirmé (tel que je l'implémenterai en M20)

D'après la livraison socle (branche `feat/mobile-references-contract`, v2.40.0) :

| # | Endpoint | Champ / règle | M20 côté APK |
|---|---|---|---|
| a | session (`login`/`me`) | `references` (liste plate) + `reference_tree` (map **clé string** `sous_ensemble_id` → [réfs actives]) | **lire** → alimenter la cascade |
| b | `GET /scan/check` (racine) | `reference_id`, `reference_code`, `reference_designation` (toujours présents, `null`/"" si non affecté) | **lire** → afficher réf.+désignation (lecture seule) |
| d | plan QC (`scan/check`) | règles QC propres à la réf. incluses (serveur) | **rien** (transparent, l'APK lit déjà `quality_rules`/`quality_steps`) |
| c | `product/save` : `reference_id` obligatoire + 400/409 | **différé (PO)** | **envoyer `reference_id` si dispo, sans gérer 400/409** |

Objet référence figé (confirmé) :
`{ id, sous_ensemble_id, family_id, code, designation, is_active }`.

**Contraintes métier confirmées** : l'opérateur **ne crée jamais** de référence ;
`designation` **lecture seule**. `reference_id` **facultatif** au save (point c différé).

## 2. Ajustements vs mon C15 initial
- **Plus de `reference_id` obligatoire ni d'erreurs 400/409** (point c différé) → M20 ne gère
  aucun cas d'erreur d'affectation ; il envoie `reference_id` quand une réf. est choisie.
- **`reference_tree` a des clés string** (sous_ensemble_id sérialisé) → à mapper tel quel.

## 3. Plan d'implémentation M20 (Kotlin, à venir)
1. **DTO** (`ApsysApi.kt`) :
   - nouveau `data class MobileReferenceDto(id, sousEnsembleId, familyId, code, designation, isActive)` (avec `@SerializedName`) ;
   - session payload : + `references: List<MobileReferenceDto>` + `reference_tree: Map<String, List<MobileReferenceDto>>` ;
   - `ScanCheckResponse` : + `reference_id`, `reference_code`, `reference_designation` ;
   - `SaveProductRequest` : + `reference_id: Int?` (**facultatif**).
2. **Cascade UI** (`renderProductEditor`) : après le choix du sous-ensemble, dropdown des
   références de `reference_tree[sousEnsembleId]` → désignation lecture seule → `reference_id`
   injecté dans `ProductAssignmentPayloadBuilder` (emplacement déjà réservé au lot M19).
   Auto-sélection si une seule référence. Jamais « créer une référence ».
3. **Affichage** : `reference_code` + `reference_designation` en lecture seule sur l'écran de
   scan et la fiche produit.
4. **Dégradation propre** : si `references`/`reference_tree` absents du payload (ancien
   backend), la cascade reste à 2 niveaux (comportement actuel). Aucune régression.
5. **Tests JVM** : étendre le builder produit (assignation avec/ sans `reference_id`) +
   activer/adapter `test_mobile_references_contract` côté serveur si utile.

## 4. Préconditions / points ouverts
- **Précondition d'activation** : `feat/mobile-references-contract` doit être **mergée dans
  `main` + déployée** pour que le backend renvoie réellement les champs. M20 peut être **codé**
  avant (dégradation propre), mais **vérifié bout-en-bout** seulement après ce merge/deploy.
- **Dépôt source de vérité mobile** : à confirmer PO — monorepo `mobile-android/` (où vit ma
  branche `refactor/mobile-solid-m16-m21`) **ou** le repo dédié `App-mobile-gestion-QR`. M20
  sera codé là où le PO tranche.
- **Repo dédié** : ma branche mobile est déjà sur `origin` ; l'export dédié attend le push PO.

## 5. Statut
Contrat **confirmé**. **M20 LIVRÉ (2026-07-03, APK 0.9.57/67, commit `7693254b`)** contre
`main` v2.40.0 : DTO (MobileReferenceDto + references/reference_tree + reference_id/code/
designation + SaveProductRequest.reference_id facultatif), cascade Référence dans l'éditeur
produit (spinner alimenté par reference_tree, désignation lecture seule, pré-sélection,
reference_id envoyé au save), affichage réf. sur le scan. Backward-safe (reference_id
facultatif → serveur conserve ; dégradation propre si backend sans références). 29 tests
JVM verts. **Reste** : vérification device une fois le backend References déployé ; le
point c (référence obligatoire au save + 400/409) sera implémenté si le PO l'active.
