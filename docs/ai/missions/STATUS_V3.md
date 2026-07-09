# STATUS V3 — Zéro transaction en présentation

- Mise à jour : 2026-07-09 (finalisation L7) | Branche : `refactor/vague3-transactions` (mergée avec `origin/main` v2.66.0) — version finale **2.66.1**
- État : **TERMINÉ — en attente de merge PO (PR #30)**. Cible ∅ atteinte ; suite mergée verte.
- Préalable §0 (mobile.py supprimé de main) : vérifié le 2026-07-09 : **OUI** (`git cat-file -e origin/main:app/api/routes/mobile.py` échoue → fichier absent)
- Base réelle : `origin/main` @ `61aa9be` = **v2.65.0** (PR #29 QC-live mergée) — supérieure au `462ee37`/v2.64.2 attendu par la fiche ; base ≥ satisfaite (§8 prévoit que main bouge). PR #29 n'a ajouté AUCUNE transaction en route → baseline inchangée.

## Lots

- **L0** ✅ Cadrage : worktree dédié `D:/missions/v3` créé depuis `origin/main` ; fiche V3 + ce STATUS committés ; baseline tests/ruff établie.
- **L1** ✅ Sentinelles CI :
  - `tests/test_architecture_garde_fous.py` (nouveau) : *zéro transaction en présentation* — allowlist exacte fichier → (commit, rollback), ne peut que décroître, cible ∅.
  - `tests/test_module_shadowing_guard.py` : *anti-shadowing* — DÉJÀ livré par PR #28, vérifié présent + vert. Non redéveloppé.
- **L2** ✅ API produits + utilisateurs : `api/routes/product.py` (4→0) + `api/routes/users.py` (2→0). Nouveaux cas d'usage `enregistrer_scans_mobiles`, `signaler_article_manquant` ; réutilisation `importer_produits`, `mettre_produit_corbeille` (+ param `source`), `enregistrer_utilisateur`, `changer_mot_de_passe`. Diff routes vide.
- **L3** ✅ API mobile (contrat APK figé) : `mobile/manufacturing.py` (3c/1r→0) + `mobile/logistique.py` (1c/2r→0). Nouveaux cas d'usage `fin_fabrication_mobile.py` (3) + `champs_logistique_mobile.py` (apply+valider) ; réutilisation `finaliser_bon_livraison`. Helpers d'écriture migrés présentation→application ; défs de champs mutualisées avec le web. Diff routes vide (vs origin/main).
- **L4** ✅ API numéros de série : `api/routes/serial.py` (3c/1r→0). Nouveaux cas d'usage `generer_numeros_serie_mobile` (préfixe obligatoire) + `executer_action_serials_mobile` ; réutilisation `tracer_export_serials`. Diff routes vide.
- **L5** ✅ Web+API quality / settings / admin : web quality.py (3c→0), **api/routes/quality.py (1c→0, non listé dans un lot §6 mais requis pour ∅)**, settings.py Fiche Client (2c→0), admin.py (2c→0). Nouveaux : paquet `app/application/qualite/` (4 cas d'usage), `settings/clients.py`, `raccourcis.enregistrer_vue_rapide`, `catalogue/selection_categorie.py` (déplacement de `_selected_category` + suppression `category_selection.py`). **Sentinelle allowlist = ∅ (0/0).**
- **L6** ✅ Domaine propre : `product_save.py` ne commit plus (docstrings à jour) ; nouveau cas d'usage `app/application/product/sauvegarde.py` `enregistrer_produit` (câblé dans product.py + admin.py) ; docstring `reference.py` corrigée. **Vérif exhaustive : tout commit/rollback vit en `app/application/` + 4 fichiers d'infra légitimes (uow, main, logging, public_mirror).**
- L7 — Bilan §21 + PROJECT_MEMORY + merge origin/main : en cours

## Compteur allowlist sentinelle

- **Départ (vague 3) : 21 commit / 4 rollback** en routes (`app/web/routes` + `app/api/routes`). Cible : **0 / 0**.
- **Restant après Lot 5 : 0 commit / 0 rollback — CIBLE ∅ ATTEINTE** (L2 -6c ; L3 -4c/-3r ; L4 -3c/-1r ; L5 -8c dont api/routes/quality.py). Reste hors routes : `app/domain/product_save.py` (Lot 6).

## Preuve « contrat de routes figé » — méthode

- ⚠️ La méthode `effective_route_contexts()` suggérée par la fiche §5 s'est révélée **NON fiable** ici (FastAPI 0.138) : elle retourne des routes FANTÔMES issues d'un état global partagé entre worktrees du même venv (ex. routes `/facturation` de `origin/main` apparaissant dans un worktree qui ne contient pas le fichier).
- **Méthode retenue (déterministe)** : diff des **décorateurs `@router` source** (path + name + method) entre la branche et sa base `61aa9be`. Résultat : **134 décorateurs identiques, diff vide** → mon refactor ne modifie aucun décorateur (par construction : je ne change que des corps de fonctions + déplacements de helpers).

## ⚠️ origin/main a avancé pendant la campagne

- `origin/main` = **`5d1e2e8` (v2.66.0, PR #31 « facturation »)**, au-delà de ma base `61aa9be`. Feature ADDITIVE (nouveau `app/web/routes/facturation.py` + `app/application/facturation/` + page Produits). Réconciliation prévue à la finalisation (§8) : merge `origin/main` → résoudre CHANGELOG/version (rebump au-dessus de 2.66.0) → relancer la suite.

Répartition de départ (allowlist figée dans le test) :

| Fichier | commit | rollback |
|---|---|---|
| `app/api/routes/product.py` | 4 | 0 |
| `app/api/routes/serial.py` | 3 | 1 |
| `app/api/routes/mobile/manufacturing.py` | 3 | 1 |
| `app/api/routes/users.py` | 2 | 0 |
| `app/api/routes/quality.py` | 1 | 0 |
| `app/api/routes/mobile/logistique.py` | 1 | 2 |
| `app/web/routes/quality.py` | 3 | 0 |
| `app/web/routes/settings.py` | 2 | 0 |
| `app/web/routes/admin.py` | 2 | 0 |

Hors routes (Lot 6) : `app/domain/product_save.py` = 1 commit (décision transactionnelle à sortir du domaine).

## Tests / qualité

- pytest : L0-L2 → **427 passed** ; L3 → 404 passed / 0 failed / 23 skipped (skips = timeout conteneur MariaDB sous charge, hors code ; MariaDB isolé revert 2 passed) ; L4 → 426 passed / 1 skipped ; L5 → **427 passed / 0 failed / 0 skipped** (MariaDB inclus). SQLite/TestClient : 100 % verts.
- ruff : **0 erreur** (app + tests).
- Version : bump **2.65.0 → 2.65.1** (pyproject + app/__init__ + CHANGELOG).
- CI : à observer après push.

## Décisions d'architecture (assumées)

- **Style transactionnel** : les transactions déplacées sont écrites en `commit()`/
  `rollback()` **brut transplanté verbatim** dans les cas d'usage, PAS via le
  contextmanager `transaction(db)` que suggère la fiche §3.3. Justification :
  (1) convention maison écrasante — 20 cas d'usage `app/application/` en raw commit
  contre 1 seul en `transaction(db)` (SKILL « lire comme le code environnant ») ;
  (2) **préservation exacte de la sémantique d'erreur** — `transaction(db)`
  rollback sur toute exception, ce qui changerait le comportement des routes à
  rollback conditionnel / succès partiel batch / HTTP-200-portant-l'erreur
  (risque #1 du Lot 3) ; (3) tous les invariants durs de la fiche restent
  respectés (aucune transaction en présentation, atomicité, docstrings FR).
  Latitude accordée par la fiche : « Tu es MAÎTRE des choix internes tant que les
  invariants sont respectés ».
- **Observation hors périmètre** : `app/api/routes/settings.py` utilise déjà
  `with transaction(db):` DANS la route (0 `commit()` brut → invisible à la
  sentinelle). C'est une décision transactionnelle en présentation au sens §10,
  mais hors table §1 (0 raw commit) et hors zone de ménage explicite → laissé tel
  quel, signalé au PO.

## Modèle / effort utilisés

- L0+L1 : Opus 4.8 (claude-opus-4-8), effort faible/moyen — conforme fiche §6 (recommandé Sonnet 5 ; Opus 4.8 = choix sûr toute-mission acté §4.1).

## Prochaine action

- **Le PO merge PR #30** (https://github.com/Nyulga/Python-QR-Code/pull/30). Puis déploiement standard (aucune migration ajoutée par la vague 3 ; la migration 0013 vient de la facturation v2.66.0 déjà sur main).

## Risques / blocages

- Aucun blocage. Refactor iso-fonctionnel ; contrat APK figé préservé (contrat de routes inchangé, 22 tests mobiles + workflows verts).
- Point d'attention doc : la méthode `effective_route_contexts()` de la fiche §5 est inutilisable ici (routes fantômes inter-worktrees) — remplacée par le diff des décorateurs `@router` (voir section « Preuve »).
