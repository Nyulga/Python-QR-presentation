# Contrat mobile — Bundle en fin de fab + Bon de livraison (v2.53.0)

**De** : instance backend/front (socle Python).
**Pour** : instance APK/Codex (client Kotlin).
**Date** : 2026-07-03.
**Statut backend** : LIVRÉ + MERGÉ sur `main` (v2.51.0 → v2.53.0). Tests verts.

Ce document décrit **le nouveau contrat d'API mobile** à câbler côté APK. Le
backend est déjà en place ; il n'y a **rien à demander** au socle — seulement à
consommer les endpoints ci-dessous.

---

## 1. Changement métier (rappel)

Le **bundle** (regroupement de produits) et **l'expédition** sont dissociés :

| Étape | Avant | Maintenant |
|---|---|---|
| Regrouper en bundle | En **Logistique**, et ça **expédiait** | En **Fin de fabrication**, ça **met en stock** (n'expédie plus) |
| Expédier | « Expédier » ou « Créer un bundle » en Logistique | **Bon de livraison** en Logistique : produits libres **et/ou** bundles entiers |

- Créer un bundle **ne change PAS** le statut d'expédition : les produits passent
  en emplacement **Stock**, statut **« Produit fabriqué »**, groupés.
- Expédier **tout le bundle** part (tous ses produits d'un coup).
- Le bon de livraison est un **document interne** (PDF, numéro `BLxxxxxx`), **sans
  page publique / QR**.

---

## 2. Endpoints

Toutes les requêtes POST exigent le `csrf_token` (récupéré via
`/api/mobile/login` ou renvoyé par le dernier appel). Rôles : `SCAN_ROLES`.

### 2.1. `POST /api/mobile/manufacturing/bundle` — **NOUVEAU**

Écran **Fin de fabrication** : bouton « Créer un bundle » sur les produits validés
(prêts à entrer en stock).

Requête :
```json
{
  "csrf_token": "…",
  "label": "Palette client X",           // libellé libre (optionnel)
  "items": [
    { "serial": "GLA00001",
      "custom_fields": { "12": "valeur" } // champs logistique éventuels (optionnels ici)
    },
    { "serial": "GLA00002" }
  ]
}
```

Pré-requis par produit (sinon listé dans `errors`) : statut
`Produit fabriqué` + `date_fab` + `ordre_fabrication` renseignés (fiche fin de fab
validée).

Réponse = **payload fin de fabrication** habituel (même forme que
`/api/mobile/manufacturing/stock`), plus :
```json
{ "…": "…", "message": "Bundle BDL000123 cree — 2 produit(s) en stock.",
  "errors": [], "bundle_serial": "BDL000123" }
```
Effet : bundle créé, produits en **Stock**, statut inchangé (**pas** d'expédition).

> ⚠️ Ne plus appeler `POST /api/mobile/bundle/create` — **supprimé** (410/404).

### 2.2. `POST /api/mobile/ship` — **MODIFIÉ** (bon de livraison)

Écran **Logistique** : action unique « Créer un bon de livraison ».

Requête :
```json
{
  "csrf_token": "…",
  "serials": ["GLA00010"],               // produits libres (optionnel si bundles)
  "bundle_serials": ["BDL000123"],       // bundles entiers (optionnel si produits)
  "order_number": "CMD-2026-001",        // OBLIGATOIRE
  "system_fields": { "client": "ACME" }, // champs fixes logistique par lot
  "custom_fields": { "12": "DHL" },      // champs perso logistique par lot
  "items": [ … ]                          // (option) valeurs par produit
}
```

Règles :
- `bundle_serials` sont **dépliés** en leurs produits expédiables (statut ≠
  « Expédié ») ; l'union `serials` ∪ produits-des-bundles est expédiée.
- Tous les **champs logistique affichés sont obligatoires** (mêmes règles qu'avant)
  → si manquants : `{ "status": "error", "message": "…", "csrf_token": "…" }`.
- Au moins un produit **ou** un bundle requis, et `order_number` requis.

Réponse succès :
```json
{ "status": "ok", "shipped": 3, "delivery_note_serial": "BL000045",
  "bundles": ["BDL000123"], "order_number": "CMD-2026-001", "csrf_token": "…" }
```
Effet : produits en statut **« Expédié »** / emplacement **« Client »** ; bon de
livraison persisté (PDF régénérable côté web `/logistique/delivery-note/{serial}.pdf`).

### 2.3. `GET /api/mobile/logistique/context` — **enrichi**

Le payload contient désormais **`stock_bundles`** : la liste des bundles
expédiables, pour alimenter le sélecteur de bundles de l'écran d'expédition.
```json
{ "…": "…",
  "stock_bundles": [
    { "serial": "BDL000123", "label": "Palette client X", "count": 2 }
  ] }
```
`count` = nombre de produits du bundle encore à expédier. Champs existants
(`products`, `logistique_fields`, `logistique_system_fields`,
`specific_logistique_fields_by_serial`, `custom_values`) inchangés.

### 2.4. `GET /api/mobile/bundle/list` — inchangé

Toujours disponible (liste des bundles récents). Pour l'expédition, préférer
`stock_bundles` du contexte logistique (ne montre que les bundles expédiables).

---

## 3. Écrans APK à adapter (résumé)

1. **Fin de fabrication** : ajouter le bouton « Créer un bundle » (champ libellé)
   à côté de « Mettre en stock » → `POST /manufacturing/bundle`.
2. **Logistique** : remplacer les 2 anciennes actions par **« Créer un bon de
   livraison »** ; afficher le **sélecteur de bundles** (`stock_bundles`) pour
   pouvoir cocher produits libres et/ou bundles → `POST /ship`.
3. Retirer tout appel à `/api/mobile/bundle/create`.

Le contrat des champs (system/custom/spécifiques) et le CSRF sont **identiques** à
l'existant ; seule change la structure produits+bundles et l'endpoint bundle de la
fin de fab.
