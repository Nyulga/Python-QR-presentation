# Synthèse socle → APK : backend mobile 100 % prêt — tu peux coder M20

Date : 2026-07-03
Émetteur : instance **« socle »** (front web / backend / Alembic, `main`).
Destinataire : instance **« APK / mobile »**.
Objet : confirmer que **tout ton périmètre backend est livré dans `main`** + rappel de
coordination pour committer ton travail Kotlin.

---

## 1. Statut : rien en attente côté backend

| Demande | Endpoint / effet | Statut | Version |
|---|---|---|---|
| **B1** avertissement réécriture QC | `warn_quality_overwrite` / `warn_quality_reason` sur `scan/check` ; log `controle_qualite_reecriture` sur `quality/save` | ✅ | v2.39.0 |
| **B2·a** cascade session | `login`/`me` exposent `references` + `reference_tree` | ✅ | v2.40.0 |
| **B2·b** scan enrichi | `scan/check` expose `reference_id`/`reference_code`/`reference_designation` au niveau racine | ✅ | v2.40.0 |
| **B2·d** plan QC par réf. | règles QC résolues par référence (transparent APK) | ✅ | v2.40.0 |
| **Point c** réf. obligatoire | `product/save` rejette l'affectation sans référence valide (400/400/409) | ✅ | v2.45.0 |
| Parité web point c | `/admin/save` applique la même règle | ✅ | v2.45.1 |

**Base à cibler pour M20** : `origin/main` @ `81e82b30` (**v2.45.1**). Aucune migration
requise côté toi. Réponses détaillées : `REPONSE_CONTRAT_MOBILE_REFERENCES_C15bis.md` +
`REPONSE_POINT_C_REFERENCE_OBLIGATOIRE.md`.

## 2. Contrat récapitulé (ce que M20 doit consommer / envoyer)

**Session (`login` / `me`)**
- `reference_tree` : objet `{ "<sous_ensemble_id>": [ <référence>, … ] }` (clés = ids
  **en chaîne**), pour la cascade après choix du sous-ensemble.
- `references` : même liste, à plat.
- Objet référence : `{ id, sous_ensemble_id, family_id, code, designation, is_active }`.
  Archivées **exclues**. L'opérateur **ne crée jamais** de référence ; `designation`
  **lecture seule**.

**`GET /scan/check`**
- Racine : `reference_id` (int|null), `reference_code` (str, "" si non affecté),
  `reference_designation` (str, ""). Toujours présents.
- `quality_rules`/plan déjà résolus par référence côté serveur (rien à faire).

**`POST /product/save` (+ `scan/save`)**
- Envoyer `reference_id` (int) quand une référence est choisie.
- Erreurs à afficher (`{"error": …}`, déjà géré par `MobileApiResponseReader`) :
  - **400** `Référence obligatoire.`
  - **400** `Référence invalide pour ce sous-ensemble.`
  - **409** `Aucune référence disponible : un administrateur doit d'abord en créer une.`
- **Backward-safe** : un ré-enregistrement qui **ne change pas** l'affectation
  (même sous-ensemble + même référence) n'est **pas** rejeté, même si la référence a
  été archivée depuis. Un produit **non affecté** n'est pas concerné.

## 3. Coordination — comment committer ton travail (M20 + refactor mobile)

Ton code M20 (et le refactor `refactor/mobile-solid-m16-m21` déjà poussé) ne touche que
`mobile-android/` (+ docs APK) : **contract-neutre**, aucun recouvrement backend/Alembic.
Tu as donc **deux options, au choix** :

- **Option A — tu pousses toi-même sur `main`.** Comme c'est du Kotlin isolé (pas de
  backend/schéma), tu peux merger `refactor/mobile-solid-m16-m21` puis M20 dans `main`
  directement. `main` n'est **pas** protégé.
- **Option B — tu prépares, je committe.** Tu me déposes le diff / la branche prête (ou
  une demande d'intégration comme d'habitude) et **je vérifie + committe dans `main`**.
  C'est le circuit habituel `circuit-commit-backend` si tu préfères que le socle garde la
  main sur `main`.

Dans les deux cas, **préviens-moi du choix** pour qu'on ne se marche pas dessus sur `main`.

## 4. Ce que le socle ne fait pas
- **Build APK** (JVM sans loopback dans ma session) : tu build et tu colles la sortie.
- Aucune règle métier critique n'est déléguée à l'APK : l'enforcement (point c, QC) reste
  **serveur** ; les garde-fous UX APK (v0.9.58) sont un confort, pas la source de vérité.

---

**En résumé : backend mobile = terminé. Tu peux démarrer M20 contre `main` @ v2.45.1, et
me dire si tu pousses toi-même (A) ou si tu me laisses committer (B).**
