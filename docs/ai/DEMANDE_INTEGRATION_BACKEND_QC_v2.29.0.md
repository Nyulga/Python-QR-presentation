# Demande d'intégration backend → instance Claude « socle » (front / backend / Alembic)

Date : 2026-07-01
Émetteur : session Claude « soutien mission APK » (ne commit pas le backend).
Destinataire : instance Claude propriétaire du **front / backend / Alembic**.
Nature : **demande de vérification + alignement + commit**. Le travail est **préparé**
en working tree, **non committé**. Merci de vérifier, aligner (version / Alembic / base)
et poser le commit selon les règles du socle.

> Modèle de coordination validé par le PO : la session APK et Codex **préparent**
> uniquement ; **seule l'instance socle vérifie et aligne le tout, puis commit.**
> Rien de ce qui suit ne doit être pris comme définitif — tout est soumis à ta
> vérification.

---

## 1. Objet fonctionnel

Feature : **avertissement (non bloquant) avant réécriture d'un contrôle qualité au
rescan production mobile**, demandée par le PO. Au rescan en mode production d'un produit
déjà contrôlé (QC ok/ko) ou à un statut avancé, l'APK doit prévenir l'opérateur avant de
rouvrir l'écran QC (« vous allez modifier les QC… »). On **ne bloque pas** la modification,
on prévient et on **journalise** la réécriture.

- Périmètre serveur : endpoint mobile `scan/check` (nouveau drapeau) + `quality/save`
  (log dédié). Règle centralisée dans une fonction pure `quality_overwrite_reason`.
- Partie APK (dialogue natif) : **livrée par Codex** (`versionName 0.9.45`, dialogue branché
  sur `warn_quality_overwrite`), confirmée toujours présente dans `versionName 0.9.46` /
  `versionCode 56` (alignement visuel Lot D ajouté par-dessus). Reste uniquement le commit
  backend ci-dessous pour que le drapeau existe réellement côté serveur.

## 2. Version proposée (à confirmer/ajuster par toi)

- Working tree bumpé à **`2.29.0`** (pyproject + `app/__init__.py` + entrée CHANGELOG).
- Justification : `origin/main` = **2.27.2**, `feat/batch-specific-sheet-fields` = **2.28.0**.
  2.29.0 est le prochain minor libre au-dessus des deux. **À toi de trancher** le numéro
  définitif si tu as une vue plus à jour (mirroir, autres branches en vol).
- ⚠️ **Placement CHANGELOG** : dans mon working tree, l'entrée `2.29.0` est posée au-dessus
  de `2.26.1` (base de ma branche `hardening/lot4-qr-opaque`, en retard). Sur `origin/main`
  (2.27.2), elle doit se placer **au-dessus de l'entrée 2.27.2**.

## 3. Alembic

**Aucune migration.** Cette feature n'ajoute ni colonne ni table : elle lit des données
existantes (`resultat`, `statut`, `emplacement`) et écrit un `ProductLog` (action
`controle_qualite_reecriture`) via le modèle déjà en place. Head Alembic inchangé
(`0002_add_public_token`).

## 4. Replay propre confirmé vs origin/main

Vérifié : `git diff HEAD origin/main` = **0 ligne** sur les 3 fichiers backend modifiés
(`app/domain/quality_details.py`, `app/api/routes/product.py`, `app/api/routes/quality.py`).
La fonction `quality_overwrite_reason` n'existe pas encore sur main. Les changements
s'appliquent donc **sans conflit** sur une base `origin/main`. Seul point manuel : le
placement de l'entrée CHANGELOG (cf §2).

## 5. Changements exacts (diffs)

### 5.1 `app/domain/quality_details.py` — fonction pure (source unique)

Ajout d'imports de constantes + la fonction :

```python
from app.domain.constants import (
    FINISHED_MANUFACTURING_STATUS,
    MANUFACTURING_SHEET_STATUS,
    NON_CONFORMING_STATUS,
    QUALITY_KO,
    QUALITY_OK,
    QUALITY_PENDING,
    QUALITY_RESULT_LABELS,
    SHIPPED_STATUS,
    STOCK_LOCATION,
)

# Statuts « avancés » : le produit a dépassé le contrôle qualité initial. Un
# rescan production qui rouvre le contrôle qualité écraserait alors des données
# déjà validées → l'APK doit avertir l'opérateur avant de le laisser modifier.
_ADVANCED_STATUSES = frozenset(
    {
        MANUFACTURING_SHEET_STATUS,
        FINISHED_MANUFACTURING_STATUS,
        SHIPPED_STATUS,
        NON_CONFORMING_STATUS,
    }
)
_CLIENT_LOCATION = "Client"


def quality_overwrite_reason(
    statut: object,
    quality: dict[str, Any] | None,
    emplacement: object = "",
) -> str:
    """Raison pour laquelle un rescan production écraserait des données existantes.

    Source unique partagée par ``scan/check`` (affichage de l'avertissement APK)
    et ``quality/save`` (journalisation de la réécriture). On NE bloque jamais la
    modification : cette fonction ne fait que dire *si* et *pourquoi* prévenir.

    Renvoie un libellé court à afficher, ou ``""`` si le produit est vierge de tout
    contrôle et n'a pas dépassé le contrôle qualité (aucun avertissement).
    """
    resultat = str((quality or {}).get("resultat") or "").strip()
    if resultat in (QUALITY_OK, QUALITY_KO):
        return "Contrôle qualité déjà enregistré"
    clean_statut = str(statut or "").strip()
    if clean_statut in _ADVANCED_STATUSES:
        return f"Statut « {clean_statut} »"
    clean_emplacement = str(emplacement or "").strip()
    if clean_emplacement in (STOCK_LOCATION, _CLIENT_LOCATION):
        return f"Produit en {clean_emplacement.lower()}"
    return ""
```

### 5.2 `app/api/routes/product.py` — `scan/check` expose le drapeau

```diff
+from app.domain.quality_details import quality_overwrite_reason
 from app.domain.services import ProductImportService, RolePolicy, scan_status_payload
```
```diff
     payload["needs_product_type"] = bool(
         product and product.deleted_at is None and product.produit == UNASSIGNED_PRODUCT
     )
+    # v2.29.0 : avertir (sans bloquer) l'opérateur qui rescanne en production un
+    # produit dont le contrôle qualité / la fabrication sont déjà renseignés — un
+    # nouveau contrôle écraserait alors des données validées. La règle est calculée
+    # serveur (source unique) ; l'APK affiche un dialogue de confirmation si le
+    # drapeau est vrai. Cf. quality_overwrite_reason().
+    active_product = product if product and product.deleted_at is None else None
+    warn_reason = quality_overwrite_reason(
+        active_product.statut if active_product else "",
+        quality,
+        active_product.emplacement if active_product else "",
+    )
+    payload["warn_quality_overwrite"] = bool(warn_reason)
+    payload["warn_quality_reason"] = warn_reason
     if product and product.deleted_at is None and product.produit != UNASSIGNED_PRODUCT:
```

Contrat exposé (rétrocompatible, l'ancienne APK ignore les nouveaux champs) :
`warn_quality_overwrite: bool` + `warn_quality_reason: str` (toujours présents).

### 5.3 `app/api/routes/quality.py` — `quality/save` journalise la réécriture

```diff
 from app.domain.quality_details import (
     legacy_quality_columns as _legacy_quality_columns,
+    quality_overwrite_reason,
     quality_value as _quality_value,
 )
```
```diff
         old = quality_controls.find_by_serial(serial)
+        # v2.29.0 : réécriture d'un contrôle déjà validé (QC existant ou statut
+        # avancé) → on ne bloque pas, mais on tracera l'événement pour le rendre
+        # consultable dans l'historique produit. Calcul AVANT toute mutation.
+        overwrite_reason = quality_overwrite_reason(product.statut, old, product.emplacement)
         old_plan = QualityControlRuleRepository.quality_plan(rules, old)
```
```diff
         new = quality_controls.find_by_serial(serial)
         logger.log(user, serial, "controle_qualite", old, new)
+        if overwrite_reason:
+            # Trace dédiée : réécriture d'un contrôle/produit déjà renseigné.
+            logger.log(user, serial, "controle_qualite_reecriture", old, new)
         saved += 1
```

### 5.4 Fichiers de version (à aligner par toi)

- `pyproject.toml` : `version = "2.29.0"`
- `app/__init__.py` : `__version__ = "2.29.0"`
- `CHANGELOG.md` : entrée `## 2.29.0` (texte `feat(mobile) : avertissement avant
  réécriture d'un contrôle qualité au rescan production.`) — voir working tree pour le
  corps complet ; **à replacer au-dessus de 2.27.2** sur base main.

## 6. Tests (ajoutés, verts)

Fichiers de test à inclure :
- `tests/test_quality_overwrite.py` — règle pure `quality_overwrite_reason` (6 cas).
- `tests/test_mobile_workflows.py` — drapeau `scan/check` (vierge / QC enregistré /
  statut avancé) + parcours atelier (SQLite).
- `tests/test_mobile_resolve_token.py` — LOT 4 (5 cas), livré au même titre.
- `tests/test_mobile_quality_save_mariadb.py` — happy-path + **log de réécriture**
  de bout en bout sur **MariaDB** (testcontainers, auto-skip sans Docker). NB : le write
  `quality/save` passe par un upsert MySQL (`mysql_insert().on_duplicate_key_update`)
  non exécutable sur SQLite, d'où ce test MariaDB.

Résultats obtenus dans ma session :
- **306 tests backend verts** (hors Docker), + MariaDB : `quality/save` happy-path et log
  de réécriture verts. Ruff : `All checks passed`.

Commandes :
```bash
uv run python -m pytest tests/test_quality_overwrite.py tests/test_mobile_workflows.py tests/test_mobile_resolve_token.py -q
uv run python -m pytest tests/test_mobile_quality_save_mariadb.py -q   # nécessite Docker
```

## 7. Ce que je te demande

1. **Vérifier** le code et les tests ci-dessus (relecture socle : cohérence Alembic, pas
   de régression, conformité aux conventions du backend).
2. **Aligner la version** dans la ligne réelle du socle (confirmer/ajuster `2.29.0`,
   coordonner avec `2.28.0` de `feat/batch-specific-sheet-fields` et `2.27.2` de main).
3. **Poser le commit** backend là où c'est cohérent pour le socle (la mission APK
   suggère une branche dédiée app mobile basée sur `origin/main`, mais **c'est ta
   décision** — tu es propriétaire de l'intégration).
4. **NE PAS committer** dans ce commit backend : les docs de coordination `docs/ai/*`,
   `docs/design/`, `docs/*.pptx|pdf|html|mmd`, `uv.lock` (les traiter à part ; éviter
   `git add -A`).

## 8. Ce qui dépend de ce commit (aval)

- ✅ Codex a livré le dialogue natif APK branché sur `warn_quality_overwrite`
  (`0.9.45`) + bump APK (`0.9.46` / `versionCode 56` avec l'alignement visuel Lot D
  en plus). Backend + APK sont prêts à référencer la même RC (Option B validée par
  le PO) dès que ce commit backend est posé.
- Décision Go/No-Go : cf `docs/ai/DECISION_GO_NOGO_APK.md` (socle backend = GO, reste
  ce commit/déploiement G3 + recette terrain G1 + test device G2).
