# STATUS — Alignement app mobile ↔ app Python

> Suivi de la mission [MISSION_ALIGNEMENT_MOBILE_PYTHON.md](MISSION_ALIGNEMENT_MOBILE_PYTHON.md).
> Branche `feat/alignement-mobile-python`.

## Avancement des lots

| Lot | État | Version | Détail |
|---|---|---|---|
| **0 — Audit** | ✅ Terminé | — | Matrice ci-dessous. Conclusion clé : QC-par-réf déjà prêt serveur. |
| **1 — Référence en lot (+ demande back)** | ✅ Codé, **build vert** | 1.1.0 / vc101 | `ReferenceSelector` (DRY), cascade sous-ens.→réf, famille dérivée, garde-fou réf obligatoire, `SaveScanItem.reference_id`. Demande d'intégration back émise. Commit `dfba9ab`. |
| **2 — QC aligné** | ✅ Codé, build à confirmer | 1.1.1 / vc102 | Retrait des contrôles QC « par défaut » fabriqués côté client (alignement v2.64.0) → plus d'« étapes qui n'existent pas ». Info-bulles + PDF déjà présents (vérifiés). QC-par-réf débloqué par Lot 1. |
| **4-bis — Code mort** | ✅ Codé, build à confirmer | 1.1.1 / vc102 | Suppression `createBundle` + DTOs bundle create. |
| **3 — Photos logistique** | ⏳ Vérif | — | #9 présent dans le build ; complément « accès photos fiche BL existante » à trancher. |
| **4 — Sweep restant** | ⏳ À faire | — | Neutraliser `fallbackProducts/Statuses` ; décider `/mobile/csv/import` ; parité champs/libellés. |

---

## Méthode

Comparaison **flux par flux** : pour chaque parcours, on regarde (a) l'endpoint
`/api/mobile/*` appelé, (b) les **champs de DTO** réellement consommés/envoyés côté Kotlin,
(c) la **logique d'affichage/décision** vs celle du web. Question centrale : *le mobile
consomme-t-il les mêmes données serveur et applique-t-il la même logique que le web ?*

Endpoints (rappel audit) : **32/33 routes alignées**, **aucun décalage de verbe HTTP**.
Reliquats : `POST /mobile/bundle/create` = méthode cliente **morte** ; `POST /mobile/csv/import`
= route back **non câblée** mobile.

---

## Conclusion la plus importante du Lot 0

> **Le QC par référence est DÉJÀ prêt côté serveur pour le mobile.** `active_by_product_ids`
> (appelé par `/mobile/quality`) passe déjà `reference_id` par produit
> (`app/domain/repositories/quality_rules.py`, v2.40.0 : *« Sans reference_id, comportement
> historique, règles réf. exclues »*). Le QC-par-réf ne se déclenche pas **uniquement parce
> que le produit n'a pas de référence** — et il n'en a pas parce que le **flux d'affectation
> de lot mobile ne pose jamais de référence (Lot 1)**.
>
> **⇒ Corriger le Lot 1 débloque mécaniquement le QC-par-réf. Aucun changement back QC
> n'est nécessaire.** Le Lot 2 devient essentiellement de la vérification.

---

## Matrice des écarts

Légende : ✅ aligné · ⚠️ écart mineur / à vérifier · ❌ écart bloquant.

| # | Flux | Données serveur consommées | État | Action / Lot |
|---|---|---|---|---|
| 1 | **Login / session** | `categories`, `statuses`, `system_field_options`, `product_families`, `references`, `reference_tree`, `site_url` | ✅ | Tout est piloté serveur (avec repli offline). RAS. |
| 2 | **Scan / check** | `reference_code` + `reference_designation` affichés sur le scan (M20) | ✅ | RAS (`MainActivity` ~L1100). |
| 3 | **Affectation de LOT (avant QC)** | famille + sous-ensemble uniquement | ❌ | **Pas de sélecteur de référence** ; `SaveScanItem` sans `reference_id` ; back `save_scan_item` n'en lit pas ; famille exigée manuellement (le web la dérive). **→ Lot 1 (mobile + demande d'intégration back).** |
| 4 | **Affectation UNITAIRE (éditeur produit)** | cascade `reference_tree[sous_ensemble]`, désignation lecture seule | ✅ | Déjà fait (M20, `ProductEditorRenderer`). Sert de **modèle** à factoriser pour le Lot 1. |
| 5 | **Fin de fabrication** | `production_fields`, `specific_production_fields_by_serial` | ✅ | Champs spécifiques 100 % DTO-driven. RAS. |
| 6 | **Logistique / expédition** | `logistique_fields`, `specific_logistique_fields_by_serial`, `system_field_options` | ✅ | Aligné. |
| 6b | **Photos d'emballage (logistique)** | `delivery-note/{serial}/photo[s]` | ✅ / ⚠️ | Livré (#9, v0.9.64), présent dans l'APK 1.0.0. **Vérifier en conditions réelles** ; **compléter** si le web permet l'accès photos depuis une **fiche BL existante** (pas seulement post-expédition). **→ Lot 3.** |
| 7 | **QC — règles par référence** | `quality_plan_by_serial` (déjà réf-aware côté serveur) | ⚠️ | Pas un bug serveur : conséquence directe du #3 (produit sans réf ⇒ pas de règles réf). **Se résout via Lot 1.** Vérif au **Lot 2**. |
| 7b | **QC — info-bulles `help_text`** | `help_text` par règle | ✅ / ⚠️ | Livré (v0.9.63). N'apparaît que si le serveur fournit `help_text` → **config serveur**, pas un manque app. **Vérifier**. |
| 7c | **QC — PDF de procédure** | `has_procedure_pdf` + endpoint streaming | ✅ / ⚠️ | Livré (v0.9.63). **Vérifier** ouverture + message si non configuré. |
| 7d | **QC — règles par défaut** | `default_rules` serveur (visuel/fonctionnel) vs `defaultQualityRules` client | ⚠️ | **Doublon** : le mobile a SA propre liste par défaut (`QualityScreenRenderer` L124-127) utilisée si `plan.currentRules` est vide. **Vérifier la cohérence** avec les défauts serveur (risque de divergence OCP/DRY). Idéalement : ne se fier qu'au plan serveur. |
| 8 | **Champs spécifiques** (global / sous-ens. / réf / lot) | `CustomFieldDto` / `SystemFieldDto` par étape | ✅ | Pleinement DTO-driven. RAS (parité v2.27.1). |
| 9 | **Séries** (generate / manage / export / action) | endpoints dédiés | ✅ | Alignés. |
| 10 | **Users / password** | `/mobile/users`, `/mobile/users/save`, `/mobile/password` | ✅ | Alignés. |
| 11 | **Libellés / personnalisation** | libellés de champs serveur (custom/system) | ✅ / ⚠️ | Libellés **métier** = serveur. Restent en dur : le **chrome** (titres d'écran, textes d'aide UI) = acceptable ; **`fallbackProducts`/`fallbackStatuses`** (noms de vrais produits Tête T4/Muza en dur) = repli offline seulement, mais à **neutraliser** (ne pas embarquer des données client en dur). |
| 12 | **Statuts / facturation / SAV distributeur / plaque CE** | — | ✅ / n-a | Statuts = serveur (#11). Facturation (n° commande) = flux `ship`, aligné. **SAV distributeur & plaque CE = web/public**, hors surface mobile (à confirmer au besoin). |
| 13 | **Code mort** | — | ⚠️ | `createBundle` + `BundleCreateRequest/Response` (jamais appelés) à supprimer ; **décider** de `/mobile/csv/import` (câbler ou acter hors-mobile). **→ Lot 4/4-bis.** |

---

## Écarts réels (hors « déjà livré à vérifier »)

1. **❌ Bloquant — Affectation par référence absente du flux de lot** (#3) → **Lot 1**
   (mobile) **+ demande d'intégration back** (`save_scan_item` lit/persiste `reference_id`
   par item). Débloque aussi le QC-par-réf (#7).
2. **⚠️ Famille non dérivée du sous-ensemble** dans le flux de lot (#3) → **Lot 1** (aligner
   sur le web : dériver systématiquement, ne plus exiger le champ famille).
3. **⚠️ Doublon de règles QC par défaut** client vs serveur (#7d) → **Lot 2** (vérifier /
   converger vers le plan serveur uniquement).
4. **⚠️ Repli de données client en dur** (`fallbackProducts/Statuses`) (#11) → **Lot 4**
   (neutraliser).
5. **⚠️ Code mort** `bundle/create` + décision `csv/import` (#13) → **Lot 4-bis**.

## Points « déjà livrés » à VÉRIFIER (pas à refaire)
- Photos d'emballage #9 (#6b) — Lot 3.
- QC info-bulles + PDF (#7b/#7c) — Lot 2 (souvent invisible = **config serveur** manquante).
- Cascade référence éditeur unitaire (#4) — modèle du Lot 1.

---

## Recommandation de séquencement

**Lot 1 en premier** (il débloque #3 **et** #7 d'un coup), puis **Lot 2** réduit à de la
vérification (QC-par-réf devient effectif, contrôler bulle/PDF/défauts), puis **Lot 3**
(vérif photos + accès fiche BL), puis **Lot 4** (sweep + neutralisation des replis + code
mort). Le back nécessaire est **minimal et localisé** : uniquement `save_scan_item` +
`enregistrer_scans_mobiles` pour lire `reference_id` par item.
