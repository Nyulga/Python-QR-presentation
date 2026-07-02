# Décision Go / No-Go — RC APK Innled QR Mobile (Lot F)

Mission `MISSION_PARTAGEE_PROD_APK_CLAUDE_CODEX.md` (Lot F initial + mise à jour Lot C2).
Rédigé par Claude (Opus) le 2026-07-01, mis à jour par Claude (Sonnet) le 2026-07-01 sur la base de preuves vérifiées, pas d'hypothèses.

## Verdict synthétique

> **Socle technique backend = GO (vérifié).**
> **Décision de mise en production = NO-GO À CE JOUR** — non pour un défaut technique,
> mais parce que les portes d'**exploitation et de recette terrain** ne sont pas encore
> franchies. C'est un **GO conditionnel** : la RC peut partir dès que la courte liste de
> portes ci-dessous est cochée.

---

## 1. Critères VÉRIFIÉS ✅ (preuves à l'appui)

| Critère mission | État | Preuve |
|---|---|---|
| Backend aligné socle Alembic v2.24+ | ✅ | 1 seule tête `0002_add_public_token`, lignée linéaire `base → 0001_initial_production_schema → 0002` |
| Aucun DDL au démarrage | ✅ | `app/core/database.py` (48 l., version courte : engine / SessionLocal / get_db) ; aucun `create_all`/`ALTER`/`ensure_quality_control_schema` |
| Boot refuse de démarrer si schéma non conforme | ✅ | `app/main.py` lifespan : `validate_main_schema()` en lecture seule en production |
| Contrat API mobile stable, sans divergence | ✅ | Lot A : 12 endpoints audités et documentés (`CANAL_AUDIT_POUR_CODEX.md`) ; nouveaux champs v2.29.0 rétrocompatibles (l'APK actuelle les ignore) |
| Tests backend au vert | ✅ | **306 tests passés** (hors Docker) + MariaDB : `quality/save` happy-path + log de réécriture verts |
| Version et commit identifiés | ✅ | Backend QC : **committé par l'instance socle** (branche `feat/mobile-qc-overwrite-warning`, numéro géré depuis `main`) ; APK Codex : `versionName 0.9.48`, `versionCode 58` |
| Plan de rollback connu | ✅ | `mobile-android/docs/ENVIRONNEMENT_APK_PROPRE.md` §« Plan de retour arrière » (réinstaller dernière APK valide, revenir au dernier commit mobile, revérifier `compileIntranetReleaseKotlin`/`assembleIntranetRelease`) |

## 2. Portes NON franchies 🔴 (raisons du No-Go à ce jour)

| # | Porte | Pourquoi c'est bloquant | Qui |
|---|---|---|---|
| G1 | **Recette terrain non exécutée** | La checklist Lot C (`RAPPORT_RECETTE_APK_PROD.md`, 14 scénarios dont 8 critiques) est **livrée mais pas encore jouée** sur un vrai poste. Le critère mission « tous les parcours critiques passent » est donc **non vérifié**. | PO / atelier |
| G2 | **APK non installée/lancée sur téléphone cible** | Critère mission « l'APK s'installe et se lance sur téléphone cible » non vérifié (pas de device en session IA). Inclut le test d'installation par-dessus l'ancienne (scénario 1). | PO / Codex |
| G3 | **Backend cible non committé ni déployé** | Le backend v2.29.0 (product.py, quality.py, quality_details.py + tests) est **toujours en working tree**, non committé. C'est le Lot C1, confié à l'instance Claude propriétaire du socle (demande d'intégration prête : `DEMANDE_INTEGRATION_BACKEND_QC_v2.29.0.md`). Un backend prod doit être committé + migré à head **avant** démarrage de l'app. | Instance Claude socle (commit) + exploitant (deploy) |

## 3. Points NON bloquants (à noter, pas des No-Go)

- **Correctifs visuels Lot D** (`AUDIT_ECARTS_VISUELS_LOT_D.md`) : appliqués côté APK dans `v0.9.46` (header/CTA/KPI). Purement cosmétiques, n'affectent aucun workflow ni règle métier.
- **Dialogue d'avertissement réécriture QC** : **livré des deux côtés** — règle serveur committée par le socle et dialogue natif APK depuis `v0.9.45` (scan simple + agrégation par lot), refactoré en presenter en `v0.9.47`. Il ne s'activera en recette qu'une fois le backend QC mergé/déployé (G3) ; l'APK reste rétrocompatible avec un backend plus ancien (dialogue simplement inactif).
- **Refactors SOLID APK 0.9.47 / 0.9.48** (extraction `QualityOverwriteWarningPresenter` puis `ActionDialogPresenter`) : déclarés neutres côté contrat (aucun endpoint/payload modifié). Non bloquants **par défaut**, mais à re-vérifier en recette car ils touchent des **dialogues** — cf tableau « Audit régression » dans `RAPPORT_RECETTE_APK_PROD.md` (scénarios 6, 8, 9).

## 4. Périmètre RC — tranché par le PO : **Option B**

Le PO a arbitré le 2026-07-01 pour l'**Option B — RC incluant l'avertissement QC** :
backend QC **et** APK avec le dialogue natif partent ensemble sur la même RC.

État d'avancement de l'Option B :
- ✅ Règle serveur `quality_overwrite_reason` + drapeau `scan/check` + log de réécriture — **committés par l'instance socle** (branche `feat/mobile-qc-overwrite-warning`).
- ✅ Dialogue natif APK consommant `warn_quality_overwrite` — livré (`v0.9.45`), refactoré presenter (`v0.9.47`), confirmé présent en `v0.9.48`.
- ✅ Alignement visuel accueil Lot D — livré (`v0.9.46`).
- 🔴 Reste : **merge dans `main` + déploiement** du backend QC (G3), puis re-jouer le scénario 6 avec le dialogue actif sur backend réel.

## 5. Chemin vers le GO (checklist de sortie)

- [x] Périmètre RC arbitré par le PO : **Option B**.
- [x] Backend QC committé (fait par l'instance socle, branche `feat/mobile-qc-overwrite-warning`).
- [ ] G3 — Backend QC **mergé dans `main` + déployé** (aucune migration requise pour ce lot, juste le déploiement du code).
- [ ] G2 — APK `0.9.48`/`58` installée par-dessus l'ancienne sur téléphone cible, se lance sans crash.
- [ ] G1 — Recette terrain jouée (`RAPPORT_RECETTE_APK_PROD.md`) : les **8 scénarios 🔴 critiques** au minimum sont GO, y compris le scénario 6 avec dialogue QC actif + l'audit régression dialogues (scénarios 6/8/9).
- [ ] Aucune erreur critique non expliquée pendant la recette.
- [ ] Version + commit de la RC figés et notés dans `CODEX_TO_CLAUDE.md`.

Quand toutes les cases sont cochées → **GO**. Un NO-GO sur un scénario 🔴 pendant la
recette rebascule la décision.

---

## Résumé pour le PO (1 phrase)

Le périmètre (Option B) est tranché, le backend QC est committé par le socle et l'APK
`0.9.48`/`58` est prête avec le dialogue ; il reste à **merger/déployer le backend QC dans
`main`** puis **faire jouer la recette terrain sur un vrai téléphone** — ce sont ces deux
étapes, pas un défaut technique, qui séparent aujourd'hui de la mise en production.
