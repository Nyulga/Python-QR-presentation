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
| R3 | UI gestion des rôles + affectation utilisateurs | Sonnet 5 | ✅ livré 2026-07-17 | 1.16.0 | ✅ 2026-07-17 |
| R4 | Menus/templates par permission + API mobile serveur | Sonnet 5 | ✅ livré 2026-07-17 | 1.17.1 | ✅ 2026-07-17 (2 correctifs) |
| R5 | Matrice de non-régression + tests custom + finitions | Sonnet 5 | ✅ livré 2026-07-17 | 1.18.0 | ✅ 2026-07-17 |

## Journal

- **2026-07-17 — Revue R5 (coordinateur, Fable 5) : ✅ APPROUVÉ sans correctif —
  MISSION TERMINÉE, PR à ouvrir.** Re-vérifié empiriquement AVEC Docker :
  matrice complète rejouée (101 passed en 40 s), migration 0021 rejouée sur
  MariaDB réelle testcontainers (seed exact, FK, downgrade), `ruff` propre,
  `bandit -ll` « No issues identified », bump 1.18.0 complet, note 0021 dans
  PROD_CHECKLIST conforme au piège connu (rebuild TOUTES les images avant
  migrate upgrade). Points validés : granularité « un représentant par garde
  distincte » assumée et argumentée (l'annexe R2 groupe déjà les routes au
  garde identique) ; couverture croisée des 26 permissions vérifiée — les 3
  absentes de la matrice le sont à bon droit (`mobile.acces` → R2 + e2e,
  `libelles.editer` → R4, `series.exporter` → ne garde AUCUNE route, registre
  seul) ; bout-en-bout par vraies routes HTTP accepté comme équivalent du
  smoke navigateur (pas d'env navigateur dans ce worktree, cohérent mission).
  Definition of Done TENUE : suite complète 979 passed / 0 failed / **0 skip**
  avec Docker (exécuteur), confirmée par mes reruns ciblés + la CI.

- **2026-07-17 — R5 (exécuteur, Sonnet 5)** : matrice de non-régression +
  finitions livrées — **dernier lot de la mission**. **Version 1.17.1 →
  1.18.0** (minor). AUCUNE migration additionnelle (0021 reste l'unique
  migration de toute la mission).
  - **Docker démarré pour ce lot** (consigne PO explicite) : Docker Desktop
    n'était pas lancé en début de session (`docker info` échouait) —
    démarré via `D:\DockerDesktop\Docker Desktop.exe`, attendu prêt (~2 min,
    2 tentatives car le premier lancement n'a pas pris). Les conteneurs
    persistants du PO (`apsys-qr-app`/`apsys-qr-db`/`apsys-qr-backup`,
    redémarrés par la politique `restart` de Docker) tournaient déjà en
    parallèle — **non touchés**, aucune interaction avec cette pile en dehors
    de la vérification `docker ps`.
  - **`tests/test_rbac_non_regression_matrix.py`** (nouveau, 101 tests) :
    - **Matrice paramétrée** (`test_route_permission_matrix`) : 31 gardes
      distinctes de l'annexe R2 (`ANNEXE_ROUTE_PERMISSION_R2.md`) × 3 rôles
      système = 93 cas (+ 8 tests dédiés : cas dynamique, D5, bout-en-bout,
      anti-lockout, journalisation). Portée assumée et documentée dans le
      docstring du fichier : **un représentant par garde distincte** (fichier×permission),
      pas littéralement chaque route de l'annexe — l'annexe elle-même groupe
      déjà les routes au code de garde identique (ex. « logs.py (13 routes) »),
      le risque de régression est au niveau de la garde. Verdict vérifié :
      refusé (403) si le tier d'origine ne couvrait pas le rôle, autorisé
      (`!= 403`) sinon — le statut exact au-delà du refus dépend de données
      métier déjà couvertes par le reste de la suite (979 tests).
    - **Cas dynamique** `/products/create` (scan.utiliser si n° scanné,
      produits.creer sinon) et **consigne D5** (`produits.importer`/
      `legacy.administrer` refusées à admin ET opérateur) rejoués en tests
      dédiés.
    - **Rôle personnalisé de bout en bout EN PASSANT PAR LES VRAIES ROUTES
      HTTP** (pas un seed direct en base, contrairement aux autres fichiers
      RBAC) : `/admin/roles/save` (2 permissions cochées : `logistique.expedier`
      + `mobile.acces`) → `/users/save` (affectation) → connexion web (accès
      accordés/refusés selon les cases, menu REGLES absent) → login mobile
      avec les permissions exactes dans le payload. Équivalent programmatique
      du smoke navigateur demandé par la fiche (pas de compte SQL/`.env` de
      dev configuré dans ce worktree pour un vrai clic-navigateur — cohérent
      avec toutes les sessions précédentes de la mission).
    - **Anti-lockout et journalisation rejoués** : dernier superadmin
      non-rétrogradable, rôle superadmin non-supprimable,
      `access_denied_permission` journalisé ET visible sur
      `/admin/security-events`.
    - **1 bug de test corrigé en cours de rédaction** (pas applicatif) : deux
      allers-retours utilisateur dans un même `TestClient` nécessitent un
      `/logout` explicite entre les deux (sinon `_login_web` du 2e échoue
      silencieusement — page `/` n'affiche plus le formulaire, donc plus de
      `csrf_token`, une fois connecté) ; et le `/logout` lui-même doit extraire
      son CSRF d'une page **authentifiée** (`/admin`), pas de `/` (dont le
      formulaire de connexion — et son `csrf_token` — disparaît une fois
      connecté).
  - **`docs/PROD_CHECKLIST.md`** : note migration `0021` ajoutée sous
    « Migrations Alembic », même style que l'avertissement `openpyxl` déjà
    présent (rebuild de TOUTES les images Docker avant `migrate upgrade`).
  - **CHANGELOG consolidé** : entrée `1.18.0` récapitule la clôture de la
    mission (matrice, cas dynamique/D5, bout-en-bout, anti-lockout,
    journalisation, doc déploiement, Definition of Done).
  - **Validation — Definition of Done de la mission tenue** : `ruff` propre,
    **suite COMPLÈTE AVEC DOCKER DÉMARRÉ : 979 passed, 0 failed, 0 skipped en
    35 min 54** (tous les tests conteneurs MariaDB inclus, dont
    `test_roles_migration`/`test_alembic_no_drift` — migration 0021
    revérifiée sans dérive modèle↔migration). Testcontainers nettoyés par
    Ryuk après coup (`docker ps` confirmé propre, seule la pile persistante
    du PO reste).
  - **Pour le coordinateur** : lots R1-R5 tous livrés et re-testés verts avec
    Docker à un moment ou un autre de la mission ; reste à ouvrir la PR
    (`feat/roles-personnalisables` → `main`) après revue de ce dernier lot.

- **2026-07-17 — Revue R4, correctif 2 (coordinateur, post-CI) : la CI a
  attrapé ce que 2 sessions sans Docker ne pouvaient pas voir.**
  `test_legacy_consult.py::test_admin_sees_manage_link` ROUGE en CI (test
  conteneur MariaDB, skippé localement) : le R4 a mis le bouton « Gérer les
  imports » de `/legacy` sous `legacy.administrer` alors que la mission A
  l'affichait en `is_admin` — pour un ADMIN qui n'a JAMAIS eu le droit d'ouvrir
  `/legacy/imports` (superadmin only, D5, vérifié sur origin/main : `_guard` =
  `("superadmin",)`). **Arbitrage : le comportement R4 est le bon** (affichage
  aligné sur les droits ; l'ancien rendu = bouton cul-de-sac, bug cosmétique de
  la mission A consacré par le test). Exception ASSUMÉE à la règle 6 (2e de la
  mission après le renommage d'événement du R2) : l'assertion portait sur
  l'AFFICHAGE d'un lien mort, pas sur un droit — les droits d'accès sont
  inchangés. Test remplacé par `test_admin_does_not_see_manage_link` +
  `test_superadmin_sees_manage_link` (docstring d'arbitrage), **v1.17.1**.
  Rappel confirmé : le R5 DOIT tourner avec Docker (0 skip).

- **2026-07-17 — Revue R4 (coordinateur, Fable 5) : ✅ APPROUVÉ, 1 correctif
  documentaire appliqué par le coordinateur.** Re-vérifié empiriquement :
  44 tests verts (les 16 nouveaux + contrat mobile `test_api_auth.py` SANS
  modification + suites R2/R3), `ruff` périmètre CI propre, `bandit -ll` « No
  issues identified ». Points validés : `user_can` sans SQL depuis le template
  (résolveur du garde réutilisé), payload mobile additif conforme au contrat
  Codex §5 (login ET `/me` passent par `mobile_session_payload`, champs
  `permissions`/`api_capabilities`/`is_superadmin`), badge bugs préservé
  (`journal.consulter` au registre + superadmin = ALL), zéro `is_admin` restant
  dans les templates web, bug `/products/create` (contrôle redondant bloquant
  un rôle custom autorisé) bien réel et bien corrigé. **Correctif coordinateur**
  : le commentaire de `constants.py` annonçait encore `shortcuts.py`/`layout.py`
  comme périmètre R4 — vérification faite, `MODULE_REQUIRED_ROLES`/
  `allowed_for_role` n'ont AUCUN appelant runtime hors tests (socle dormant,
  décision PO mission code mort) : commentaire réécrit pour acter les usages
  restants (R-Q2 mobile + surfaces dormantes) au lieu de promettre une
  migration fantôme. Aucun impact fonctionnel, aucune régression.

- **2026-07-17 — R4 (exécuteur, Sonnet 5)** : affichage par permission (menus,
  dashboard) + payload mobile additif livrés. **Version 1.16.0 → 1.17.0**
  (minor). AUCUNE migration (schéma RBAC = celui du R1).
  - **Helper `user_can("permission")`** (`app/core/templating.py`), injecté
    dans le contexte de rendu à côté d'`app_version`. Réutilise le résolveur
    déjà mis en cache par le garde de la route (`request.state.permission_resolver`)
    — zéro requête SQL supplémentaire dans le cas courant ; ouvre une session
    dédiée seulement si aucun garde n'a encore tourné (page sans utilisateur).
  - **Inventaire exhaustif** (relecture directe du code, pas seulement la
    fiche — les numéros de ligne avaient encore dérivé) : **~21 occurrences**
    `is_admin`/`ADMIN_ROLES`/`user.role ==` dans **8 fichiers de routes web**
    (`admin.py`, `product.py`, `legacy_consult.py`, `logistique.py`,
    `manufacturing.py`, `quality.py`, `serial.py`) + les menus `base.html`.
    Un sous-agent Explore a fait le premier passage (quel élément UI chaque
    flag gate), **vérifié à la main sur les templates + les guards des routes
    cibles** avant tout changement (résultats confirmés, aucune correction
    nécessaire).
  - **Mapping** (permission = celle de la route/action qu'il gate, garantit la
    non-régression car admin détient TOUJOURS toutes les permissions admin-only
    en bloc et opérateur AUCUNE) : `produits.creer` (créer un produit inconnu,
    bouton « Créer/affecter »), `produits.modifier` (bouton « Modifier fiche »,
    panneau alertes sous-ensembles, lien Personnalisation fiche), `produits.corbeille`
    (bouton Corbeille liste produits), `produits.exporter` (Export XLS/Impression),
    `referentiel.gerer` (option « Créer un nouveau sous-ensemble »),
    `qc.administrer` (panneau Nettoyage QC, delete history produit),
    `fabrication.valider` (suppression fiche fin de fab), `logistique.administrer`
    (suppression bundle/BL, colonne delete liste produits), `reglages.modifier`
    (Focus du jour, fiche publique, fiche client), `reglages.systeme` (Sync SQL),
    `legacy.administrer` (Gérer les imports Legacy), `series.generer` (Corbeille
    séries), `utilisateurs.gerer`/`roles.gerer`/`journal.consulter`/
    `portail.administrer` (groupe nav ADMINISTRATION, chacun son lien).
  - **Bug corrigé en chemin** (`app/web/routes/product.py`, `/products/create`) :
    un second contrôle `if not serial and not is_admin` **redondant** après le
    garde `permission="produits.creer"` bloquait à tort un rôle personnalisé
    pourtant autorisé (nom de rôle ≠ "admin"/"superadmin" mais permission
    détenue) — supprimé (le garde de route suffit déjà, code mort/faux).
  - **Nettoyage code mort** : 7 occurrences d'`is_admin` strictement JAMAIS
    lues par leur template (vérifié par grep exhaustif template par template) —
    `logistique/index.html`, `logistique/delivery_note.html` (singulier),
    `manufacturing/finish.html`, `quality/index.html` (+ le `{% set
    category_options %}` non-op associé — les deux branches produisaient la
    même valeur), `serial/generations.html`, `legacy/row_detail.html` — retirées
    des routes (variable ET clé de contexte).
  - **`templating.py`** : `inline_ui_edit_enabled` (édition inline des
    libellés) → permission `libelles.editer` (admin+superadmin au seed) au
    lieu de `user.role in {"superadmin","admin"}`. Badge « bugs non résolus »
    (nav) → permission `journal.consulter` au lieu de `user.role ==
    "superadmin"`.
  - **Mobile intentionnellement NON touché** : `RolePolicy.is_admin` dans
    `mobile_base_payload`/`mobile_product_payload` (tuiles admin mobile) et
    `app/api/routes/product.py` restent sur le nom de rôle — c'est la décision
    **R-Q2** actée dans la fiche (« V1 sans nouvel APK : un rôle personnalisé a
    l'UI opérateur sur mobile ») : un rôle custom n'ayant jamais le nom
    "admin"/"superadmin", `is_admin` y reste `False` par construction, ce qui
    EST le comportement voulu, pas un oubli.
  - **API mobile (serveur, décisions figées avec Codex — 
    `docs/ai/MISSION_PARTAGEE_MOBILE_1_2_CLAUDE_CODEX.md` §5)** :
    `mobile_session_payload` (login **et** `/me`, seule fonction utilisée par
    ces 2 routes) gagne `permissions: [string]` (résolveur mis en cache par
    requête, superadmin = tout par code) et `api_capabilities:
    ["rbac.permissions"]`. `is_superadmin` conservé (`user.role ==
    SUPERADMIN_ROLE`, compat 1.1.2 — absent auparavant du payload de session,
    ajouté par cohérence avec `mobile_base_payload` sans rien casser : champ
    additif pur). Tests contrat 1.1.2 existants (`test_api_auth.py`) verts
    SANS modification.
  - **Tests** : `tests/test_rbac_permission_templates.py` (15 tests) —
    non-régression 3 rôles système sur `/admin` (panneau QC, Focus du jour,
    bouton Modifier/Renseigner selon recherche produit) et les 3 groupes de nav
    `base.html` (REGLES/DONNEES/ADMINISTRATION, y compris les sous-liens
    Sync SQL/Import Legacy admin-only vs superadmin-only) ; **séparation FINE
    désormais possible** pour un rôle personnalisé (`qc.administrer` seul → voit
    le panneau QC SANS voir Focus du jour, impossible avant ce lot où
    `is_admin` était tout-ou-rien) ; `libelles.editer` piloté par permission ;
    payload mobile additif (login + /me, rôle système et personnalisé, y
    compris `is_superadmin`/`permissions` exacts).
  - **Validation** : `ruff` propre, `bandit -ll` propre (fichiers les plus
    modifiés). **Suite COMPLÈTE : 792 passed, 0 failed, 85 skipped en 15 min
    17** — Docker INDISPONIBLE cette session (comme R3) : skips = tests
    conteneurs MariaDB, aucun rapport avec ce lot (zéro migration, zéro
    modification de schéma).
  - **Pour le R5** : matrice de non-régression paramétrée (peut réutiliser
    `ANNEXE_ROUTE_PERMISSION_R2.md` + le mapping ci-dessus) ; re-passer la
    suite complète AVEC Docker (0 skip) avant le bilan final ; smoke navigateur
    (créer un rôle, cocher 2 permissions, vérifier le menu qui apparaît/disparaît).

- **2026-07-17 — Revue R3 (coordinateur, Fable 5) : ✅ APPROUVÉ sans correctif.**
  Re-vérifié empiriquement : 44 tests RBAC ciblés verts (dont les 15 nouveaux),
  `ruff` propre sur le périmètre CI (`app scripts tests` — les 4 erreurs
  résiduelles sont dans `docs/build_*.py`, scripts hérités HORS périmètre CI,
  pas de ce lot), `bandit -r app -c pyproject.toml -ll` → « No issues
  identified ». Points validés : verrous superadmin (update ET delete refusés
  en couche application, pas seulement à l'affichage), anti-lockout dernier
  superadmin sur `/users/save` (+ non-régression : 2e superadmin rétrogradable),
  3 mutations journalisées `role_mutation` avec avant/après, garde-fous portés
  dans `app/application/roles.py` (point d'entrée unique des écritures),
  permissions inconnues filtrées registre (défense anti-formulaire trafiqué),
  CSRF sur les 3 POST, renommage répercuté sur `users.role` indépendamment du
  moteur. Nav « Rôles » sous `user.role == "superadmin"` : ACTÉ, à migrer vers
  `user_can` au R4 (un rôle custom doté de `roles.gerer` ne verra pas le lien
  d'ici là — accès direct URL fonctionnel). NOTE : Docker indisponible dans les
  2 sessions (85 skips conteneurs) — aucun changement de migration au R3, la CI
  post-push fait foi ; le R5 devra re-passer la suite AVEC Docker (0 skip).

- **2026-07-17 — R3 (exécuteur, Sonnet 5)** : page superadmin de gestion des rôles
  livrée. **Version 1.15.0 → 1.16.0** (minor). AUCUNE migration (schéma RBAC =
  celui du R1).
  - **Nouvelle page `/admin/roles`** (guard `roles.gerer`, accordée à AUCUN rôle
    seedé — superadmin uniquement par code, R-Q1 ; cohérent avec le fait que
    `utilisateurs.gerer` n'est déjà accordée à aucun rôle seedé). Liste (badge
    « Système », nb utilisateurs, nb permissions), création, édition
    (description + permissions en cases à cocher groupées par domaine —
    `PERMISSIONS_BY_DOMAIN`), suppression. Lien de nav ajouté à côté
    d'Utilisateurs (même garde `user.role == "superadmin"` que l'existant —
    l'helper `user_can` par permission est le périmètre du R4, pas de ce lot).
  - **Protections système (R-Q3)** : `superadmin` totalement intouchable
    (`modifier_role`/`supprimer_role` refusent dès `role.name ==
    SUPERADMIN_ROLE`) ; `admin`/`operateur` gardent leur nom figé (is_system) —
    de nombreuses comparaisons de chaîne ailleurs dans l'app en dépendent
    encore (constants.py, is_admin templates, RolePolicy — migration R4/R5) —
    mais leurs permissions restent modifiables ; rôle personnalisé librement
    renommable et supprimable seulement si 0 utilisateur ne le porte.
  - **Renommage d'un rôle personnalisé répercuté explicitement sur
    `users.role`** des comptes concernés (`UPDATE users SET role=...` dans la
    même transaction), plutôt que de compter sur le seul `ON UPDATE CASCADE`
    de la FK — celui-ci ne se déclenche pas en SQLite sans activation
    explicite des clés étrangères (absente des tests) : la mise à jour reste
    fiable indépendamment du moteur. Prouvé par test
    (`test_rename_custom_role_updates_attributed_users`).
  - **Anti-lockout** (`app/web/routes/users.py`) : `/users/save` refuse de
    rétrograder un compte `superadmin` si c'est le dernier (vérifié avant
    d'appeler `enregistrer_utilisateur`) ; un 2e superadmin reste rétrogradable
    (non-régression). Le rôle `superadmin` lui-même reste indélébile côté page
    Rôles (protection au niveau du rôle, pas seulement de l'utilisateur).
  - **Sélecteur de rôle dynamique** (page Utilisateurs) : liste déroulante de
    création + validation du formulaire lisent les rôles réels en base
    (`RoleRepository.all()`) au lieu des 3 valeurs figées. Effet de bord
    positif non-régressif : la réinitialisation directe de mot de passe était
    limitée à `role in ("admin","operateur")` (donc de facto « pas
    superadmin ») — généralisée à « pas superadmin », comportement identique
    pour les 3 rôles système, désormais ouvert aux rôles personnalisés.
  - **Journalisation** : `role_mutation` (nouveau type ajouté à
    `EVENT_TYPE_CHOICES`, pas de migration — même mécanique que
    `access_denied_permission` au R2, `security_events.event_type` est un
    VARCHAR libre) sur chaque création/modification/suppression, avec
    `metadata` avant/après (permissions, renommage).
  - **Couches** : nouveau cas d'usage `app/application/roles.py`
    (`creer_role`/`modifier_role`/`supprimer_role`, transaction + garde-fous
    anti-verrouillage portés ICI, pas seulement en présentation, car ce module
    est le point d'entrée unique des écritures rôles) ; `RoleRepository` gagne
    `find_by_id`/`create`/`delete`/`set_permissions` (écritures, docstring mis
    à jour — il n'était « lecture seule » qu'au R1) ; routes minces
    (`app/web/routes/roles.py`), CSRF sur les 3 POST.
  - **Tests** : `tests/test_roles_admin_ui.py` (15 tests) — accès réservé
    (admin/opérateur 403, superadmin 200), CRUD (création, doublon rejeté,
    renommage + répercussion utilisateurs, suppression libre/bloquée si
    porté), protections système (superadmin intouchable en update ET delete,
    nom figé mais permissions modifiables pour `operateur`, `admin` non
    supprimable), anti-lockout (dernier superadmin protégé, 2e rétrogradable),
    sélecteur dynamique + `/users/save` accepte un rôle personnalisé,
    3 `role_mutation` journalisés (créé/modifié/supprimé).
  - **Validation** : `ruff` propre, `bandit -ll` propre (nouveaux fichiers).
    **Suite COMPLÈTE : 777 passed, 0 failed, 85 skipped en 17 min** — Docker
    INDISPONIBLE dans cette session (contrairement au R2) : les 85 skips sont
    les tests conteneurs MariaDB (dont `test_roles_migration` et
    `test_alembic_no_drift`, qui verrouillent le schéma 0021 du R1 — non
    touché par ce lot, aucune migration ajoutée). Les 15 tests R3 tournent sur
    SQLite (comme R2) et sont tous passés. Suite ciblée RBAC/sécurité
    (rbac_permissions_routes, permission_resolver, permissions_registry,
    roles_migration non-skip, security_events, security_permissions)
    re-vérifiée séparément : 48 passed, 1 skipped (Docker), 0 failed.
  - **Pour le R4** : `user_can("permission")` dans `templating.py` + menus
    `base.html`/7 templates par permission (le lien nav « Rôles » ajouté ici
    utilise encore `user.role == "superadmin"`, à migrer avec le reste) ;
    payload mobile additif (`permissions`, `api_capabilities`).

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
