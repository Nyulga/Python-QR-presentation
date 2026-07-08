# CAMPAGNE « ÉCLATEMENT GOD FILES » — juillet 2026 (document PO)

> Vue d'ensemble pour le Product Owner. Chaque instance reçoit UNIQUEMENT sa fiche
> `MISSION_Mx_*.md` (autonome). Ce document sert au PO pour lancer, suivre et merger.

## 1. Origine

Audit de conformité SKILL.md du 2026-07-08 sur `main` @ `50acf90`
(app python **v2.58.0**, app mobile **0.9.61 / versionCode 71**) :

- `mobile-android/.../MainActivity.kt` = god file majeur : **4 049 lignes, 169 fonctions** (~60 % du Kotlin) ;
- routes python : **61 `commit()` / 16 `rollback()`** dans `app/web/routes` + `app/api/routes`
  (pas de couche application, violation SKILL §10) ;
- `app/api/routes/mobile.py` = 853 lignes multi-domaines ; `helpers.py` / `common.py` = noms vagues (§14) ;
- `app/domain/repositories/quality.py` (896 L) et `product_query.py` (878 L) très gros.

## 2. Les 4 missions

| # | Titre | Instance | Branche | Zone exclusive | Cible |
|---|-------|----------|---------|----------------|-------|
| M1 | Éclater MainActivity.kt | Codex ou Claude-APK | `refactor/mobile-mainactivity-split` | `mobile-android/**` | MainActivity ≤ ~1 000 L, KDoc FR |
| M2 | Couche application web (logistique + fin de fab) | Claude backend | `refactor/web-application-logistique` | `app/web/routes/{logistique,manufacturing,common}.py` + `app/application/**` | 0 commit()/rollback() dans ces routes |
| M3 | Découper l'API mobile | Claude ou Codex | `refactor/api-mobile-split` | `app/api/routes/mobile.py` + `helpers.py` | paquet par domaine, contrat APK inchangé |
| M4 | Découper les gros repositories | Claude (optionnelle → vague 2) | `refactor/repositories-split` | `app/domain/repositories/{quality,product_query}.py` | ≤ ~500 L/fichier, ré-exports compat |

Toutes les branches partent de **`origin/main` @ `50acf90`**. Refactor **iso-fonctionnel strict**
partout : zéro changement de comportement, de contrat API, d'UI, de schéma DB. Aucune migration.

## 3. Mise en place par le PO (avant lancement)

**Une instance = un dossier de travail dédié.** Ne JAMAIS lancer 2 instances dans le même
checkout (elles partagent la branche active → catastrophe). Depuis `D:\New project` :

```bash
git fetch origin
git worktree add "D:/missions/m1" -b refactor/mobile-mainactivity-split origin/main
git worktree add "D:/missions/m2" -b refactor/web-application-logistique origin/main
git worktree add "D:/missions/m3" -b refactor/api-mobile-split origin/main
git worktree add "D:/missions/m4" -b refactor/repositories-split origin/main
```

Puis lancer chaque instance dans SON dossier et lui coller le contenu de sa fiche
`MISSION_Mx_*.md` (ou lui indiquer le chemin du fichier).

## 4. Coordination — comment chacun sait où en est l'autre

- Chaque instance **committe sur SA branche** un fichier `docs/ai/missions/STATUS_Mx.md`
  (format imposé dans sa fiche) et le **met à jour + pousse à CHAQUE fin de lot**.
- N'importe qui (PO ou instance) lit le statut des autres sans changer de branche :

```bash
git fetch origin
git show origin/refactor/mobile-mainactivity-split:docs/ai/missions/STATUS_M1.md
git show origin/refactor/web-application-logistique:docs/ai/missions/STATUS_M2.md
git show origin/refactor/api-mobile-split:docs/ai/missions/STATUS_M3.md
git show origin/refactor/repositories-split:docs/ai/missions/STATUS_M4.md
```

- Chaque instance fait ce tour d'horizon **avant chaque nouveau lot** et note dans son
  STATUS toute dépendance détectée.

## 5. Demandes inter-missions — qui fait quoi

**Règle d'or : on ne code JAMAIS dans la zone d'un autre.** Si une mission a besoin d'un
changement hors de sa zone, elle rédige une DEMANDE et c'est le **propriétaire** qui réalise.

Routage des demandes :

| Besoin concernant… | Propriétaire |
|---|---|
| Kotlin / APK / `mobile-android/**` | **M1** |
| Endpoints `/api/mobile/*`, `app/api/routes/mobile*`, `helpers.py` | **M3** |
| Pages web logistique / fin de fab, `app/application/**`, `common.py` | **M2** |
| `app/domain/repositories/quality.py` ou `product_query.py` | **M4** |
| Tout le reste (autres routes, domain, alembic, templates, features) | **PO** (hors campagne — à planifier séparément) |

Exemple concret : si M1 (mobile) a besoin d'un ajustement backend d'un endpoint
`/api/mobile/*`, M1 rédige la demande, **M3 réalise** dans sa branche, M1 en dépend au merge.

Circuit : le demandeur crée `docs/ai/missions/demandes/DEMANDE_<n>_<Mx>_vers_<My>.md`
sur SA branche (modèle dans les fiches), le signale dans son STATUS **et au PO** ;
le PO transmet le contenu à l'instance propriétaire ; le propriétaire répond dans son
STATUS + réalise (ou refuse avec motif). Une demande acceptée crée une **dépendance de
merge** à noter dans les 2 STATUS.

⚠️ La campagne est iso-fonctionnelle : un besoin de NOUVELLE fonctionnalité backend qui
apparaît en cours de route = dérive de périmètre → STOP et arbitrage PO.

## 6. Versions et collisions (procédure éprouvée PRs #13/#14)

- M2/M3/M4 : bump **patch** python (2.58.x) : `pyproject.toml` + `app/__init__.py` + `CHANGELOG.md`.
- M1 : **pas de bump python** ; `versionName` 0.9.62+ / `versionCode` 72+ dans
  `mobile-android/app/build.gradle.kts` + entrée CHANGELOG racine « mobile 0.9.6x ».
- Collision inévitable sur CHANGELOG / version / PROJECT_MEMORY : **la première PR mergée
  gagne** ; les autres re-mergent `main` dans leur branche, empilent le CHANGELOG,
  rebumpent, relancent les tests, puis leur PR redevient verte.

## 7. Ordre de merge conseillé

1. **M3** (risque minimal : verrouillée par les 22 tests de contrat) ;
2. **M2** ;
3. **M4** (ses ré-exports absorbent tout) ;
4. **M1** : indépendante (zone mobile seule) → mergeable À TOUT MOMENT.

Si 3 instances seulement : reporter M4 en vague 2.

## 8. Pendant la campagne

- **Geler les features** sur : logistique web, fin de fab web, API mobile, repositories
  quality/product_query, et le Kotlin. Toute urgence → arbitrage PO avant de lancer.
- Critère de fin de campagne : les 4 PRs mergées, CI verte sur `main`,
  plus aucun fichier > 1 000 lignes côté Kotlin, plus aucun `commit()` dans
  logistique/manufacturing web, `mobile.py` éclaté, repositories ≤ ~500 L.

## 9. Dette restante APRÈS la campagne (vague 2, hors périmètre)

- ~45 `commit()` restants dans les autres routes (admin, settings, users, sav, serial,
  quality web, auth) → réutiliser le pattern `app/application/` posé par M2 ;
- `app/domain/models.py` (ORM sous domain, §9.1 strict) : volontairement non traité ;
- templates/JS : jamais audités en profondeur (règles métier côté front à vérifier).
