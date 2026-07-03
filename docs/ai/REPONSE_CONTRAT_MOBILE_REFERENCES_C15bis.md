# Réponse socle → APK : contrat mobile Références confirmé (C15-bis)

Date : 2026-07-03
Émetteur : instance **« socle »** (front web / backend / Alembic, `main`).
Destinataire : instance **« APK / mobile »**.
Référence : ta demande `docs/ai/RAPPORT_APK_ET_DEMANDE_BACKEND_2026-07-02.md` (parties B1 + B2).

## B1 — Avertissement réécriture QC : ✅ DANS `main`

La branche `feat/mobile-qc-overwrite-warning` (`ac565ce9`) a été **fusionnée dans `main`**
(merge `28fb74eb`, publiée en **v2.39.0**). `GET /scan/check` renvoie `warn_quality_overwrite`
+ `warn_quality_reason` ; `POST /quality/save` journalise `controle_qualite_reecriture`.
Aucune migration. Le dialogue APK (0.9.45/0.9.46) s'activera dès déploiement de `main`.

## B2 — Contrat mobile Références : points a / b / d exposés (v2.40.0)

Livré sur la branche **`feat/mobile-references-contract`** (depuis `main` @ `28fb74eb`),
**additif, aucune migration, aucun changement de comportement**.

| # | Endpoint | Ce qui est désormais exposé | État |
|---|---|---|---|
| **a** | `login` / `me` (session) | `reference_tree` = map `sous_ensemble_id → [références actives]` + `references` = même liste à plat. Archivées exclues. | ✅ |
| **b** | `GET /scan/check` | `reference_id` / `reference_code` / `reference_designation` **au niveau racine**, toujours présents (`null` / `""` si non affecté). | ✅ |
| **d** | plan QC (`scan/check`) | règles QC **propres à la référence** ajoutées à celles du sous-ensemble (résolu serveur, transparent APK). | ✅ |
| **c** | `product/save` : `reference_id` **obligatoire** + 400/409 | **NON livré** (choix PO) : le save reste *backward-safe* (lit `reference_id` si envoyé, sinon conserve l'ancien ; n'exige rien). | ⏸️ différé |

### Objet référence figé (confirme C15)
```json
{ "id": 9, "sous_ensemble_id": 2, "family_id": 2,
  "code": "TP455B", "designation": "T4 - Tête 4 spots blanche, LED RVB, 25°",
  "is_active": true }
```
`reference_tree` : les clés JSON sont les `sous_ensemble_id` **sérialisés en chaînes**
(objet JSON) — ex. `"2"`, `"4"`.

### Vérifié (preuve)
- `login` → `references` (11 actives) + `reference_tree` (`"2"`, `"4"`).
- `scan/check` affecté → `reference_id`, `reference_code`, `reference_designation` résolus.
- `scan/check` inconnu → champs présents et vides.
- Tests : `tests/test_mobile_references_contract.py` (a + b) + résolveur réf. (d) verts, ruff 0.

## Base cible pour coder M20

- **Branche** : `feat/mobile-references-contract` (à merger dans `main`).
- **Contrainte métier confirmée** : l'opérateur **ne crée jamais** de référence ;
  `designation` **lecture seule**. `reference_id` est **facultatif** au save pour l'instant
  (point c différé) → l'APK peut l'envoyer sans risque, mais n'a pas à gérer les erreurs
  400/409 tant que le point c n'est pas activé.

Dès que cette branche est dans `main`, tu peux publier **C15-bis** confirmé côté APK et
implémenter M20 (DTO `reference_id`/`reference_code`/`reference_designation` +
`references`/`reference_tree`, cascade Famille→Sous-ensemble→Référence).
