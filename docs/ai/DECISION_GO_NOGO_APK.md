# Décision Go / No-Go — RC APK Innled QR Mobile (version finale)

Mission `MISSION_PROD_APK_SOLID_CODEX_CLAUDE.md`.
Rédigé par Claude (Opus). **Version finale du 2026-07-02** : Codex n'étant plus disponible,
Claude est désormais seul responsable du code APK **et** de la vérification finale (rôle
que tenait Codex). Décision fondée sur des preuves vérifiées, pas d'hypothèses.

## Verdict synthétique

> **Côté code et technique = GO (vérifié).** Tout le refactor SOLID mobile transféré à
> Claude est livré, testé, signé et committé ; l'APK s'assemble et se signe proprement.
> **Mise en production = NO-GO à ce jour**, non pour un défaut technique mais parce que les
> **portes physiques d'exploitation** (recette sur téléphone réel + déploiement backend)
> ne sont pas franchies — et elles ne peuvent l'être que par le PO / l'exploitant, pas en
> session IA. C'est un **GO conditionnel** : la RC part dès que la courte liste ci-dessous
> est cochée.

---

## 1. Critères VÉRIFIÉS ✅

### 1.1 Socle backend
| Critère | État | Preuve |
|---|---|---|
| Aligné Alembic v2.24+ | ✅ | 1 seule tête, lignée linéaire `base → 0001 → 0002` |
| Aucun DDL au démarrage | ✅ | `app/core/database.py` version courte ; aucun `create_all`/`ALTER` |
| Boot valide le schéma (read-only) | ✅ | `app/main.py` lifespan : `validate_main_schema()` en prod |
| Contrat API mobile stable | ✅ | Lot A : 12 endpoints audités (`CANAL_AUDIT_POUR_CODEX.md`) |
| Tests backend au vert | ✅ | 306 tests + MariaDB (avertissement réécriture QC) verts |
| Avertissement réécriture QC committé | ✅ | Instance socle, branche `feat/mobile-qc-overwrite-warning` |

### 1.2 APK — refactor SOLID livré par Claude (transfert PO 2026-07-02)
| Lot | Objet | État |
|---|---|---|
| M16 | Extraction rendu liste scans / tableau serials | ✅ committé |
| M21 | Filet de tests JVM (JUnit) | ✅ committé |
| M17 | Payload + décision qualité (pur, testé) | ✅ committé |
| M18 | Payload fabrication / stock (pur, testé) | ✅ committé |
| M19 | Payload affectation produit (pur, testé) | ✅ committé |
| M22 | Liseré tabbar (visuel C18) | ✅ committé |

Preuves APK (build terminal PO, offline) :
- **APK `0.9.54` / `versionCode 64`**, package `com.apsystech.qrscanner` (+ `.ultradebug`).
- `:app:testDebugUnitTest` : **28 tests JVM verts** (payloads quality/manufacturing/product).
- `:app:assembleIntranetRelease` + `:app:assembleUltraDebug` : OK.
- `apksigner verify` : v1 + v2 `true`, 1 signataire, sur les deux APK.
- **Payloads `quality/save`, `manufacturing/save`+`stock`, `product/save` identiques à
  l'octet** avant/après refactor (équivalence statique + tests) → aucune régression de contrat.
- Branche dédiée **`refactor/mobile-solid-m16-m21`** (7 commits code + 2 commits docs),
  tip vérifié identique à l'octet au code validé. **Non poussée** (attente décision PO).
- Rollback : `mobile-android/docs/ENVIRONNEMENT_APK_PROPRE.md` §« Plan de retour arrière ».

## 2. Portes NON franchies 🔴 — les seules qui séparent de la prod (toutes PO/exploitant)

| # | Porte | Pourquoi bloquant | Qui (⚠️ pas l'IA) |
|---|---|---|---|
| G1 | **Recette terrain non jouée** | `RAPPORT_RECETTE_APK_PROD.md` (14 scénarios, 8 critiques) livré mais pas exécuté sur un vrai poste. « Tous les parcours critiques passent » = non vérifié. | PO / atelier |
| G2 | **APK non installée sur téléphone cible** | Installation par-dessus l'ancienne + lancement sans crash non vérifiés (pas de device en session IA). | PO |
| G3 | **Backend QC non mergé/déployé** | La branche `feat/mobile-qc-overwrite-warning` (avertissement réécriture QC) doit être **mergée dans `main` + déployée** (aucune migration Alembic pour ce lot) avant que le dialogue s'active réellement. | Instance socle (merge) + exploitant (deploy) |

## 3. Non bloquant (à noter)

- **Refactor SOLID APK M16-M19** : purement structurel, payloads prouvés identiques à
  l'octet + 28 tests. À re-vérifier en recette : contrôle qualité simple/lot (scén. 6, 9),
  fin de fab + mise en stock avec champs spécifiques (scén. 7, 8), édition produit (scén. 5).
- **M22 (liseré tabbar)** : purement visuel. Vérification device recommandée.
- **Reste C18 optionnel** (cartes 18dp+bordure, pastilles sémantiques logistique/bundle/stock) :
  micro-polish, à faire avec les retours visuels device.
- **M20 (Références/désignations)** : **hors périmètre de cette RC**. Gelé jusqu'à la
  livraison du backend Références + confirmation du contrat mobile (C15-bis). `reference_id`
  a sa place réservée dans `ProductAssignmentPayloadBuilder`. C'est un **incrément suivant**,
  pas un blocage de la RC actuelle.

## 4. Chemin vers le GO (checklist de sortie)

- [x] Refactor SOLID APK (M16-M19, M21, M22) livré, testé (28 verts), signé, committé.
- [x] Avertissement réécriture QC committé (socle, branche dédiée).
- [ ] **G3** — Backend QC mergé dans `main` + déployé (pas de migration, juste le code).
- [ ] **G2** — APK `0.9.54`/`64` installée par-dessus l'ancienne sur téléphone cible, se lance sans crash.
- [ ] **G1** — Recette terrain jouée : les **8 scénarios 🔴 critiques** au minimum sont GO
  (dont scén. 6 avec dialogue QC actif sur backend réel, et les scénarios refactor 5/7/8/9).
- [ ] Aucune erreur critique non expliquée pendant la recette.
- [ ] Décision PO : pousser/merger la branche `refactor/mobile-solid-m16-m21`.

Toutes cochées → **GO**. Un NO-GO sur un scénario 🔴 rebascule la décision.

---

## Résumé pour le PO (1 phrase)

Tout le code est prêt, prouvé et committé (APK `0.9.54`/`64`, 28 tests verts, payloads
inchangés) ; il ne reste **que des gestes que seul toi/l'exploitant peuvent faire** —
merger/déployer le backend QC, installer l'APK sur un vrai téléphone et jouer la recette
terrain — pour transformer ce GO technique en GO production.
