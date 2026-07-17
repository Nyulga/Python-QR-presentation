# STATUS — Mission B : Rôles personnalisables / RBAC (feat/roles-personnalisables)

> Tenu à jour par **chaque session** (coordinateur et exécuteurs) à la fin de son
> intervention. Fiche mission : `MISSION_ROLES_PERSONNALISABLES.md` ·
> briefs : `BRIEFS_LOTS_ROLES.md`.

## Règles de la mission (rappel exécuteurs)

1. Lire `SKILL.md` racine + la fiche mission + le brief de son lot AVANT de coder.
2. **Un seul exécuteur à la fois** sur ce worktree (`D:/feat-roles`) — vérifier ici
   que le lot précédent est « revu coordinateur » avant de commencer.
3. Commits sur `feat/roles-personnalisables` uniquement (jamais `main`),
   messages en français, format `feat|fix|chore(scope): description — vX.Y.Z`.
4. Bump **minor** + CHANGELOG par lot fonctionnel (base **1.13.0**) —
   pyproject **+ `app/__init__.py`** + CHANGELOG, les trois.
5. `ruff check` propre + suite pytest verte avant de marquer le lot livré
   (env : `uv sync --extra dev` — JAMAIS `uv sync` seul, il désinstalle les dev).
6. **Priorité absolue de la mission : NON-RÉGRESSION des 3 rôles système**
   (superadmin/admin/operateur) — chaque lot doit laisser la suite existante verte
   SANS modifier les assertions de droits des tests existants.
7. Migration : **0021 UNIQUEMENT** (chaîne principale). Une 2e migration = STOP PO.
8. Mettre à jour le tableau + le Journal en fin de lot.

## Avancement

| Lot | Contenu | Modèle | Statut | Version | Revue coordinateur |
|---|---|---|---|---|---|
| R0 | Setup + re-vérification inventaire post-merge | Fable 5 (coordinateur) | ✅ livré 2026-07-16 | — (docs only) | — |
| R1 | Modèle de données + migration 0021 + seed + PermissionResolver | Opus 4.8 | ✅ livré 2026-07-17 | 1.14.0 | ✅ 2026-07-17 (1 correctif) |
| R2 | Bascule guards + routes + hors-guards vers permissions | Opus 4.8 | ✅ livré 2026-07-17 | 1.15.0 | ✅ 2026-07-17 |
| R3 | UI gestion des rôles + affectation utilisateurs | Sonnet 5 | ⬜ à faire | | ⬜ |
| R4 | Menus/templates par permission + API mobile serveur | Sonnet 5 | ⬜ à faire | | ⬜ |
| R5 | Matrice de non-régression + tests custom + finitions | Sonnet 5 | ⬜ à faire | | ⬜ |

## Journal

- **2026-07-17 — Revue R2 (coordinateur, Fable 5)** : ✅ APPROUVÉ sans correctif.
  Lot le plus sensible de la mission, exécuté avec rigueur ET process respecté
  (committé, suite complète CONFIRMÉE 847 passed/0 skipped — les rappels R1 ont
  porté). Vérifié : consigne D5 appliquée (import catalogue → `produits.importer`,
  admin Legacy → `legacy.administrer`, aucun rôle seedé) ;
  `SYSTEM_ROLE_DEFAULT_PERMISSIONS` = source unique alignée sur le seed corrigé
  (sans `produits.importer` admin) verrouillée par test ; fix login mobile propre
  (`mobile.acces`, refus journalisé dédié) ; `require_mobile_role` supprimé sans
  résidu (grep vide) ; hors-guards traités (`find_for_export` sans tuple en
  domaine, `enregistrer_controles_mobile` → `produits.modifier`) ; reports R3/R4
  explicites et légitimes (drapeaux d'affichage, validation création utilisateur) ;
  UNE seule assertion existante modifiée = renommage d'événement d'observabilité
  (`access_denied_role`→`access_denied_permission`), pas un droit ;
  `ANNEXE_ROUTE_PERMISSION_R2.md` prête pour la matrice R5. Re-vérifié : 39 tests
  ciblés verts (rbac routes, security events, contrat mobile, séries), ruff
  propre, bump 1.15.0 complet.
  **Arbitrage coordinateur (question posée par l'exécuteur)** : `/mobile/csv/import`
  RESTE sur `scan.utiliser` — c'est le flux de scans par lot de l'APK (opérateurs
  terrain), pas une surface d'import de fichiers au sens D5 ; le durcir casserait
  le mobile 1.1.2 (invariant mission). Réexamen prévu au C4 (contrat mobile 1.2).
  Feu vert R3.

- **2026-07-17 — R2 (exécuteur, Opus 4.8)** : bascule des guards et des routes vers
  les permissions, **iso-comportement des 3 rôles système**. **Version 1.14.0 →
  1.15.0** (minor). AUCUNE migration (schéma RBAC = celui du R1).
  - **Guards** : `require_web_user` / `require_api_user` prennent `permission="…"`
    (keyword-only) ; résolveur construit 1×/requête (`get_permission_resolver`,
    cache `request.state`), superadmin court-circuité ; refus →
    `access_denied_permission`. `require_mobile_role` **supprimé** (subsumé par
    `require_api_user(permission=…)` — évite le double contrôle).
  - **28 fichiers de routes** basculés (web + API). Table complète :
    `ANNEXE_ROUTE_PERMISSION_R2.md`. Cas dynamiques : `/products/create`
    (`scan.utiliser` si n° scanné, `produits.creer` sinon) ; préférences perso
    mobile (layout, mot de passe) = authentifié seul.
  - **Fix critique login mobile** (`api/auth.py`) : `mobile.acces` au lieu des 3
    rôles en dur. `/mobile/me` idem.
  - **D5 respectée** : import catalogue → `produits.importer`, admin Legacy →
    `legacy.administrer` (aucun rôle seedé).
  - **Hors guards** : `find_for_export` (booléen `can_export_any` résolu de
    `series.generer`, plus de tuple en domaine) ; `enregistrer_controles_mobile`
    renommage → `produits.modifier`.
  - **Constantes** : `ADMIN_ROLES`/`SCAN_ROLES` retirées de TOUS les guards ;
    conservées + documentées (`constants.py`) pour l'affichage/menus (R4 :
    `is_admin` contexte, `RolePolicy`, `shortcuts`, `layout`) et la validation du
    rôle à la création d'utilisateur (R3 : `users.py`).
  - **Reporté explicitement** : `templating.py` `inline_ui_edit_enabled` (drapeau
    d'AFFICHAGE — la SÉCURITÉ de l'écriture est déjà sur `/ui-text` →
    `libelles.editer`) et `RolePolicy.is_admin` → **R4** ; validation rôle
    `users.py` → **R3**.
  - **Tests** : `test_rbac_permissions_routes.py` (rôle custom web/API, login
    mobile avec/sans `mobile.acces`, `access_denied_permission` journalisé,
    non-régression 3 rôles système). Amorçage des rôles système dans les bases de
    test via listener `after_create` partagé (conftest, source unique
    `SYSTEM_ROLE_DEFAULT_PERMISSIONS`) — les tests ne rejouent pas la migration.
    **1 seule assertion existante modifiée** (observabilité, PAS un droit) :
    `test_security_events` `access_denied_role` → `access_denied_permission`.
  - **⚠️ À trancher coordinateur** : `api/product.py` `/mobile/csv/import` était
    `SCAN_ROLES` et hors périmètre D5 → mappé `scan.utiliser` (non-régressif). Le
    durcir en `produits.importer` serait une régression volontaire admin/opérateur.
  - **Validation** : `ruff` propre ; **suite COMPLÈTE VERTE : 847 passed, 0 failed,
    0 skipped en 33 min 35** (Docker dispo → tous les tests conteneurs MariaDB
    inclus, dont `test_roles_migration` + `test_alembic_no_drift`).
  - **Pour le R3** : sélecteur de rôle dynamique (`users.py`) + page CRUD rôles.

- **2026-07-17 — Revue R1 (coordinateur, Fable 5)** : ✅ APPROUVÉ avec 1 correctif
  de fond appliqué par le coordinateur. Qualité du socle excellente : migration
  0021 (seed AVANT la FK, seed FIGÉ dans la migration sans import du code,
  downgrade documenté), résolveur domaine pur immuable (cache par requête,
  refus journalisé des clés inconnues, superadmin par code), fixture minimale
  (noms de rôles seuls, zéro assertion modifiée).
  **Correctif (violation D5 en germe)** : le seed accordait `produits.importer`
  au rôle `admin` — or depuis la mission A, TOUTES les surfaces d'import de
  fichiers sont superadmin-only (import production supprimé, catalogue+Legacy
  superadmin). Un mapping R2 l'aurait silencieusement rendue à l'admin. Retirée
  du seed (admin = 6+13) + test aligné + consigne explicite ajoutée au brief R2
  (`produits.importer`/`legacy.administrer` = accordées à AUCUN rôle seedé).
  **Vérdict empirique** : suite COMPLÈTE 809 passed / 29 skipped (36 min) —
  l'unique échec était un artefact de la correction appliquée pendant le run
  (fichiers réédités en cours de collecte) ; le test de migration rejoué seul
  ensuite : vert. Ruff propre, bump 1.14.0 complet.
  **Rappels process exécuteurs (à respecter au R2)** : (1) committer son lot
  (règle 3 — le travail était resté non committé, commit fait par le
  coordinateur) ; (2) ne marquer « livré » qu'avec la suite complète VERTE
  CONFIRMÉE (règle 5), pas « en cours de validation ». Feu vert R2.

- **2026-07-17 — R1 (exécuteur, Opus 4.8)** : socle RBAC livré, **iso-comportement**
  (aucun guard basculé — c'est le R2). **Version 1.13.0 → 1.14.0** (minor : pyproject
  + `app/__init__.py` + CHANGELOG).
  - **Nouveau `app/domain/permissions.py`** : registre canonique des **26** permissions
    métier groupées par domaine + libellés FR (`ALL_PERMISSIONS`,
    `is_known_permission`, `permission_label`). Clé inconnue = refus, jamais d'accès
    par défaut.
  - **Modèles** (`app/domain/models.py`) : `Role` (name unique, `is_system`) +
    `RolePermission` (`UNIQUE(role_id, permission)`, FK CASCADE). `users.role` :
    Enum → `VARCHAR(50)` + FK `roles.name` `ON UPDATE CASCADE` (on garde le NOM en
    clair — lisibilité des logs).
  - **Migration `0021`** (chaîne principale, `Revises: 0020`) : crée les 2 tables,
    convertit `users.role`, pose la FK, **sème les 3 rôles système iso-existant** :
    `superadmin` = 0 ligne (tout par code), `operateur` = 6 permissions
    (ex-`SCAN_ROLES`), `admin` = 6 + 14 (ex-`ADMIN_ROLES`). Downgrade réversible
    (retour Enum + DROP). Cartographie tirée du **grep réel des guards** (web + API),
    pas de la seule fiche.
  - **`PermissionResolver`** (`app/domain/services/permission_resolver.py`) +
    **`RoleRepository`** (`app/domain/repositories/role.py`, `permission_map()` en
    1 requête) : instantané immuable construit 1×/requête = « cache par requête »,
    aucun SQL par check ; `superadmin` court-circuité.
  - **Schéma** : `roles`/`role_permissions` ajoutées à `REQUIRED_MAIN_TABLES` (27).
  - **Fixture** : `tests/conftest_mariadb.py` sème les 3 rôles système après
    `create_all` (la FK `users.role` l'exige ; ce n'est PAS une modif d'assertion).
  - **Tests** : `test_permissions_registry.py`, `test_permission_resolver.py`
    (purs + intégration SQLite : superadmin=tout, rôle inconnu=rien, permission
    inconnue refusée+journalisée, cache), `test_roles_migration.py` (MariaDB réelle :
    seed exact rôle×permission, `users.role` varchar+FK, downgrade). **`ruff` propre**,
    `test_roles_migration` + `test_alembic_no_drift` **verts** (modèle↔migration sans
    dérive), 60 tests MariaDB (fixture) verts. Suite SQLite complète en cours de
    validation finale.
  - **Points pour le R2** : basculer les 3 guards sur `permission=…` via un
    `PermissionResolver` construit 1×/requête depuis `RoleRepository.permission_map`.
    Fix critique `auth.py:57` = `mobile.acces`. Cartographie tier→permission figée
    dans le seed 0021 (annexe route→permission à produire au R2 pour la matrice R5).
- **2026-07-16 — R0 (coordinateur, Fable 5)** : worktree `D:/feat-roles` créé depuis
  `origin/main` @ `f57daba` (v1.13.0, missions A + PR #44 mergées). Inventaire des
  permissions RE-VÉRIFIÉ post-merge (chiffres et périmètre dans l'en-tête de la
  fiche v2) : 27 fichiers guardés (36 superadmin / 42 admin / 36 scan / 28
  authentifié), cas dynamiques et comparaisons hors guards cartographiés — dont
  1 découverte nouvelle en couche application
  (`enregistrer_controles_mobile.py:143`). Briefs R1-R5 rédigés. Env de test
  installé (`uv sync --extra dev`). Prochain : exécuteur R1 (Opus 4.8).
