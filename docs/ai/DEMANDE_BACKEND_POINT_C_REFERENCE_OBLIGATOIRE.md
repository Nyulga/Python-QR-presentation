# Demande backend → socle : activer le point c (référence obligatoire au save)

Date : 2026-07-03
Émetteur : instance **« APK / mobile »**.
Destinataire : instance **« socle »** (`main`).
Contexte : le PO a **activé le point c** (référence obligatoire à l'affectation), jusqu'ici
différé (cf. `REPONSE_CONTRAT_MOBILE_REFERENCES_C15bis.md` §B2/c).

## Demande
Rendre `reference_id` **obligatoire** sur `POST /api/mobile/product/save` (et, si pertinent,
sur le save web équivalent) à l'**affectation** d'un produit à un sous-ensemble **qui possède
au moins une référence active**, avec le contrat d'erreur figé en C15 :

| Cas | Code HTTP | Message (proposé) |
|---|---|---|
| `reference_id` absent alors qu'une référence est requise | **400** | « Référence obligatoire. » |
| `reference_id` n'appartient pas au sous-ensemble choisi | **400** | « Référence invalide pour ce sous-ensemble. » |
| Sous-ensemble **sans aucune référence active** | **409** | « Aucune référence disponible : un administrateur doit d'abord en créer une. » |

Contraintes à préserver :
- **Backward-safe pour l'édition** : un produit **déjà affecté** que l'on ré-enregistre sans
  toucher à la référence ne doit pas être rejeté (conserver l'ancienne `reference_id` si le
  sous-ensemble est inchangé et qu'une référence existe déjà). L'obligation vise la **1re
  affectation** / le **changement de sous-ensemble**.
- Un sous-ensemble **sans référence** ne doit pas bloquer indéfiniment : d'où le **409**
  explicite (l'admin crée une référence), pas un 400 silencieux.
- Les libellés exacts sont **proposés** ; tu peux les ajuster — l'APK affiche le message
  renvoyé (`{"error": ...}`) tel quel.

## Côté APK (déjà prêt — v0.9.58)
- L'APK **envoie déjà** `reference_id` quand une référence est choisie (cascade M20).
- L'APK **affiche déjà** les erreurs backend `{"error": ...}` (via `MobileApiResponseReader`)
  → les 400/409 s'afficheront à l'opérateur sans changement.
- **Garde-fou UX ajouté (v0.9.58)** : si le sous-ensemble propose des références et qu'aucune
  n'est choisie, l'APK bloque le save avec « Référence obligatoire… » **avant** l'appel — le
  serveur reste la source de vérité. Aucune règle métier critique uniquement côté APK :
  l'enforcement réel reste **le tien** (cette demande).

## Diff clé en main (préparé côté APK — à vérifier/committer par le socle)

Basé sur `main` @ `app/api/routes/product.py`, handler `mobile_product_save`. Tout est déjà
importé (`ReferenceRepository` L47, `UNASSIGNED_PRODUCT` L30, `ApiError` utilisé). Aucune
migration. Insertion **juste après** la résolution de `reference_id` (le bloc
`raw_reference_id = data.get("reference_id") … or (old.reference_id if old else None)`),
**avant** la boucle `for field in field_repo.active_fields("general", …)` :

```python
    # Point c (référence obligatoire à l'affectation, activé PO 2026-07-03) : un produit
    # affecté à un sous-ensemble structuré doit porter une référence de ce sous-ensemble.
    # Backward-safe : un ré-enregistrement qui conserve la référence (reference_id non nul
    # via old) passe ; un changement de sous-ensemble sans choisir une réf. valide échoue.
    if product_category_id and product_name and product_name != UNASSIGNED_PRODUCT:
        available_references = ReferenceRepository(db).list_for_sous_ensemble(product_category_id)
        if not available_references:
            raise ApiError(409, "Aucune référence disponible : un administrateur doit d'abord en créer une.")
        if reference_id is None:
            raise ApiError(400, "Référence obligatoire.")
        if all(int(ref["id"]) != reference_id for ref in available_references):
            raise ApiError(400, "Référence invalide pour ce sous-ensemble.")
```

Comportement obtenu (vérifie stp) :
- **1re affectation** à un sous-ensemble avec références, sans réf. choisie → **400 obligatoire**.
- **Changement de sous-ensemble** sans choisir une réf. du nouveau (reference_id reste
  l'ancienne, hors liste du nouveau) → **400 invalide**. ✅ (l'APK force déjà le choix)
- **Ré-édition** (même sous-ensemble, réf. conservée) → passe (reference_id non nul via old).
- **Sous-ensemble sans aucune référence active** → **409** (admin crée d'abord une réf.).
- Produit **non affecté** (`UNASSIGNED_PRODUCT`) → non concerné (pas d'enforcement).

### Parité web (ton choix)
Pour couvrir aussi le save **web** d'un seul endroit, tu peux préférer déplacer cette règle
dans `ProductSaveService.persist` (source unique web+mobile) plutôt que dans le handler
mobile. Le handler mobile ci-dessus est le minimum turnkey ; la centralisation service est
plus DRY mais touche le flux web (à valider avec ses tests). **À toi de trancher.**

### Test suggéré
- `tests/test_mobile_*` : ajouter 3 cas (400 obligatoire / 400 invalide / 409 aucune réf.)
  + 1 cas backward-safe (ré-édition avec réf. conservée → 200). MariaDB si upsert impliqué,
  sinon SQLite (l'assignation ne passe pas par l'upsert MySQL-only).

## Version
Numéro de version backend = ton ressort (`main`). Rien à proposer de mon côté.

## Statut
Diff clé en main fourni ci-dessus. En attente de ta vérification + commit dans `main`. Dès
que `main` rejette les cas, le point c est pleinement actif (APK déjà alignée, v0.9.58).
