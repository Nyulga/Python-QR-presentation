## Mise a jour Claude Opus 4.8 - 2026-07-25 - C4bis mobile (expedition au scan) livre, revu GO et INTEGRE

- **Correctif de la regression logistique 1.2.0** (D5-B avait retire la navigation vers l'ecran
  d'expedition) : re-integration **pilotee serveur** via la capacite `scan.ship` (backend v1.32.0),
  sans reintroduire le picker Production/Logistique. Execute dans la session coordinateur sur decision PO.
- Commit `5dfae17` (parent exact `f65e2f3`, branche `claude/android-c4bis-ship`, worktree `D:/c4bis-mobile`),
  14 fichiers, +282/-20, strictement additif. Bump **1.2.1/vc105**.
- Couches pures : `SCAN_SHIP`/`supportsShip` ; `canOfferShip` (perm `logistique.expedier`, **sans**
  `batch.status_transition` car ship = POST /ship) ; `offerShip` sur `ScanRouteDecision` (exclusif de
  `offerReturnSav` cote serveur : en stock ⋁ expedie) ; `CommonShip` (tous eligibles sinon Mixed).
  Correctif de ciblage : le renderer plumbait deja les `serials` de l'ecran mais le binder les jetait ;
  threades vers `LogisticsFormAdapter.ship/shipBatch(targetSerials)`, repli legacy inchange si vide.
  Solo -> `showLogisticsActions([serial])`, lot -> `showLogisticsActions(plan.serials)` ; ecran
  d'expedition existant reutilise (`bundle/create`+`ship`), aucun nouvel endpoint, aucune migration.
- Contre-verification (WMI, `--rerun-tasks`) : matrice unit **4x366 + buildSrc 13 = 1477/0/0**
  (base 1425 + 4x13 nouveaux) ; `assembleCiProof`(R8) OK ; `lintVitalCiProof` OK ;
  `validateProductionConfiguration` **REFUSE** la release sans config prod (attendu) ; diff --check vert ;
  zero secret. Aucun keystore/mot de passe/signature cote IA.
- GO PO -> fast-forward distant `f65e2f3` -> `5dfae17`. **Tip distant mobile = `5dfae17` = 1.2.1/vc105.**
- **Reste : recette device (solo/lot/lot mixte/compat serveur sans capacite) par le PROPRIETAIRE, puis
  release signee 1.2.1 (D7-b).** L'IA ne touche jamais keystore/signature/device.
- Detail revue : `docs/ai/CODEX_MOBILE_RELAIS.md` section « Lot C4bis mobile ».

## Mise a jour Claude Fable 5 (coordinateur) - 2026-07-23 - D7-a revu GO et INTEGRE ; reste D7-b (proprietaire)

- **D7-a (preparation release 1.2.0) livre par Claude Opus 4.8 medium, revu GO et INTEGRE** : commit
  `f65e2f3` (parent `cb2a9b7`, branche `claude/android-d7-release`, worktree
  `D:/New project/worktrees/claude-d7-release`), 4 fichiers, aucun code fonctionnel touche. Bump
  chirurgical `versionCode 103 -> 104` / `versionName 1.1.2 -> 1.2.0` (gate/signature/variantes intacts),
  README aligne, `RELEASE_NOTES_1_2_0.md` + `D7_RECETTE_DEVICE_1_2_0.md` (matrice de recette device :
  9 lignes C4 §9 + parcours lot D5-C + robustesse + non-regression D6-B + rollback vers 1.1.2/vc103).
- Contre-verification coordinateur (WMI, `--rerun-tasks`) : JVM **1425/1425** (inchange par le bump),
  lint 0/4, `assembleCiProof`(R8)+`assembleIntranetRelease` verts, **`assembleRelease` REFUSE** sans
  config prod (`validateProductionConfiguration`, exit 1, 0 APK release), `aapt` = vc104/1.2.0,
  diff --check vert, zero secret. Aucun keystore/mot de passe/signature cote IA.
- GO PO -> fast-forward distant `cb2a9b7` -> `f65e2f3`. **Tip distant mobile = `f65e2f3` = 1.2.0/vc104.**
- **Reste D7-b (PROPRIETAIRE, hors session) : keystore neuf hors depot, URL prod + signature via
  production.properties/env APSYS_PROD_*, assembleRelease signe, apksigner/aapt/SHA-256, recette
  physique device (matrice D7_RECETTE_DEVICE_1_2_0.md).** L'IA ne realise jamais ce bloc. Une fois la
  recette device validee, la mission D est close.
- Detail revue : `docs/ai/CODEX_MOBILE_RELAIS.md` sections « Lot D7-a » et « Lot D7-b ».

## Mise a jour Claude Fable 5 (coordinateur) - 2026-07-23 - D5-C revu GO et INTEGRE

- **D5-C (lot universel : reactivation de la machinerie de lot dormante SANS mode Production/Logistique)
  livre par Claude Opus 4.8 high, revu GO et INTEGRE** : commit `cb2a9b7` (parent `6c69204`, branche
  `claude/android-d5-c-universal-batch`, worktree `D:/New project/worktrees/claude-d5c-batch`),
  23 fichiers additifs, MainActivity 1398 -> 1571. Couche PURE `scan/batch/` : verification
  batch/scan/check ⋁ fallback sequentiel 1.1.2 (ordre preserve, realignement client_item_id) ;
  classifieur reutilisant `ScanRoutingDecider` ; planificateur d'action commune STRICTE (tous compatibles
  sinon lot Mixte, aucune mutation implicite) ; transition tout-ou-rien `batch/status` avec reconciliation
  409 explicite (PAYLOAD_MISMATCH conserve la cle, KEY_EXPIRED l'efface) ; cle d'idempotence par intention
  (cible+serials tries) persistee en SharedPreferences (survit a la mort du process). Bascule « Mode lot »
  gated additive survivant a rotation (Bundle) + recreation de process (file non vide). `MobileApiResponseReader`
  extrait desormais `error_code` (alimente la reconciliation). Aucune mutation au decodage ; picker non reintroduit.
- Revue coordinateur : chaine 409 tracee de bout en bout dans le cablage reel (reader -> AndroidApiExceptionMapper
  -> UserFacingApiException -> BatchStatusTransitionUseCase) ; ordre `items` deterministe (scans persistant ordonne)
  coherent avec le slot ; divergence eventuelle degrade en 409, jamais double application. Nit non bloquant :
  `it.status == "error"` litteral au lieu de `MobileBatchStatus.ITEM_ERROR`.
- Contre-verification coordinateur (WMI, `--rerun-tasks`) : JVM **1425/1425** (4 x 353 dont ciProof + buildSrc
  13/13 rejoue a neuf, +41 tests), lint 0/4, `assembleCiProof` vert (R8), diff --check vert, zero secret.
- GO PO -> fast-forward distant `6c69204` -> `cb2a9b7`. **Tip distant mobile = `cb2a9b7`.**
- **Il ne reste que le lot D7 (release 1.2.0) pour clore la mission D.** Reliquat runtime : recette physique device.
- Detail revue : `docs/ai/CODEX_MOBILE_RELAIS.md` section « Lot D5-C ».

## Mise a jour Claude Fable 5 (coordinateur) - 2026-07-23 - D5-B revu GO et INTEGRE

- **D5-B (scanner universel individuel, perimetre Option A) livre par Claude Opus 4.8 high, revu GO
  et INTEGRE** : commit `6c69204` (parent `1d9954a`, branche `claude/android-d5-b-universal-scanner`,
  worktree `D:/New project/worktrees/claude-d5b-scanner`), 27 fichiers additifs, MainActivity
  1291 -> 1398. Picker Production/Logistique supprime de l'UX (route/frame/routeur/navigateur/renderer
  + 16 chaines/3 symboles/5 drawables orphelins) ; routage individuel pur `ScanRoutingDecider` (table
  C4 §9, miroir exact de `product_import_service.py::scan_status_payload`, refus par defaut) +
  `UniversalScanController` (lit GET /mobile/scan/check, aucune mutation au decodage) ; mise en stock
  CONFIRMEE avant mutation (`confirmMoveToStock`, code mort pre-D4-F1 desormais cable) ; Retour SAV via
  `ReturnSavController`/`ReturnSavUseCase` -> POST /api/mobile/batch/status (target=return_sav, D5-A hors
  facade, Idempotency-Key si annonce), propose seulement si `canOfferReturnSav` concorde. Restauration
  d'ancienne route picker persistee = null -> accueil (jamais de crash, cf. D6-B). Machinerie de lot
  CONSERVEE dormante pour D5-C. Gardes D4C/D4F3/D4G re-pointees sans affaiblissement ; D3/D4-E/D4-F* intactes.
- Contre-verification coordinateur (WMI, `--rerun-tasks`) : JVM **1261/1261** (4 x 312 dont ciProof +
  buildSrc 13/13 rejoue a neuf, +18 tests), lint 0/4, `assembleCiProof` vert (R8), diff --check vert,
  zero secret. Observation recette : `MANUFACTURING_SHEET` ouvre l'ecran fabrication sans serial pre-filtre.
- GO PO -> fast-forward distant `1d9954a` -> `6c69204`. **Tip distant mobile = `6c69204`.**
- Prochaine action : brief **D5-C** (lot universel/robustesse). Reliquat runtime : recette physique device.
- Detail revue : `docs/ai/CODEX_MOBILE_RELAIS.md` section « Lot D5-B ».

## Mise a jour Claude Fable 5 (coordinateur) - 2026-07-23 - D5-A revu GO et INTEGRE ; D6-B clos et pousse

- **D6-B CLOS et POUSSE (2026-07-22)** : revue de cloture GO (diff `03934e8` ligne a ligne,
  contre-verification WMI 1053/1053 rejouee, SHA-256 APK terrain conforme) puis GO PO ->
  `hardening/mobile-production-1.2` fast-forwardee `5f3d845` -> `03934e8` sur le distant
  (emporte D4-G `7e8bead` + fondation `a365704` + runtime `f30c2fb` + cloture `03934e8`).
- **D5-A (fondations contrat 1.2) livre par Claude Opus 4.8, revu GO et INTEGRE (2026-07-23)** :
  commit `1d9954a` (parent `03934e8`, branche `claude/android-d5-a-contract`, worktree
  `D:/New project/worktrees/claude-d5a-contract`), 12 fichiers additifs purs, MainActivity intact
  (1291 lignes). Session `permissions`/`api_capabilities`/`is_superadmin` propages ; DTO batch au
  format unique ; `error_code`/statuts/en-tetes = constantes machine ; `BatchApi` Retrofit cible
  hors facade (ApsysApi 31 endpoints preserve) avec `Idempotency-Key` optionnel omis si null ;
  `ScannerAuthorizationPolicy` pure avec refus par defaut (miroirs exacts verifies :
  `mobile_payloads.py::MOBILE_API_CAPABILITIES` et `permissions.py::SYSTEM_ROLE_DEFAULT_PERMISSIONS`).
- Contre-verification coordinateur (WMI, `--rerun-tasks`) : JVM **1189/1189** (4 x 294 + buildSrc
  13/13 rejoue a neuf), lint 0/4, `assembleCiProof` vert (R8), diff --check vert, zero secret.
- GO PO -> fast-forward distant `03934e8` -> `1d9954a`. **Tip distant mobile = `1d9954a`.**
- Prochaine action : brief **D5-B** (scanner universel individuel). Reliquat runtime inchange :
  recette physique device complete (aucun device connecte).
- Detail revue : `docs/ai/CODEX_MOBILE_RELAIS.md` (sections « Revue de cloture D6-B » et
  « Lot D5-A »).

## Mise a jour Claude Opus 4.8 - 2026-07-22 - cloture D6-B physique (correctifs Android 16), commit local

- **Etape 0 de la mission D5 executee** (`MISSION_ANDROID_D5_SCANNER_UNIVERSEL.md`) : isoler et
  livrer localement les quatre correctifs Android 16 avant D5. **D5-A non entame.**
- Branche `codex/android-d6b-physical-crash` (worktree `D:/New project/worktrees/codex-d6b-physical-crash`) ;
  nouveau HEAD **`03934e8`**, parent **`f30c2fb`**. **Aucun push** (4 commits en avance sur `origin`).
- Les quatre correctifs (etaient non committes, desormais dans un commit dedie, 5 fichiers) :
  `ApiClient.kt` (Session.close() idempotent + purge physique du ConnectionPool sur thread daemon
  dedie `ConnectionPoolCleaner` -> corrige `NetworkOnMainThreadException` a la fermeture de socket
  TLS apres login) ; `storage/OfflineScanCipher.kt` (le Keystore genere l'IV AES-GCM, relu via
  `cipher.iv`, au lieu d'un IV appelant refuse par `setRandomizedEncryptionRequired` ; SecureRandom
  retire, format inchange) ; `ApiClientTest.kt` (nouveau test JVM ConnectionPoolCleaner) ;
  `D3InfrastructureContractTest.kt` (contrat d'inspection source realigne) ; + note de cloture dans
  `mobile-android/docs/D6B_RUNTIME_MATRIX.md`.
- **Preuves rejouees reellement** (Claude Opus 4.8, build via processus detache WMI, JDK17, offline,
  Kotlin in-process) : JVM **1053/1053** (4 variantes non-production x 260 en `--rerun-tasks` +
  `buildSrc` 13/13, 0 echec/0 erreur) ; `lintDebug` 0 erreur / 4 avertissements D2 inchanges ;
  `assembleDebug` OK signe (cle debug Android, v1/v2) ; SHA-256 `app-debug.apk` =
  `3890bfc165af97d879b1cd0be9ef1df5c55704c612ce52f0e821b73328846aff` (**identique** a l'APK terrain
  valide par le PO) ; `assembleRelease` refuse (URL prod absente) ; `git diff --check` vert ;
  aucun secret dans le diff.
- **Limite honnete** : le PO confirme le parcours globalement OK sur telephone reel ; **pas de
  preuve ADB formalisee** de la lecture de la preference chiffree (round-trip prouve en JVM via
  `OfflineScanStoreTest`, pas capture sur device). Recette physique complete (camera, galerie,
  refus de permission, reseau degrade, expiration de session, TalkBack) toujours **NON EXECUTEE**.
- Prochaine action : **revue de cloture D6-B** (Codex), puis lot **D5-A** dans une session distincte.

## Mise a jour Codex - 2026-07-22 - cadrage Android D5 scanner universel

- C4 est deja livre dans `docs/api/MOBILE_API_1_2.md` (backend 1.22.0) : D5 n'est plus bloque.
- Decision PO : un seul ecran scanner, sans choix Production/Logistique avant lecture. Le serveur
  pilote `next_action`/`secondary_actions`, capacites et permissions ; le scan seul ne mute rien.
- Mission Claude : `docs/ai/missions/MISSION_ANDROID_D5_SCANNER_UNIVERSEL.md`. Ordre : cloture
  des correctifs Android 16 D6-B, D5-A, D5-B, D5-C, puis D7. Revue Codex entre chaque lot et
  aucun push sans GO PO.
- L'affectation de lot reste partielle via `/api/mobile/scan/save`. Une version tout-ou-rien
  demanderait un futur `batch.assign`; le mobile ne doit pas la simuler.

## Mise a jour Claude Sonnet 5 - 2026-07-17 - RBAC Lot R5 : matrice de non-régression + clôture mission (v1.18.0, branche feat/roles-personnalisables)

- **Mission B « rôles personnalisables », Lot R5 — DERNIER LOT**. `tests/test_rbac_non_regression_matrix.py` (101 tests) : matrice paramétrée (31 gardes distinctes de `ANNEXE_ROUTE_PERMISSION_R2.md` × 3 rôles système = 93 cas, verdict `403` vs `!= 403` comparé au tier d'origine) + cas dynamique `/products/create` + consigne D5 (`produits.importer`/`legacy.administrer`) + rôle personnalisé de bout en bout **via les vraies routes HTTP** (`/admin/roles/save` → `/users/save` → login web+mobile) + anti-lockout rejoué + `access_denied_permission` journalisé et visible.
- **Docker requis pour ce lot** (consigne PO explicite, contrairement aux sessions R3/R4) : Docker Desktop pas lancé en début de session, démarré manuellement (`D:\DockerDesktop\Docker Desktop.exe`, ~2 tentatives). Conteneurs persistants du PO (`apsys-qr-app`/`apsys-qr-db`/`apsys-qr-backup`) déjà présents au redémarrage du daemon — **non touchés**.
- `docs/PROD_CHECKLIST.md` : note migration 0021 ajoutée (rebuild toutes images avant `migrate upgrade`, même piège que `openpyxl` mission A).
- **Validation — Definition of Done de la mission tenue** : **suite COMPLÈTE AVEC DOCKER DÉMARRÉ : 979 passed / 0 failed / 0 SKIPPED en 35 min 54** (tous les tests conteneurs MariaDB inclus — migration 0021 + non-dérive schéma revérifiées). `ruff` propre. Testcontainers nettoyés par Ryuk après coup. Bump **1.17.1 → 1.18.0**.
- **Mission RBAC (R0-R5) prête pour la PR finale** `feat/roles-personnalisables` → `main` après revue coordinateur du R5.

## Mise a jour Claude Sonnet 5 - 2026-07-17 - RBAC Lot R4 : affichage par permission + payload mobile additif (v1.17.0, branche feat/roles-personnalisables)

- **Mission B « rôles personnalisables », Lot R4** (worktree `D:/feat-roles`). Helper `user_can("permission")` dans `templating.py` (contexte de rendu, cache 1×/requête via le résolveur déjà posé sur `request.state`) + migration de ~21 flags `is_admin`/`user.role ==` (8 fichiers de routes web + `base.html`) vers des permissions explicites. **AUCUNE migration** (schéma RBAC = R1).
- **Mapping route→permission par ce qu'il gate réellement** (vérifié sur le code, pas la fiche dont les numéros de ligne avaient re-dérivé) : `produits.creer`/`produits.modifier`/`produits.corbeille`/`produits.exporter`/`referentiel.gerer`/`qc.administrer`/`fabrication.valider`/`logistique.administrer`/`reglages.modifier`/`reglages.systeme`/`legacy.administrer`/`series.generer`/`utilisateurs.gerer`/`roles.gerer`/`journal.consulter`/`portail.administrer`. Non-régression garantie : admin détient TOUJOURS le bloc de permissions admin-only, opérateur AUCUNE.
- **Bug corrigé en chemin** : `product.py` `/products/create` avait un second contrôle `is_admin` redondant APRÈS le garde `permission="produits.creer"` — bloquait à tort un rôle personnalisé pourtant autorisé (nom ≠ admin/superadmin mais permission détenue). Supprimé (code mort, le garde suffit).
- **7 flags `is_admin` strictement morts** (jamais lus par leur template, vérifié template par template) supprimés : `logistique/index.html`, `logistique/delivery_note.html`, `manufacturing/finish.html`, `quality/index.html` (+ `category_options` non-op), `serial/generations.html`, `legacy/row_detail.html`.
- **`templating.py`** : édition inline libellés → `libelles.editer` (au lieu de `user.role in {superadmin,admin}`) ; badge bugs nav → `journal.consulter` (au lieu de `user.role == "superadmin"`).
- **Mobile intentionnellement NON touché** : `RolePolicy.is_admin` (tuiles admin mobile, `mobile_base_payload`/`api/routes/product.py`) reste sur le nom de rôle — c'est la décision **R-Q2** (rôle custom = UI opérateur mobile en V1), pas un oubli.
- **API mobile (Codex, `MISSION_PARTAGEE_MOBILE_1_2_CLAUDE_CODEX.md` §5)** : `mobile_session_payload` (login+/me) gagne `permissions: [string]` + `api_capabilities: ["rbac.permissions"]` (additifs) ; `is_superadmin` ajouté par cohérence (absent avant, additif pur, compat 1.1.2). Tests contrat existants inchangés.
- **Tests** : `tests/test_rbac_permission_templates.py` (15) — non-régression 3 rôles système (dashboard + nav), séparation FINE nouvellement possible pour un rôle custom (ex. `qc.administrer` seul), payload mobile additif.
- **Validation** : `ruff`+`bandit -ll` propres. **Suite COMPLÈTE : 792 passed / 0 failed / 85 skipped (15 min, Docker indispo cette session comme R3 — aucun rapport, zéro migration)**. Bump **1.16.0 → 1.17.0**.
- **Pour le R5** : matrice de non-régression (réutiliser `ANNEXE_ROUTE_PERMISSION_R2.md` + le mapping ci-dessus) ; repasser la suite AVEC Docker (0 skip) avant bilan final.

## Mise a jour Claude Sonnet 5 - 2026-07-17 - RBAC Lot R3 : page superadmin de gestion des rôles (v1.16.0, branche feat/roles-personnalisables)

- **Mission B « rôles personnalisables », Lot R3** (worktree `D:/feat-roles`). Nouvelle page `/admin/roles` (guard `roles.gerer`, accordée à AUCUN rôle seedé — superadmin uniquement par code, R-Q1). **AUCUNE migration** (schéma RBAC = R1).
- **CRUD rôles** : liste (badge « Système », nb utilisateurs, nb permissions), création, édition (description + permissions en cases à cocher groupées par domaine, `PERMISSIONS_BY_DOMAIN`), suppression. Nouveau cas d'usage `app/application/roles.py` (`creer_role`/`modifier_role`/`supprimer_role`) ; `RoleRepository` gagne des méthodes d'écriture (`find_by_id`/`create`/`delete`/`set_permissions`).
- **Protections système (R-Q3)** : `superadmin` totalement intouchable (refusé dès `role.name == SUPERADMIN_ROLE`, avant toute écriture) ; `admin`/`operateur` (`is_system`) gardent leur nom figé — beaucoup de comparaisons de chaîne ailleurs (constants.py, `is_admin` templates, `RolePolicy`) en dépendent encore, migration R4/R5 — mais permissions modifiables ; rôle personnalisé librement renommable, suppression bloquée si porté par ≥1 utilisateur.
- **Renommage d'un rôle personnalisé** répercute explicitement `users.role` des porteurs (`UPDATE users` dans la même transaction) plutôt que de compter sur le seul `ON UPDATE CASCADE` de la FK, qui ne se déclenche pas en SQLite sans activation explicite des clés étrangères (les tests n'en dépendent pas) : comportement identique SQLite/MariaDB.
- **Anti-lockout** (`app/web/routes/users.py`) : `/users/save` refuse de rétrograder le DERNIER compte `superadmin` (vérifié avant `enregistrer_utilisateur`) ; un 2e superadmin reste rétrogradable (non-régression).
- **Sélecteur de rôle dynamique** page Utilisateurs : liste + validation lisent `RoleRepository.all()` au lieu des 3 valeurs figées. Effet de bord positif non-régressif : réinitialisation directe de mot de passe généralisée de `role in ("admin","operateur")` à « pas superadmin » (identique pour les 3 rôles système, ouvre aux rôles personnalisés).
- **Journalisation** : nouveau type `role_mutation` (ajouté à `EVENT_TYPE_CHOICES`, pas de migration — `security_events.event_type` est un VARCHAR libre, même mécanique que `access_denied_permission` au R2) sur chaque création/modification/suppression, `metadata` avant/après.
- **Tests** : `tests/test_roles_admin_ui.py` (15) — accès réservé, CRUD complet, protections système (superadmin intouchable update+delete, nom figé mais permissions modifiables pour les rôles historiques), suppression bloquée si porté, anti-lockout (dernier vs 2e superadmin), sélecteur dynamique, 3 `role_mutation` journalisés.
- **Validation** : `ruff` + `bandit -ll` propres. **Suite COMPLÈTE : 777 passed / 0 failed / 85 skipped (17 min)** — Docker INDISPONIBLE cette session (contrairement au R2) : les skips sont les tests conteneurs MariaDB (dont `test_roles_migration`/`test_alembic_no_drift`, schéma R1 non touché par ce lot). Suite ciblée RBAC/sécurité re-vérifiée séparément : 48 passed/1 skipped/0 failed. Bump **1.15.0 → 1.16.0**.
- **Pour le R4** : `user_can("permission")` dans `templating.py` + menus (le lien nav « Rôles » ajouté ici utilise encore `user.role == "superadmin"`, à migrer avec le reste) ; payload mobile additif.

## Mise a jour Claude Opus 4.8 - 2026-07-17 - RBAC Lot R2 : bascule guards → permissions (v1.15.0, branche feat/roles-personnalisables)

- **Mission B « rôles personnalisables », Lot R2** (worktree `D:/feat-roles`). Les guards ne comparent plus des tuples de rôles mais des **permissions** métier. **Iso-comportement des 3 rôles système** (critère de revue). **AUCUNE migration** (schéma RBAC = R1). Table complète route→permission : `docs/ai/missions/ANNEXE_ROUTE_PERMISSION_R2.md`.
- **Guards** (`app/core/auth.py`, `app/web/routes/access_control.py`) : `require_web_user`/`require_api_user` prennent `permission="…"` (keyword-only). Résolveur construit **1×/requête** (`get_permission_resolver`, cache `request.state`), superadmin court-circuité. Refus → `access_denied_permission`. `require_mobile_role` **supprimé** (subsumé par `require_api_user(permission=…)`). Helper `role_has_permission(db, role, perm)` pour les rares points hors requête.
- **28 fichiers de routes** basculés (web+API). Non-régression garantie au **tier** : SCAN→une des 6 perms opérateur, ADMIN→une des 14 admin, superadmin→une des 7 superadmin-only. Cas dynamiques : `/products/create` (`scan.utiliser`/`produits.creer`) ; préférences perso mobile (layout, mot de passe) = authentifié seul.
- **Fix critique login mobile** (`api/auth.py`) : `mobile.acces` (au lieu des 3 rôles en dur). **D5** : import catalogue → `produits.importer`, admin Legacy → `legacy.administrer` (aucun rôle seedé).
- **Hors-guards** : `SerialGenerationRepository.find_for_export` (booléen `can_export_any` résolu de `series.generer` par l'appelant — plus de tuple en domaine) ; `enregistrer_controles_mobile` renommage → `produits.modifier`.
- **`ADMIN_ROLES`/`SCAN_ROLES`** retirées de TOUS les guards ; conservées+documentées (`constants.py`) pour l'affichage/menus (**R4** : `is_admin` contexte, `RolePolicy.is_admin`, `shortcuts`, `layout`, `templating.inline_ui_edit_enabled`) et la validation du rôle à la création d'utilisateur (**R3** : `users.py`).
- **Tests** : `test_rbac_permissions_routes.py` (rôle custom web/API, login mobile avec/sans `mobile.acces`, `access_denied_permission` journalisé, non-régression 3 rôles système). Seed des rôles système dans les bases de test via **listener `after_create`** partagé (conftest, source unique `SYSTEM_ROLE_DEFAULT_PERMISSIONS` dans `permissions.py`) car les tests ne rejouent pas la migration. **1 seule assertion existante modifiée** (observabilité, pas un droit) : `test_security_events` `access_denied_role`→`access_denied_permission`.
- **Validation** : `ruff` propre ; **suite COMPLÈTE 847 passed / 0 failed / 0 skipped (33 min, conteneurs MariaDB inclus)**. Bump **1.14.0 → 1.15.0**.
- **⚠️ Point coordinateur** : `/mobile/csv/import` (hors D5) mappé `scan.utiliser` (non-régressif) ; le durcir en `produits.importer` = régression volontaire admin/opérateur, à acter.

## Mise a jour Claude Opus 4.8 - 2026-07-17 - RBAC Lot R1 : rôles = données (v1.14.0, branche feat/roles-personnalisables)

- **Mission B « rôles personnalisables », Lot R1** (worktree `D:/feat-roles`, JAMAIS sur main). Socle RBAC, **iso-comportement** (aucun guard basculé — c'est le Lot R2). Fiche : `docs/ai/missions/MISSION_ROLES_PERSONNALISABLES.md` ; suivi : `docs/ai/missions/STATUS_ROLES_PERSONNALISABLES.md`.
- **Nouveau `app/domain/permissions.py`** : registre canonique de **26 permissions** métier (capacités, pas des routes) groupées par domaine + libellés FR. `ALL_PERMISSIONS`, `is_known_permission` (clé inconnue = refus, jamais d'accès par défaut).
- **Modèles** (`app/domain/models.py`) : `Role` (name unique, `is_system`) + `RolePermission` (`UNIQUE(role_id, permission)`, FK CASCADE). `users.role` : **Enum → `VARCHAR(50)` + FK `roles.name` `ON UPDATE CASCADE`** (on garde le NOM en clair pour la lisibilité des logs `user_role`).
- **Migration `0021`** (chaîne principale, `Revises: 0020`) : 2 tables + conversion `users.role` + FK + **seed des 3 rôles système iso-existant** : `superadmin` = 0 ligne (tout par code, anti-verrouillage), `operateur` = 6 permissions (ex-`SCAN_ROLES`), `admin` = 6 + 14 (ex-`ADMIN_ROLES`). Downgrade réversible. Cartographie tier→permission établie par **grep réel des guards** (web+API), pas la seule fiche. Piège corrigé : ne pas passer `func.now()` en bind (sérialisé en `'now()'` littéral, rejeté MariaDB) → laisser le server_default.
- **`PermissionResolver`** (`app/domain/services/permission_resolver.py`) + **`RoleRepository.permission_map()`** (1 requête) : instantané immuable construit 1×/requête = « cache par requête », aucun SQL par check, `superadmin` court-circuité. R2 branchera les 3 guards dessus + fix `auth.py:57` (`mobile.acces`).
- **`roles`/`role_permissions`** ajoutées à `REQUIRED_MAIN_TABLES` (27). Fixture `tests/conftest_mariadb.py` sème les 3 rôles système après `create_all` (la FK `users.role` l'exige — pas une modif d'assertion).
- **Tests** : registre + resolver (purs + intégration SQLite) verts ; **`test_roles_migration.py` (MariaDB réelle) + `test_alembic_no_drift.py` verts** (modèle↔migration sans dérive) ; 60 tests MariaDB (fixture) verts. **`ruff` propre**. Bump **1.13.0 → 1.14.0** (pyproject + `app/__init__.py` + CHANGELOG). Suite SQLite complète : validation finale en cours.

## Mise a jour Claude Sonnet 5 - 2026-07-11 - Fix seed : reference de demo par sous-ensemble (v1.6.3)
- Bug signale par le PO (repere en marge d'une recette Docker locale de la mission portail client, SANS lien avec elle) : `scripts/seed_initial_reference_data.py` (`migrate seed-reference-data`) creait familles + sous-ensembles mais **aucune** reference (`product_references`, 3e niveau catalogue, modele `Reference`) -> sur une base fraiche migree+seedee, `/products/create` bloquait des la selection d'un sous-ensemble sur "Aucune reference disponible : un administrateur doit d'abord en creer une." (regle metier "reference obligatoire", `app/web/routes/admin.py` + `app/api/routes/product.py`, deja en prod depuis la campagne references).
- Fix minimal, meme fichier : nouvelle constante `_REFERENCES` (code+designation par sous-ensemble) + boucle dediee dans `seed_reference_data()`, meme idempotence check-then-insert par `code` unique (n'ecrase JAMAIS une reference deja editee par un admin). Categories trackees dans un dict `categories_by_name` pendant la boucle sous-ensembles existante (flush ajoute pour obtenir l'id) pour rattacher chaque reference sans requete supplementaire.
- **Decision deliberee** : reference de demo seulement sur les 6 sous-ensembles REELS (Tete T4 -> code `TPN52` repris tel quel de l'exemple du docstring du modele `Reference`, Rallonge T4, Embase T4, Tete Muza, Caisson Muza, Muza Touch). **Volontairement EXCLUS** : "Numero de serie non affecte" et "Article non creer" — 2 sous-ensembles sentinelles deja exemptes de la regle "reference obligatoire" cote code (`app.domain.constants.UNASSIGNED_PRODUCT` / `is_missing_article_choice()`, verifie en lisant `admin.py`/`api/routes/product.py` : ces 2 cas sortent AVANT d'atteindre le controle de reference) -> leur poser une reference serait un mort-ne sans effet, juste du bruit dans le referentiel admin.
- Tests : `tests/test_seed_reference_data.py` etendu (MariaDB testcontainers) — `references_created == 6` au 1er passage puis `0` au 2e (idempotence prouvee), rattachement famille verifie (TPN52 -> "Technopar 4" via jointure SQL), absence explicite de reference sur les 2 sentinelles. `_clear()` du test etendu pour purger aussi `product_references` (FK enfant) entre passages.
- **Validation reelle complete** (Docker disponible dans cette session) : test dedie **1 passed** (~2min20, conteneur MariaDB inclus) + **suite complete du depot AVANT rebase sur origin/main : 562 passed, 30 skipped, 0 failed en 14min31** (aucune regression, y compris les tests `test_reference_repository.py`/`test_reference_catalog_service.py` qui utilisent leur propre fixture SQLite isolee et ne sont pas affectes par ce script). ruff propre sur les fichiers touches.
- Aucune migration (donnee pure ; table `product_references` deja en place depuis la campagne references, migration 0005).
- **Rebase sur origin/main** : branche demarree sur `main`@`d8fa7e2` (v1.0.2), mais origin/main a avance pendant la session (fusion PR#41 mission portail client + PR#42 fix lien mort bundle, v1.6.2) AVANT que ce fix soit committe. Fichier de seed lui-meme SANS AUCUN conflit (`git diff HEAD origin/main -- scripts/seed_initial_reference_data.py` vide) — seuls version/CHANGELOG/PROJECT_MEMORY en conflit, resolus via `git stash` + `git merge --ff-only origin/main` + `git stash pop` (meme methode que le lot precedent ci-dessous). Version rebasee 1.0.2->1.0.3 en **1.6.2->1.6.3**.
- **Reste au PO** : relancer `docker compose run --rm migrate seed-reference-data` sur toute base deja seedee sans reference si utile hors recette locale (idempotent, sans risque — ne touche pas les references deja creees manuellement). Suite complete a rejouer apres rebase avant merge definitif dans main.

## Mise a jour Claude Sonnet 5 - 2026-07-11 - Fix lien mort produits membres sur fiche bundle publique (Python 1.6.2)

Bug signale (pas une mission a lots) : sur la fiche bundle publique (`app/templates/public/bundle.html`), le numero de serie de chaque produit membre pointait vers l'ancienne route heritee `/product?sn=...`, fermee en 410 Gone depuis le cutover anti-enumeration LOT 4 (`app/public_main.py::product_show_legacy_gone`). Bug **preexistant** au depot, deja signale hors-perimetre au Lot 4 de la mission portail client (cf. entree ci-dessous : « SIGNALEMENT PO (hors perimetre) : ... liens morts en prod publique, a traiter dans une autre mission »). Chaque clic sur un membre de bundle depuis la fiche publique atterrissait sur une erreur.

**Cause racine** : `_sync_public_bundles` (`app/domain/mirror_sync.py`) ne publiait jamais le `public_token` du produit membre dans le payload JSON du miroir (seul le `public_token` du BUNDLE lui-meme etait publie) — le gabarit n'avait donc aucun moyen de construire un lien `/p/{token}` conforme au LOT 4.

**Correctif (2 fichiers back+front, zero migration — colonne JSON existante)** :
- `_lookup_bundle_products` : ajout de `p.public_token` au SELECT (colonne deja presente sur `Serial_Number`, deja utilisee par `_sync_public_product_sheets`) ;
- `_sync_public_bundles` : le `public_token` du membre est desormais attache **systematiquement** a chaque item du payload, en dehors de la liste blanche `bundle_fields` (meme traitement que `product_serial`, deja force-inclus) — precedent direct : `reference_code`/`reference_designation` sont deja toujours exposes de la meme facon dans `_sync_public_product_sheets` ;
- `bundle.html` : le lien route vers `/p/{{ item.public_token }}` si le jeton est present et **hors vue portail** (`not portal_view`), sinon repli en texte simple — plus jamais de lien mort, backfill ou non.
- Analyse de risque : exposer le jeton du membre n'ajoute aucune donnee — chaque produit porte deja sa propre etiquette QR individuelle (`/p/{token}`), physiquement accessible a quiconque detient le bundle ; le lien restaure simplement l'UX d'origine (la classe CSS `serial-link` existait deja avant le cutover).

**⚠️ Conflit reel rencontre au merge (pas juste un numero de version)** : cette branche a ete demarree sur `main`@`d8fa7e2`, avant la fusion de la mission portail client (PR #41, `feature/client-portal-access` → `main`@`f660f42`, v1.6.1). Cette mission a **modifie le meme bloc de 5 lignes** de `bundle.html` pour y ajouter son propre garde `portal_view` (jamais de lien cote portail, spec §8 — cf. Lot 3/4 ci-dessous). **Reconciliation appliquee** (pas un simple choix d'un cote) : `{% if field_key == "product_serial" and not portal_view and item.public_token %}` — le portail garde sa regle « jamais de lien » inchangee (`elif field_key == "product_serial"` → `<strong>{{ value }}</strong>`), et la fiche publique anonyme (`portal_view` absent → falsy) recupere le lien `/p/{token}` corrige. Rebase fait via `git stash` + `git merge --ff-only origin/main` + `git stash pop` (pas de commit local avant le fetch, donc pas de vrai rebase de commits necessaire). Version rebasee 1.0.2→1.0.3 en 1.6.1→**1.6.2** (le module avait divergement numerote pendant les deux branches paralleles).

**Tests** : `test_run_syncs_bundle` (MariaDB/testcontainers) etendu pour verrouiller la propagation du jeton membre dans `payload_json` — verifie PASS reel (conteneur MariaDB demarre, pas seulement skip). 2 nouveaux tests HTTP dans `tests/test_public_app_cutover.py` (monkeypatch `read_public_bundle_by_token`, sans base miroir) : lien `/p/{token}` present quand jeton dispo, repli texte + absence totale de `/product?sn=` sinon ; re-verifies ensemble avec les tests portail (`test_fiche_bundle_liens_coupes_et_colonne_piegee_absente`, `test_sanitize_public_bundle_expurge_items_et_colonnes`) qui restent verts inchanges. Suite complete (594 passed) verifiee AVANT le rebase sur la fusion portail ; **re-verification complete APRES rebase : 743 passed, 0 failed, exit 0 (20 min 35)** — coherent avec les 741 passed du Lot « durcissement » (v1.6.1) + mes 2 tests ajoutes. `ruff check app tests scripts` : clean.

**Version** : Python 1.6.1 → **1.6.2** (pyproject.toml + app/__init__.py + CHANGELOG.md). Aucune migration (JSON existant, colonne `public_token` deja posee au LOT 4). **Reste au PO** : deployer (git pull + build + resynchroniser le miroir depuis les reglages superadmin pour que les bundles existants recuperent le jeton de leurs membres — sinon repli texte simple jusqu'a la prochaine synchro, sans casse) ; ce lot inclut de fait le deploiement de la mission portail client (PR #41) puisque merge dans le meme mouvement.

## Mise a jour Claude Fable 5 - 2026-07-11 - Portail client : durcissement post-revue multi-agents (v1.6.1)

- **Suite au Lot 6 (mission « espace client » déjà TERMINÉE, 6/6 lots), consigne PO « fait tout ce que tu peux »** : gouvernance de la mission (§7 de la fiche) exige une « consigne PO » explicite pour tout push/PR/merge — une consigne générique ne suffisant pas à satisfaire cette barre spécifique, j'ai interprété l'instruction comme un mandat pour pousser aussi loin que possible SANS merge/push/déploiement, et l'ai employée à faire un scan de secrets sur toute la branche puis une revue de code complète.
- **Revue multi-agents (`/code-review --effort high`)** sur tout le diff `feature/client-portal-access` vs `origin/main` (76 fichiers, 9026 insertions) : 10 agents chercheurs indépendants (5 angles correction, 3 nettoyage, altitude, conventions CLAUDE.md), vérifiés par lecture directe + 2 tests empiriques réels plutôt que des agents vérificateurs formels (convergence déjà très forte — jusqu'à 5/10 agents sur le même signalement).
- **[Critique] TOCTOU sur `PortalAssetAccessService.grant()`** — contrôle d'unicité globale et écriture en 2 transactions séparées sans verrou : deux attributions concurrentes du même n° de série à deux entreprises différentes pouvaient TOUTES DEUX réussir (violation directe du critère d'acceptation #4, jamais de fuite d'existence inter-clients). **Fix : `grant()` déplacé dans le repository, `SELECT ... FOR UPDATE` sur les lignes du numéro de série, une seule transaction.** Prouvé par un test de concurrence RÉEL — pas juste analytique — (`test_grant_concurrence_reelle_un_seul_gagnant`, 8 threads `threading.Barrier` contre MariaDB réel via testcontainers) : exactement 1 gagnant, 7 conflits, 0 exception inattendue.
- **[Sécurité] `revoke()` ne vérifiait pas que le droit ciblé appartenait à l'organisation demandeuse** (le paramètre ne servait qu'à l'audit) → **fix : `organization_id` obligatoire dans la clause `WHERE`** ; test ajouté prouvant qu'un mauvais `organization_id` ne révoque RIEN (retourne `False`).
- **[Robustesse] Race condition sur l'unicité d'identifiant de compte** (`create_account` : vérif puis insert en 2 étapes) → **fix : capture `IntegrityError` → `UsernameAlreadyExistsError`** (message métier au lieu d'une 500 SQLAlchemy brute).
- **[Robustesse] `ValueError` non catché sur `organization_id`** dans 3 routes de `portal_admin.py` (parsing maison au lieu du helper `filter_int()` déjà utilisé partout ailleurs dans le dépôt) → fix : réutilisation de `filter_int()`.
- **[UX/Sécurité] Collision de mot de passe temporaire entre 2 actions admin concurrentes** — clé de session FIXE : créer un compte puis en réinitialiser un autre AVANT de recharger la page écrasait silencieusement le premier mot de passe, jamais affiché → **fix : dict en session keyé par `account_id`**, chaque mot de passe temporaire survit indépendamment jusqu'à son propre affichage (testé sur 2 créations sans rechargement intermédiaire).
- **[UX] 3 correctifs mineurs** : CTA « Accéder à l'espace client » menant à un 404 brut si le portail n'est pas configuré (état supporté) → masqué par `portal_configured` ; pied de page fiche produit portail pointait vers `/` au lieu de `/client` en `portal_view=True` (incohérence avec le même correctif déjà fait sur `bundle.html`) ; colonne admin « 1re connexion » trompeuse (affichait en réalité le statut du mot de passe temporaire) → renommée « Mot de passe ».
- **[Faux positif tranché empiriquement]** Un signalement d'un agent (sémantique `rowcount` MySQL sur `set_status()`, potentiel faux « introuvable » sur une mise à jour vers une valeur déjà identique) contredisait directement un autre agent qui l'estimait sûr. **Tranché par script empirique dédié** (conteneur MariaDB jetable, `UPDATE` vers une valeur déjà identique) : `rowcount=1` — pymysql/SQLAlchemy activent `CLIENT_FOUND_ROWS` par défaut → **infirmé, clos sans changement de code**. Leçon : ne jamais trancher un désaccord entre agents sur la seule base d'une relecture, quand un test réel de 10 lignes règle la question définitivement.
- **Suite complète : 741 passed, 0 failed, exit 0** (19 min 29). `ruff check app scripts tests` 0 ; `bandit -r app -c pyproject.toml -ll` 0 (seuls les `# nosec` préexistants de `mirror_sync.py`, hors périmètre) ; `compileall` propre. Aucune migration nécessaire (aucun changement de schéma).
- **Statut : 8/8 correctifs commités en UN SEUL commit groupé** sur `feature/client-portal-access` (v1.6.1). **PAS de push/merge/déploiement** — reste explicitement soumis à consigne PO explicite (gouvernance §7 de la fiche mission), comme pour tous les lots précédents.

## Mise a jour Claude Sonnet 5 - 2026-07-11 - Portail client Lot 6 (DERNIER LOT) : garde-fous, docs, recette Docker réelle (v1.6.0)
- **Lot 6, DERNIER lot de la mission « espace client »** (branche `feature/client-portal-access`, worktree D:/feat-client-portal). Mission **TERMINÉE, 6/6 lots livrés**. Modèle Sonnet 5 (bascule PO confirmée au Lot 5). origin/main immobile (`d8fa7e2`) pendant tout le lot.
- **⚠️ Découverte et correction d'un vrai couplage structurel** : `tests/test_portal_isolation.py` (nouveau garde-fou) a détecté que `app/portal_web/composition.py` (app PUBLIQUE) dépendait transitivement de `app.core.database` (session base PRINCIPALE) — via l'import des repos portail `app.domain.repositories.portal_*` : ce paquet a un `__init__.py` AGRÉGATEUR qui ré-exporte les ~25 repositories de la base principale, et Python l'exécute dès qu'UN SEUL sous-module est importé, même par chemin complet ciblé. **Fix : déplacement des 5 repositories portail vers `app/domain/portal_repositories/`** (paquet neuf SANS agrégateur, `git mv` + mise à jour des 3 consommateurs : `portal_admin.py`, `composition.py`, `test_portal_repositories.py`). Aucune connexion réelle n'était ouverte (SQLAlchemy paresseux) mais violation du critère d'isolation #5 de la mission. **Piège du garde-fou lui-même** : mon premier scan AST (`ast.walk`) remontait aussi les imports DIFFÉRÉS internes aux fonctions de `app/core/logging.py` (`persist_error`/`record_security_event` important `SessionLocal` en LOCAL, pattern F3 délibéré déjà documenté dans une mission antérieure) → faux positif. Corrigé : scan limité au niveau MODULE (`tree.body`, pas `ast.walk`).
- **`tests/test_portal_http_helpers.py`** (nouveau, 15 tests purs) comble un angle mort réel : AUCUN test des Lots 3-5 n'avait `settings.is_production=True` → la branche `__Host-`/`Secure=True` des cookies portail (arbitrage A1) n'avait jamais été exercée. Testée directement (Settings + Response Starlette, sans serveur).
- **Docs** : nouveau `docs/database/PORTAL_CLIENT_OPERATIONS.md` (architecture, déploiement, **scénario de validation terrain complet** copié du vécu réel de la recette, sécurité, rollback dont désactivation réversible sans downgrade). `docs/PROD_CHECKLIST.md` étendu §7bis + 7e fichier `.env.portal-migrate` dans le tableau + point §18.
- **CI** : AUCUN changement nécessaire (vérifié, pas supposé) — `ci.yml` lance `pytest -q` (auto-découverte) + `ruff check app scripts tests` + `compileall app scripts` ; `security.yml` lance `bandit -r app` (portée large). Tous mes nouveaux fichiers sont déjà dans ces portées.
- **Recette Docker Desktop RÉELLE** (pas juste testcontainers) : `docker compose -p feat-portal` (nom de projet + override `container_name`/`ports` en `!override` — le merge Compose par défaut CONCATÈNE les listes, pas remplace ; piège rencontré : port 8000 déjà pris par la stack `apsys-qr-*` d'une autre session encore active, jamais touchée) sur un fichier override dans le SCRATCHPAD (jamais dans le dépôt). 3 chaînes migrées réellement (`migrate`/`mirror-migrate`/`portal-migrate upgrade`) après provisioning manuel des bases `apsys_qr_mirror`/`apsys_qr_portal` (compte unique `apsys_qr_app` élargi — banc de recette, pas les 8 comptes prod). Superadmin via `admin-cli --password-env`.
- **Parcours complet vérifié en conditions réelles via le Browser pane** (piège outil : `computer` screenshot/click timeout systématique cette session → basculé sur `javascript_tool` submit + `get_page_text`/`read_network_requests`/curl, tout aussi rigoureux voire plus précis) : création entreprise → compte (mdp temporaire affiché UNE fois, **revérifié disparu au rechargement suivant**) → attribution produit (A10 : vérifié refusé sur série inexistante AVANT d'insérer le vrai produit test) → connexion client → changement de mdp forcé → recherche → fiche rendue **sans AUCUNE fuite de token** (grep précis sur le HTML réel, pas juste unitaire) → série inconnue → message générique → URL jamais porteuse de série (vérifié via `window.location`) → en-têtes no-store/noindex (curl) → QR `/p/{token}` fonctionnel anonyme → `/lookup`+`/?sn=` toujours 410 → aucune route `/client` dans `/openapi.json` → **journal portail intranet a fidèlement tracé les 8 événements réels** de la session (search refusé, asset_view, search OK, password_change, login, asset_granted, account_created, organization_created).
- **Piège produit de test** : `migrate seed-reference-data` crée des sous-ensembles mais AUCUNE référence produit (3e niveau catalogue) → `/products/create` bloqué sur base neuve tant qu'aucune référence n'existe (fonctionnalité pré-existante, hors périmètre). Contourné par INSERT SQL direct du produit test. **Signalé au PO** (pas corrigé, hors mission).
- **Nettoyage post-recette** : stack entièrement démontée (conteneurs + réseau + volumes + images `feat-portal-*`), fichiers `.env*` locaux du worktree SUPPRIMÉS après usage — ils contaminaient `pydantic-settings` (lit `.env` depuis le CWD par défaut) : suite passée de 706 passed/2 failed (tests « portail non configuré » cassés par mon propre `.env` de recette) à **737 passed/0 failed** après nettoyage. Leçon consignée : ne jamais laisser de `.env`/`.env.public` dans le worktree pendant une session pytest.
- **Suite complète finale : 737 passed, 0 failed, exit 0** (19 min 41). ruff scope CI 0 ; bandit 0 medium/high ; compileall propre.
- **MISSION TERMINÉE — 6/6 lots livrés.** Récapitulatif versions : L0=docs seul/L1=v1.1.0/L2=v1.2.0/(merge PR#40 code mort absorbé)/L3=v1.3.0/L4=v1.4.0/L5=v1.5.0/L6=v1.6.0. Commits sur `feature/client-portal-access` : `570898a`→`547bad0`→`2adbbe0`→`95cfa4e`(merge)→`3a9d7b4`→`a9b7da7`→`4d4d6d4`→(Lot 6, ce commit). **Reste pour le PO** : revue de branche, merge dans `main` (conflit version/CHANGELOG à prévoir si origin/main a encore bougé depuis `d8fa7e2`), déploiement production (procédure complète : `docs/database/PORTAL_CLIENT_OPERATIONS.md`), et 2 signalements hors périmètre laissés en route (liens membres 410 sur fiche bundle QR publique — Lot 4 ; absence de références produit dans le seed de démo — Lot 6).

## Mise a jour Claude Sonnet 5 - 2026-07-11 - Portail client Lot 5 : administration intranet « Accès clients » (v1.5.0)
- **Lot 5 de la mission « espace client »** (branche `feature/client-portal-access`, worktree D:/feat-client-portal). Bascule de modèle actée par le PO au GO (Fable 5 → **Sonnet 5**, conforme à la recommandation initiale « Sonnet 5/moyen possible sous relecture » pour ce lot CRUD, moins subtil que les lots 2-4). origin/main immobile (`d8fa7e2`) pendant le lot.
- **Section intranet `/admin/portal`** (`app/web/routes/portal_admin.py`, superadmin seul via `require_web_user`, lien sidebar sous ADMINISTRATION) : réutilise **directement** les services applicatifs du Lot 2 (`PortalAccountAdministrationService`/`PortalAssetAccessService`) — aucune nouvelle logique métier écrite, uniquement une composition inline (repos reconstruits par requête sur `portal_engine()` — le MÊME singleton lru_cache que l'app publique, mais lu depuis le process INTRANET avec ses PROPRES identifiants `apsys_portal_admin` via `.env`). Patterns clonés du dépôt : `security_events.py` (structure route superadmin), `users.py` (flash `_logger.warning` acteur/cible, PAS `record_security_event`).
- **⚠️ Correction d'arbitrage en cours de lot (A4 révisé)** : `record_security_event` écarté au profit de `_logger.warning(...)` — cette table trace des tentatives *refusées* (CSRF/rôle/rate-limit), sémantiquement à part d'un CRUD légitime réussi. `portal_audit_logs` (base portail) reste la source structurée — déjà alimentée AUTOMATIQUEMENT par les services du Lot 2 (chaque `admin.create_account`/`assets.grant`/etc. journalise lui-même), zéro code supplémentaire nécessaire pour ça.
- **Mot de passe temporaire affiché UNE FOIS** : `request.session["portal_temp_password"]` (jamais l'URL — pattern déjà établi dans ce dépôt par `quality.py`/`serial.py` pour d'autres flashs), lu PUIS SUPPRIMÉ (`session.pop`) au premier rendu de la page suivante. Testé explicitement sur 2 GET successifs.
- **A10 (vérification existence avant attribution)** : `ProductRepository.find_active_by_serial` / `BundleRepository.find_by_serial` sur la base PRINCIPALE (`db` intranet standard) AVANT tout appel à `assets.grant`. Référence informative `product:<id>`/`bundle:<serial>` tracée dans `source_asset_reference`.
- **CSS** : classe `.ds-inline-form` ajoutée à `admin.css` (recette clonée de `.bugs-filter-bar`, nom neutre pour usage hors filtre) — bump `?v=2.0.3` propagé sur LES 8 templates admin qui chargent ce fichier (pas seulement les 2 nouveaux, sinon cache navigateur incohérent entre pages).
- **Tests** : `tests/test_portal_admin.py` (18 cas) — **premier fichier à mélanger SQLite (base principale, pattern `test_security_events.py`) ET MariaDB réelle (base portail, pattern `test_portal_repositories.py`) dans le MÊME test HTTP**. Piège découvert : `client.post(...)` sans `follow_redirects=False` suit AUTOMATIQUEMENT le 303 → un test vérifiant le flash « une seule fois » via deux `.get()` après un `.post()` non contraint voyait le flash déjà consommé par le POST lui-même (corrigé : `follow_redirects=False` partout où un flash de session est vérifié). Autre piège mineur : `Product.produit`/`Product.statut` NOT NULL sans défaut Python → seed de test à compléter.
- **Suite complète : 720 passed, 0 failed, exit 0** (19 min 22, 3 conteneurs MariaDB séquentiels — Lots 1/2/5). ruff scope CI 0 ; bandit -ll sur `portal_admin.py` : rien.
- **Non vérifié** : rendu VISUEL navigateur des 2 nouveaux templates (`admin/portal_index.html`/`admin/portal_organization_detail.html`) — les tests HTTP prouvent le HTML produit (assertions sur chaînes précises : chips, flash, tableaux) mais pas un rendu réel dans un navigateur. Reporté au Lot 6 (stack Docker Desktop de recette, déjà prévue à ce lot).
- **Prochaine étape : Lot 6** — tests sécurité/archi complémentaires + docs exploitation/rollback + CI + stack Docker Desktop de recette (build depuis la branche, migrations 3 chaînes, vérification visuelle de TOUT le parcours portail y compris cette UI admin). Modèle : Sonnet 5/moyen possible (dernier lot, surtout de la vérification et de la doc).

## Mise a jour Claude Fable 5 - 2026-07-11 - Portail client Lot 4 : recherche par série + fiche portail (v1.4.0)
- **Lot 4 de la mission « espace client »** (branche `feature/client-portal-access`, worktree D:/feat-client-portal). origin/main immobile (`d8fa7e2`) pendant le lot.
- **`POST /client/search`** (`app/portal_web/routes.py`) : session + CSRF lié-session, limiteurs 20/session + 40/IP (10 min) AVANT la base, recherche exacte normalisée. **PRG strict** : succès → `303 /client/assets/{portal_asset_id}` (UUID opaque — JAMAIS la série en URL, spec §8) ; **TOUT échec → UN SEUL chemin générique** `303 /client?result=notfound` + message §9.4 : inexistant, révoqué, autre entreprise, refus de débit (même sur droit VALIDE — testé), miroir non synchronisé. Indistinguables par construction (même location).
- **`GET /client/assets/{id}`** : droit REVÉRIFIÉ à chaque affichage (`authorize_view`), fiche rendue depuis les lecteurs miroir via la composition (callables `read_product`/`read_bundle`/`read_assets` injectables, défauts réels). **Sanitisation A9 = `app/portal_web/fiche.py`** : `public_token`/`qr_url` expurgés (top/values/payload/items/visible_fields) AVANT rendu — prouvée par des fiches de test PIÉGÉES (tokens plantés partout → `assert "TOKEN-" not in html`).
- **`read_public_bundle` RESTAURÉE** (`app/domain/public_mirror.py`) — la PR #40 l'avait supprimée comme code mort ; docstring explique le retour (lecteur fiche bundle portail, résolution par série INTERNE post-contrôle d'accès).
- **Fiche bundle portail** : gabarit `public/bundle.html` réutilisé avec **`portal_view=True`** (flag additif : coupe les liens membres `/product?sn=` → texte). ⚠️ **SIGNALEMENT PO (hors périmètre)** : côté fiche bundle QR PUBLIQUE, ces liens membres restent affichés et tombent en **410 depuis le cutover LOT 4 QR** — liens morts en prod publique, à traiter dans une autre mission.
- **Home publique (spec §9.1)** : champ de recherche anonyme SUPPRIMÉ de `public/home.html` (il pointait déjà sur /lookup=410), remplacé par bouton « Accéder à l'espace client » + texte d'orientation ; 410 (`/?sn=`, `/lookup`) re-testés. **Home portail** : formulaire de recherche §9.4 + message générique.
- **Fiche produit portail** : gabarit `product/show.html` vue publique (`mirror_public=True`) réutilisé TEL QUEL — la vue n'affiche déjà ni token ni qr_url (vérifié ligne à ligne), la sanitisation est une ceinture. Le pied « ← Rechercher un autre produit » pointe sur `/` (page publique) — acceptable V1, non modifié (gabarit partagé avec le QR).
- **Tests (+17)** `tests/test_portal_web_search.py` (helpers réutilisés de `test_portal_web_auth` — make_web_env étendu : limiteurs recherche + lecteurs injectables). **Suite complète : 702 passed, 0 failed, exit 0** (17 min 46). ruff scope CI 0 ; bandit -ll : rien ; compileall propre. Tout vert du premier coup sur ce lot.
- **Prochaine étape : Lot 5** — administration intranet « Accès clients » (superadmin) : CRUD organisations/comptes (temporaire affiché UNE fois), attribution/révocation par saisie de série vérifiée contre la base principale (A10), écho journal interne `portal_*` (A4), connexion intranet → base portail (`APSYS_PORTAL_DB_*` compte admin). Modèle acté : Sonnet 5/effort moyen POSSIBLE sous relecture — à confirmer avec le PO au lancement.

## Mise a jour Claude Fable 5 - 2026-07-11 - Portail client Lot 3 : auth + sessions + CSRF + routes /client (v1.3.0)
- **Lot 3 de la mission « espace client »** (branche `feature/client-portal-access`, worktree D:/feat-client-portal). **Merge origin/main PR #40 (code mort v1.0.2) fait en début de lot** (`95cfa4e`) : conflits version/CHANGELOG résolus (1.2.0 gardé, sections empilées chronologiquement). ⚠️ **La PR #40 a supprimé `read_public_bundle`** (code mort du point de vue vulture — mais c'était mon lecteur miroir du Lot 4 !) → **à restaurer au Lot 4** ; `read_public_product` a survécu. Noté dans la fiche mission (A9).
- **Nouveau paquet `app/portal_web/`** (présentation, app publique SEULE) : `composition.py` = racine de composition DIP (repos SQL → services + limiteurs ; singleton paresseux ; `set_portal_web_services_for_tests()` = point d'injection ; portail non configuré → tout `/client*` répond 404 uniforme), `http.py` (cookies/CSRF/empreintes), `routes.py` (login GET/POST, logout POST, home GET, password GET/POST — `include_in_schema=False` au routeur).
- **Cookies (A1)** : `__Host-apsys-portal` + Secure en production, `apsys-portal` sans Secure hors prod (le préfixe __Host- EXIGE Secure toujours) ; HttpOnly, SameSite=Lax, Path=/, Max-Age=28800. **Rotation** : session neuve à la connexion ET après changement de mdp (l'ancienne meurt de toute façon par bump `session_version`).
- **CSRF deux niveaux (spec §10.3)** : pré-session = double-soumission (cookie anonyme `apsys-portal-csrf` apparié au champ caché) ; sous session = **HMAC(secret, hash-du-token-de-session)** — lié à la session, non transférable entre comptes, RIEN à stocker (rotation ⇒ jeton neuf automatiquement). Testé : jeton de session A refusé sur session B.
- **⚠️ Piège Starlette évité** : `TemplateResponse` rend le gabarit À LA CONSTRUCTION — muter le contexte après coup ne fait RIEN. Pattern : calculer la valeur CSRF AVANT le rendu (`csrf_cookie_value`), poser le cookie APRÈS sur la réponse (`set_csrf_cookie`).
- **Limiteurs AVANT tout accès base (spec §11)** : 5/IP/15min + 5/identifiant/15min (login), 5/session/h (mdp) — réglages `APSYS_PORTAL_*` dans config.py (défauts = spec). Les refus rate-limit ne s'écrivent PAS en base (pas d'amplification sous attaque) — logger applicatif seul. **Anti-énumération testée par ÉGALITÉ DE CORPS** (compte inconnu vs mauvais mdp → réponses strictement identiques).
- **`force_password_change`** : tout `/client*` redirige vers `/client/password` tant que le temporaire n'est pas remplacé (message spec §9.3) ; confirmation vérifiée côté formulaire (règle d'ergonomie, pas dans le cas d'usage).
- **En-têtes no-store/noindex** : middleware dans `public_main.py` sur tout `/client*` (REDIRECTIONS et erreurs comprises — pas route par route). Templates `templates/portal/{login,home,password}.html` (style fiche publique, chrome intranet absent car user=None ; home = actions de compte, la recherche remplace le contenu au Lot 4).
- **Fakes mutualisés** : extraits vers `tests/portal_fakes.py` (splice scripté, pas de retape) — importés par `test_portal_services` (39 verts inchangés) et `test_portal_web_auth.py` (**+23 tests HTTP bout-en-bout** : TestClient sur la vraie app publique + services mémoire injectés ; helper `portal_app()` contextmanager). QR publics revérifiés (cutover intact).
- **Suite complète : 685 passed, 0 failed, exit 0** (17 min 45). ruff scope CI 0 ; bandit -ll portal_web : rien ; compileall propre.
- **Prochaine étape : Lot 4** — recherche par série (POST/Redirect/GET, limiteurs 20/session + 40/IP sur 10 min déjà instanciés dans la composition) + fiche `/client/assets/{portal_asset_id}` (RESTAURER `read_public_bundle` supprimé par PR #40 ; filtrer public_token/qr_url du contexte — A9) + retrait du champ de recherche anonyme de `public/home.html` (pointe déjà sur un 410) + lien « Accéder à l'espace client ».

## Mise a jour Claude Fable 5 - 2026-07-11 - Portail client Lot 2 : domaine + ports + repositories + services (v1.2.0)
- **Lot 2 de la mission « espace client »** (branche `feature/client-portal-access`, worktree D:/feat-client-portal). origin/main immobile pendant le lot (`f9a0bce`) — ⚠️ noté : une session parallèle prépare une **PR #40 (v1.0.2, code mort)** → conflit version/CHANGELOG probable au merge final de la mission, à résoudre alors.
- **Domaine pur `app/domain/portal/`** (stdlib SEULEMENT, verrouillé par `tests/test_portal_architecture.py`) : `entities.py` (dataclasses gelées ; `PortalAccount.organization_status` DÉNORMALISÉ par JOIN — une entreprise désactivée coupe connexion+sessions sans requête en plus), `rules.py` (normalize_username, token session 256 bits + hash SHA-256 — jamais le token en base, `hash_fingerprint` HMAC POIVRÉ pour ip/user-agent — une IP est énumérable, `mask_serial` pour l'audit des échecs, `generate_temporary_password` conforme politique via mélange Fisher-Yates `secrets`), `errors.py`, `ports.py` (5 Protocols ISP).
- **Repositories SQL `portal_*.py`** (moteur portail, SQL 100 % STATIQUE) : une transaction par écriture, PAS d'UoW — les flux critiques tiennent en UN UPDATE : `set_password` bumpe `session_version` atomiquement (= invalidation globale spec §10.2) ; `record_login_failure` avec CASE (lock_until NULL ne raccourcit jamais un verrou) ; `grant` réactive une ligne révoquée en CONSERVANT son `portal_asset_id` historique. **Piège bandit B608 (empirique)** : f-string/concat commençant par un verbe SQL = hit Medium → tout réécrit en prédicats paramétrés NULL-tolérants (`(:x IS NULL OR col = :x)`, `session_version + :bump`).
- **Services `app/application/portal/`** (SRP §14, DIP : ports + primitives injectées avec défauts réels) : PortalAuthenticationService (verify TOUJOURS appelé même compte inconnu — A21 ; issue interne SUCCESS/INVALID_CREDENTIALS/LOCKED/DISABLED mais message PUBLIC unique ; verrou 5 échecs→15 min, compteur reset UNIQUEMENT sur succès/set_password — choix assumé : après verrou expiré, 1 échec re-verrouille), PortalSessionService (absolu 8 h + inactivité 30 min GLISSANTE via touch ; validate() revérifie compte+entreprise+version à CHAQUE appel et révoque les anomalies), PortalAssetAccessService (refus par défaut muet côté client ; côté admin unicité GLOBALE d'un actif — A8 — et erreurs métier explicites), PortalAccountAdministrationService (temporaire retourné UNE fois, jamais audité), PortalAuditService (best-effort, ne lève jamais).
- **Piège auto-infligé** : mon garde-fou d'archi scanne les SOURCES → il a mordu sur mon propre docstring contenant « SessionLocal » (reformulé sans l'identifiant). Les gardes scannent docstrings compris, c'est VOULU.
- **Régression attrapée par la suite complète** : `scripts/validate_production_config.py` étendu (comptes SQL portail jamais partagés) → `tests/test_config_validation.py` (stub SimpleNamespace) n'avait pas les attributs portail → **12 failed**. Fix : stub enrichi + 3 tests des gardes portail. ⚠️ Leçon outillage : `pytest | tail` MASQUE le code de sortie (pipe) → toujours `; exit ${PIPESTATUS[0]}` (le run précédent affichait exit 0 avec 12 failed).
- **Tests** : +65 nets (20 règles pures, 4 archi, 29 services sur fakes MIROIR des sémantiques SQL, 9 intégration MariaDB testcontainers conteneur module-scoped 1 min 38, 3 config). **Suite complète : 662 passed, 0 failed, 0 skipped, exit 0** (17 min 49 ; les 30 skips historiques « CSRF token introuvable » sont même passés sur ce run). ruff scope CI 0 ; bandit -ll : rien sur le portail ; compileall propre.
- **Prochaine étape : Lot 3** (auth + sessions serveur + CSRF + rate limits + routes/pages `/client/login|logout|password`, Fable 5/élevé). Relire fiche mission A1 (cookie `__Host-` prod seulement), §10/§11 spec (limiteurs séparés IP/identifiant, en-têtes no-store/noindex). Le câblage injecte les repositories SQL dans les services via un module de composition côté `public_main`.

## Mise a jour Claude Fable 5 - 2026-07-10 - Portail client Lots 0+1 : fiche mission + socle base portail (v1.1.0)
- **Mission « espace client »** (spec PO 2026-07-10) : portail client authentifié sur l'app publique (`/client/*`, recherche par n° de série exact, refus par défaut) SANS toucher aux QR opaques ni donner à l'app publique un accès à la base principale. Fiche opérationnelle : `docs/ai/missions/MISSION_ESPACE_CLIENT_PORTAIL.md` (12 arbitrages actés A1-A12, plan 7 lots). Branche `feature/client-portal-access` (worktree **D:/feat-client-portal**, base origin/main @ `f9a0bce` v1.0.1). Lot 0 = `570898a` (fiche, docs-only). **Lot 1 = ce commit (v1.1.0)**.
- **3e chaîne Alembic `alembic/portal/`** (clone du pattern miroir) : `0001_portal_initial_schema` crée les 5 tables de la base DÉDIÉE `apsys_qr_portal` — `portal_organizations` (public_key UUID4), `portal_accounts` (Argon2id, session_version, verrouillage), `portal_sessions` (**token_hash SHA-256, jamais le token en clair**), `portal_asset_access` (droits explicites, `portal_asset_id` UUID4 opaque, UNIQUE org+type+série — unicité GLOBALE d'un actif = cas d'usage, pas la base, pour l'historique révoqué→réattribué), `portal_audit_logs` (**sans FK**, append-only). Downgrade = DROP documenté (A11, sauvegarde préalable obligatoire).
- **`scripts/portal_migrate.py`** (socle `_alembic_runner` réutilisé, garde « base configurée ») + service compose **`portal-migrate`** (env_file `.env` + `.env.portal-migrate` → compte DDL `apsys_portal_migrator`, comme `.env.migrate`). ⚠️ **Piège `.gitignore`** : le pattern `.env.*` avalait le modèle → il a fallu ajouter `!.env.portal-migrate.example`.
- **Config `APSYS_PORTAL_DB_*`** + `Settings.portal_database_url` (vide = portail DÉSACTIVÉ, convention miroir) ; moteurs `app/domain/portal_db.py` (`portal_engine()` lru_cache applicatif → None si non configuré ; `build_portal_engine(settings)` scripts → RuntimeError si non configuré).
- **Boot public** (`app/public_main.py` lifespan) : en production, si portail configuré → `validate_portal_schema` (nouvelles `REQUIRED_PORTAL_TABLES`, `app/core/schema_validation.py`) et refus de démarrage si pas à head ; **non configuré = démarrage strictement inchangé**. `validate_production_config.py` : ERREUR si le compte SQL portail = compte principal ou miroir.
- **Provisioning moindre privilège** (`01_create_accounts.sql.example` §7 + `SQL_PRIVILEGES_MODEL.md`) : `apsys_portal_public` par table (accounts SELECT+UPDATE ; sessions SELECT/INSERT/UPDATE/DELETE — DELETE = purge des expirées ; asset_access **SELECT seul** ; audit **INSERT pur** ; organizations SELECT), `apsys_portal_admin` (DML complet, AUCUN DDL), `apsys_portal_migrator` (DDL portail seul), backup étendu SELECT.
- **Tests** : `tests/test_portal_migrations.py` (5 cas) dont **cycle RÉEL MariaDB testcontainers** : refus base non migrée → upgrade head → 5 tables présentes + AUCUNE table intranet/miroir (chaîne indépendante prouvée) → validation OK → downgrade base → tables supprimées. **Suite complète : 567 passed, 30 skipped (patterns de skip préexistants — 21 gardes CSRF historiques etc.), 0 failed** (16 min, Docker Desktop actif). ruff scope CI (`app scripts tests`) = 0 (les 4 erreurs de `ruff check .` sont dans `docs/build_*.py` préexistants, HORS scope CI) ; bandit 0 medium/high ; compileall propre.
- **Prochaine étape** : Lot 2 — domaine + ports + repositories + services portail (Fable 5/effort élevé). Relire fiche mission §4 (schéma) et spec PO §14 (SRP : PortalAuthenticationService, PortalSessionService, PortalAssetAccessService, PortalAccountAdministrationService, PortalAuditService + 5 ports repository). Avant de lancer : `git fetch` + vérifier origin/main (fichiers partagés : config.py, compose, public_main.py).

## Mise a jour Claude Sonnet 5 - 2026-07-10 - Journal de bugs Lot 7 (DERNIER LOT) : evenements systeme + export JSON (v2.73.0)
- Lot 7 (Sonnet 5/effort moyen), **dernier lot de la mission**. Branche `feat/journal-bugs-observabilite`. **Pas de collision** (origin/main immobile à `39fac40` pendant tout le lot). **Pas de migration** (colonnes déjà posées au Lot 1).
- **`record_system_event(category, message, *, severity="error", metadata=None)`** (`app/core/logging.py`) : nouveau point d'entrée pour un incident technique de FOND (pas une exception HTTP, pas de requête). Écrit dans **la même table `error_logs`**, via **le même pipeline groupé** que `persist_error` (`ErrorLogRepository.record_occurrence`) — décision clé : l'empreinte se base sur `category` SEULE (pas le message, volontairement variable d'une tentative à l'autre), pour qu'un incident récurrent (ex. miroir en échec chaque nuit) reste UN SEUL bug groupé avec compteur, au lieu de spammer une ligne par tentative. Même contrat best-effort que `persist_error`/`record_security_event` (session dédiée, ne lève jamais).
- **Catégories `archive`/`system` ajoutées** à `CATEGORY_CHOICES` (`mirror`/`backup`/`migration` déjà présentes depuis le Lot 1 — jamais utilisées jusqu'ici).
- **2 points instrumentés** : (1) échec RÉEL de synchronisation miroir (`MirrorSyncService.run`, `app/domain/mirror_sync.py`, catégorie `mirror`) — uniquement sur `except SQLAlchemyError`, **volontairement PAS** sur les branches "config manquante"/"dataset invalide" (ce ne sont pas des incidents, déjà signalés à l'UI) ; (2) validation de schéma en échec au démarrage (`app/main.py` lifespan, catégorie `migration`) — tentative d'écriture best-effort AVANT le `raise` (refus de démarrage inchangé) ; si `error_logs` n'existe pas encore (schéma très en retard), l'écriture échoue silencieusement sans jamais empêcher le refus de démarrage.
- **Backup NON instrumenté — dette assumée et documentée explicitement** (contrairement aux lots précédents où la dette était un choix de risque, ici c'est une IMPOSSIBILITÉ structurelle) : le service `apsys-backup` (`docker-compose.yml`) est un conteneur bash/MariaDB séparé (`mariadb-dump`+`gzip`+copie offsite), sans accès réseau à l'app Python et sans compte privilégié pour écrire dans `error_logs`. Aucun hook in-process possible sans donner un accès applicatif à ce conteneur (jugé disproportionné). Catégorie `backup` conservée pour un usage manuel/futur.
- **Export JSON développeur** : `generer_export_json(entry, occurrences)` (fonction pure, `app/application/journaux/bugs.py`, même esprit que `generer_rapport_developpeur` du Lot 4) servi par `GET /admin/bugs/{id}/report.json`, bouton « Export JSON » à côté de « Copier rapport développeur ».
- **Liens GitHub "finalisés"** : `linked_github_issue`/`linked_github_pr` (capturés depuis le Lot 4 mais jamais affichés qu'en `<input>`) sont maintenant affichés en lecture seule au-dessus du formulaire, rendus cliquables SI la valeur est une URL complète (`http…`) — pas de config de dépôt GitHub ajoutée (aurait été du scope creep), donc un raccourci `#123` reste affiché tel quel. Le bouton « créer une issue » (spec) reste HORS périmètre comme prévu dès la spéc initiale — dette déjà documentée, pas nouvelle.
- **Tests** : `tests/test_system_events.py` (12 cas, nouveau fichier) — regroupement par catégorie (3 appels même catégorie ⇒ 1 groupe/3 occurrences), catégories distinctes ⇒ groupes distincts, message rédigé (`token=hunter2` → `***redacted***`), contrat best-effort (`SessionLocal` cassé ⇒ ne lève jamais), **échec sync miroir simulé** (`MirrorSyncService._target_engine` monkeypatché pour lever `SQLAlchemyError` à `engine.begin()`) ⇒ événement visible catégorie `mirror`, **config miroir absente** ⇒ **aucun** événement créé (preuve que seul un vrai incident technique est journalisé, pas un simple défaut de config), export JSON (champs attendus + sans secret + `occurrences=[]` par défaut), droits d'accès sur la nouvelle route (anonyme redirigé 303, superadmin 200).
- **Suite complète (128 cas ciblés incluant `test_alembic_no_drift` MariaDB) : 128 passed** avant la suite globale finale ; ruff 0, compileall propre.
- **MISSION TERMINÉE — 7/7 lots livrés.** Récapitulatif versions : L1=v2.67.0(0016)/L2=v2.68.0(0017)/L3=v2.69.0(—)/L4=v2.70.0(—)/L5=v2.71.0(0018)/L6=v2.72.0(0019)/L7=v2.73.0(—). 3 collisions de migration subies et résolues en cours de route (PR #31/#32/#33). Reste pour le PO : ouvrir la PR `feat/journal-bugs-observabilite` → `main` (jamais fait par cette session, cf. gouvernance §5 de la fiche mission — commit seulement, pas de push/PR sans consigne explicite), puis déploiement NAS (nouvelles migrations 0016→0019 + resynchro miroir si besoin).

## Mise a jour Claude Sonnet 5 - 2026-07-09 - Journal de bugs Lot 6 : signalements utilisateurs (v2.72.0)
- Lot 6 (Sonnet 5/effort moyen). Branche `feat/journal-bugs-observabilite`, commit unique `bffb194` (feat). **Migration `0019_user_bug_reports`** (25 tables au total). Pas de collision cette fois (origin/main inchangé pendant tout le lot).
- **Bouton « Signaler un bug »** dans le chrome (`app/templates/base.html`), ouvert à **tout utilisateur connecté** (`require_web_user(request, db)` — sans restriction de rôle, contrairement à toutes les autres pages admin de cette campagne). Formulaire `GET/POST /report-bug` : capture la page courante via `request.url.path` (jamais l'URL complète avec query string — évite un `?` en double dans le `redirect_to` de retour) et le `request_id` via un nouveau `current_request_id` exposé par `app/core/templating.py::render()`.
- **`signaler_bug()`** (`app/application/journaux/user_bug_reports.py`) redige les 3 champs libres via `redact()` (réutilisé tel quel, pas dupliqué) avant écriture — un utilisateur peut coller un mot de passe par erreur.
- **Page `/admin/user-bug-reports`** (superadmin) : filtre statut (`open`/`reviewed`, volontairement simple — pas le workflow riche des bugs), détail, **liaison manuelle vers `error_logs`** (`lier_signalement()` valide la cible AVANT toute écriture, lève `LinkedBugNotFoundError` sinon — la route capture l'exception et redirige avec message, jamais un 500), purge totale.
- **Architecture** : écritures via `app/application/journaux/user_bug_reports.py` (zéro commit en présentation, garde-fou vague3 revérifié vert).
- **Erreur évitée en cours de route** : j'avais d'abord écrit `f"/report-bug?page={return_page}"` (embed direct de `return_page` dans un f-string) — repéré avant de committer que si `return_page` contenait lui-même un `?`, ça produirait une URL malformée (deux `?`). Corrigé en passant `page=return_page` comme kwarg à `redirect_to()`/`route_path()` (encodage correct automatique).
- **Tests** : `tests/test_user_bug_reports.py` (18 cas) — création par les 3 rôles, redaction, liaison (cible valide/invalide/déliaison, jamais de 500 sur cible manquante), statut, purge, droits (consultation superadmin seule). **Suite complète : 565 passed, 0 failed.** ruff 0, compileall propre, `test_alembic_no_drift` vert.
- **Prochaine étape** : Lot 7, DERNIER lot de la mission (export JSON + `record_system_event`, Sonnet 5/moyen, PAS de migration — colonnes déjà posées). Vérifier `alembic/versions/` avant de lancer par habitude, même si aucune migration n'est prévue pour ce lot.

## Mise a jour Claude Sonnet 5 - 2026-07-09 - Journal de bugs Lot 5 : evenements de securite (v2.71.0)
- Lot 5 (Sonnet 5/effort élevé, revue renforcée). Branche `feat/journal-bugs-observabilite`. Commits : `5bc779b` (feat) → `e342e01` (merge PR #34 prod-checklist, conflit uniquement sur `docs/PROD_CHECKLIST.md` add/add — pris la version d'origin/main entièrement, c'est le document du PO, pas le mien). **Migration `0018_security_events`** (24 tables au total).
- **Table `security_events`** distincte de `error_logs` : trace les tentatives *refusées* (pas des vraies exceptions). `record_security_event()` (`app/core/logging.py`) — même contrat best-effort que `persist_error` (session dédiée, ne lève jamais).
- **5 points instrumentés, additif STRICT** : `verify_csrf`/`verify_api_csrf` (`csrf_invalid`) ; `require_web_user`/`require_api_user` (`access_denied_role` — **uniquement** le 403 rôle-insuffisant, PAS le simple redirect/401 anonyme, trop fréquent pour être un signal utile) ; `login()` web + `mobile_login()` API (`login_rate_limited`) ; `sav_submit()` intranet (`sav_rate_limited`/`sav_abuse_honeypot`/`sav_public_disabled`) ; `PrivateNetworkMiddleware` (`private_network_denied`). **Non instrumenté** : « hôte non autorisé » (`TrustedHostMiddleware` tiers Starlette — wrapper jugé trop risqué pour un chemin de sécurité, dette assumée documentée).
- **Isolation F3 vérifiée par le code, pas supposée** : `grep` confirme que `app/public_main.py` n'importe NI `verify_csrf` NI `app.core.auth` — les 5 points instrumentés sont structurellement inatteignables depuis le conteneur public.
- **Piège architecture évité en cours de lot** : j'avais d'abord écrit `db.commit()` directement dans `app/web/routes/security_events.py` (résolution/purge) — repéré avant de committer que ça viole le garde-fou vague3 (`tests/test_architecture_garde_fous.py`, allowlist figée à ∅). Corrigé en créant `app/application/journaux/security_events.py` (nouveaux cas d'usage `resoudre_evenement_securite`/`purger_evenements_securite`) ; le garde-fou reste vert.
- **Non-régression = le vrai livrable de ce lot** : `tests/test_security_events.py` (19 cas) inclut un test qui CASSE `SessionLocal` (simule panne DB) et vérifie que CSRF/rôle continuent de refuser à l'identique — preuve que le best-effort tient même en pire cas. Suites existantes revalidées explicitement : `test_login_ratelimit.py`, `test_login_rate_guard.py`, `test_security_permissions.py`, `test_security.py`, `test_architecture_garde_fous.py` (48+2 passed avant la suite complète).
- **Suite complète finale (après merge) : 547 passed, 0 failed.** ruff 0, compileall propre, `test_alembic_no_drift` vert sur la chaîne complète jusqu'à `0018_security_events`.
- **Prochaine étape** : Lot 6 (signalement utilisateur, `user_bug_reports`, Sonnet 5/effort moyen, migration ~0019 — **revérifier `alembic/versions/` avant de lancer**, 3 collisions déjà subies sur cette mission).

## Mise a jour Claude Sonnet 5 - 2026-07-09 - Journal de bugs Lot 4 : interface admin, workflow, export MD (v2.70.0)
- Lot 4 (Sonnet 5/effort moyen). Branche `feat/journal-bugs-observabilite`. Commits : `95dfa89` (feat Lot 4) → `9fad28d` (merge PR #32 nameplate, 2e collision → migrations 0015/0016) → `f77bfa5` (fix : renumérotation 0016/0017 suite à la 3e collision) → `664ac1a` (merge PR #33 photos d'emballage). **Pas de migration propre au Lot 4**, mais **3 collisions de numérotation subies pendant son exécution** : PR #31 facturation (0013), PR #32 plaque CE #6 (0014), PR #33 photos d'emballage #9 (0015). Migrations finales de la campagne : **`0016_error_logs_observability`** (Lot 1) / **`0017_error_log_occurrences`** (Lot 2), chaîne complète `0001..0013_product_invoicing→0014_reference_nameplate_specs→0015_delivery_note_photos→0016_error_logs_observability→0017_error_log_occurrences`. Roadmap de la fiche mission renumérotée en cascade deux fois (finale : L5=0018, L6=0019).
- **⚠️ Incident de session concurrente (sans perte)** : une AUTRE session (le PO + une instance Claude "Fable 5", sur `chore/prod-checklist`) a basculé le checkout partagé `D:\New project` hors de ma branche puis y est revenue pendant que je travaillais, ce qui a fait apparaître une perte apparente de mon paragraphe non committé. Rien n'a été perdu : `git reflog` montrait tous mes commits intacts, et un hook avait auto-stashé le paragraphe avant le switch ; récupéré via `git stash show -p` et réappliqué (stash laissé en place, sa suppression n'étant pas mon appel). Un commit de l'autre session (`7dceef7`, docs uniquement, prod-checklist) s'est retrouvé sur ma branche par ce même croisement — contenu inoffensif (aucun fichier du journal de bugs), laissé tel quel. **Leçon : ce dépôt est un checkout partagé entre plusieurs sessions concurrentes très actives — après toute anomalie de contenu, vérifier `git reflog`/`git stash list` avant de conclure à une perte, et ne jamais toucher aux fichiers/stash d'une autre session sans autorisation explicite.**
- **Workflow complet** : `status` = open/in_progress/resolved/ignored/duplicate. Nouvelles méthodes repository (`mark_in_progress`, `mark_ignored`, `mark_duplicate`, `update_links`) + cas d'usage (`marquer_en_cours`, `ignorer_bug`, `marquer_doublon` avec validation `DuplicateTargetError`, `mettre_a_jour_liens`). `set_resolved` étendu (`resolution_comment`, `fixed_in_version`). Rouvrir efface systématiquement `ignored_reason`/`duplicate_of_error_id` (redevient un bug actif ordinaire).
- **`ErrorLogRepository.dashboard_counters()`** (total/ouverts/critiques/nouveaux 24h, GLOBAL non filtré — simplification assumée) sert à la fois l'en-tête de `/admin/bugs` et la tuile « Bugs ouverts » du dashboard admin (superadmin uniquement, `app/web/routes/admin.py`). Filtres étendus (catégorie/gravité/statut/version) + tri (`last_seen`/`occurrences`) dans `_filtered`/`list_recent`/`count`.
- **`generer_rapport_developpeur()`** (fonction pure, `app/application/journaux/bugs.py`) formate le Markdown spec §9.3 ; servi par `GET /admin/bugs/{id}/report.md` (PlainTextResponse) ; bouton copie presse-papiers = JS externe `bug-report-copy.js` (CSP `script-src 'self'`, pas d'inline).
- **Purge sélective** : `purge_resolved_older_than_days`, `purge_ignored` (repository) + cas d'usage correspondants, boutons dans un menu `<details>` sur la liste.
- **Fix environnement (pas une régression Lot4, mais bloquant pour les tests)** : `tzdata` absent des dépendances → `ZoneInfo("Europe/Paris")` échouait sous Windows dès qu'un test rendait une VRAIE date via le filtre `local_datetime` (les lots précédents ne l'avaient jamais déclenché car leurs tests de droits ne seedaient aucune entrée). Ajouté `tzdata>=2024.1` à `pyproject.toml` + installé dans `.venv` via `uv pip install`.
- **Piège CSRF découvert** : après connexion, `GET /` (page login) ne réaffiche plus le formulaire donc plus de `name="csrf_token"` extractible par regex — mais `base.html` expose TOUJOURS le token courant via `<body data-csrf-token="...">`. Utiliser cet attribut en priorité dans les tests d'intégration qui postent après login.
- **Tests** : `tests/test_error_log_workflow.py` (33 cas) — transitions, filtres combinés, tri, compteurs, export sans secret, purges, droits sur chaque nouvelle route. **Suite complète finale (après les 3 merges) : 528 passed, 0 failed, 0 skipped.** ruff 0, compileall propre, `test_alembic_no_drift` vert sur la chaîne finale.
- **Prochaine étape** : Lot 5 (`security_events` + page admin, Sonnet 5/effort élevé+revue renforcée, migration ~0018 — **revérifier `alembic/versions/` avant de lancer**, 3 collisions déjà subies sur cette mission ; ce dépôt est visiblement partagé entre plusieurs sessions très actives).

## Mise a jour Claude Opus 4.8 - 2026-07-09 - Journal de bugs Lot 3 : contexte enrichi + redaction renforcée (v2.69.0)
- Lot 3 de la campagne observabilité (Opus 4.8/effort élevé, lot SÉCURITÉ). Branche `feat/journal-bugs-observabilite`, commit `b1e0715`. **Aucune migration** (colonnes posées au Lot 1).
- **Contexte capturé à chaque exception** (handler intranet `main.py`) : `route_name` (`route.name`), `user_id` (session), `user_agent`/`referer` (en-têtes), `environment` (`settings.env`), `app_version` (`app/__init__.py`), `commit_sha` (nouveau réglage `APSYS_COMMIT_SHA`), `query_string_redacted`, `request_body_redacted`. `build_error_record` étendu (params optionnels rétro-compatibles) + résout les défauts env/version/commit.
- **`user_role`/`username` résolus depuis `user_id`** dans `persist_error` (`_resolve_user_context`, session neuve — celle de la requête est HS ; la session ne stocke que `user_id`). Best-effort, enrichit le payload AVANT `record_occurrence` (donc groupe ET occurrence héritent).
- **`redact_request_body(request)` (garde-fous stricts)** : ne lit JAMAIS le flux — uniquement le cache Starlette (`request._form` si formulaire parsé, sinon `request._body`) → sinon `None` (ne casse aucun handler aval, ne bloque pas). Formulaire → dict rédigé par clés, **uploads jamais lus** (`***fichier***`) ; JSON → `redact()` récursif ; texte → `_redact_str` ; binaire (image/audio/video/octet-stream/pdf/zip/gzip) → `***binaire***`. Borné 8 Ko (query 4 Ko). **Cookies jamais capturés**. `redact_query_string` idem.
- **Détail du bug** : panneau Contexte enrichi (route/rôle/env/version/commit/UA/referer) + nouveau panneau « Requête » (query+corps rédigés). Le service public (`public_main.py`) reste isolé F3 (ne persiste pas, pas de contexte enrichi).
- **Tests** : `tests/test_error_log_context.py` (17 cas) — faux objets requête mimant le cache Starlette ; redaction query/body (urlencoded, upload, JSON imbriqué, binaire, >8 Ko tronqué, rien-en-cache→None, cookie jamais capturé), enrichissement+défauts, résolution `user_id`→role/username, bout-en-bout `persist_error`. **Suite complète 486 passed** (469+17), ruff 0, compileall propre. Pas de vérif navigateur (MariaDB/`.env` absents).
- **Leçon Lot 3** : attributs de cache Starlette = `request._form` (None tant que `.form()` non appelé) et `request._body` (attribut absent tant que `.body()`/`.json()` non appelé) → `getattr(request, "_body", None)` sûr. Ne jamais `await request.body()` dans un exception handler (flux possiblement épuisé → `RuntimeError`/hang).
- **Prochaine étape** : Lot 4 (UI admin complète + workflow résolution + export Markdown + purge sélective + badge dashboard, Sonnet 5/moyen, PAS de migration). Vérifier `alembic/versions/` avant de lancer.

## Mise a jour Claude Opus 4.8 - 2026-07-09 - Journal de bugs Lot 2 : regroupement empreinte + occurrences (v2.68.0)
- Lot 2 de la campagne observabilité (Opus 4.8/effort élevé, cœur algorithmique). Branche `feat/journal-bugs-observabilite`. Migration **`0017_error_log_occurrences`** (0013=facturation, 0014=nameplate CE #6, 0015=Lot 1 — renumérotée deux fois, cf. Lot 4 pour le détail de la 2e collision).
- **Nouvelle table `error_log_occurrences`** (FK `error_log_id`→`error_logs` CASCADE + FK `user_id`→`users` SET NULL, index `error_log_id`/`created_at`) + index `ix_error_logs_fingerprint`. Ajoutée à `REQUIRED_MAIN_TABLES` (23 tables). `error_logs` = bug **groupé** (1 ligne/empreinte active), la nouvelle table = chaque apparition réelle.
- **Empreinte** : `compute_fingerprint()` (app/core/logging.py) = SHA-256 (64 hex) de `source|méthode|chemin_normalisé|exc_type|cadre_app`. Chemin : préfère le gabarit de route FastAPI (`request.scope["route"].path_format`, passé via `route_pattern` depuis le handler `main.py`), sinon `normalize_path()` (segments numériques/UUID/hex≥12 → `{id}`). Cadre app = **frame de trace la plus profonde du paquet `app`** (matche l'exemple spec `app/domain/repositories/product.py:214` ; le mot « première » de la spec est interprété comme la frame applicative significative = la plus profonde).
- **`persist_error` refondu** (contrat best-effort INCHANGÉ vu de l'extérieur) : `record_occurrence()` fait `find_active_group_for_update` (`SELECT … FOR UPDATE` — sérialise les incréments concurrents sur MariaDB/InnoDB, **no-op silencieux sous SQLite** donc tests OK), incrémente `occurrence_count`+`last_seen_at` OU crée un nouveau groupe. **Bug résolu qui réapparaît → nouveau groupe ouvert** (résolu = `resolved` False comme critère « actif »). `occurrence_count` = total cumulé (peut dépasser le nb de lignes d'occurrences après purge).
- **Rétention par jours** ajoutée à `persist_error` (best-effort) : `error_log_retention_days=90` (groupes inactifs, via `last_seen_at` coalesce `created_at`) + `error_occurrence_retention_days=30` (occurrences). `trim_to`/`purge_all` suppriment aussi les occurrences **sans dépendre du CASCADE** (désactivé sous SQLite).
- UI : badge « ×N » liste + panneaux « Regroupement » (total/première/dernière/empreinte) & « Occurrences récentes » (20) dans le détail (route `logs.py` charge `list_occurrences`/`count_occurrences`).
- **Tests** : `tests/test_error_log_grouping.py` (20 cas) — normalisation/empreinte, regroupement, réapparition post-résolution, purge/rétention, `persist_error` best-effort + bout-en-bout, **concurrence MariaDB** (8 threads + barrier → 9 occurrences/1 groupe, prouve la sérialisation FOR UPDATE). **Suite complète 468 passed** (avant merge vague3), ruff 0, compileall propre, `test_alembic_no_drift` vert. Toujours pas de vérif navigateur (même raison : MariaDB/`.env` absents).
- **Merge origin/main (PR #30 vague3, v2.66.1)** effectué juste après le commit Lot 2 : SEULS conflits = version/CHANGELOG/PROJECT_MEMORY (aucun conflit de code — vague3 ne touche aucun fichier du journal de bugs). Version finale conservée = **2.68.0**.
- **Prochaine étape** : Lot 3 (contexte enrichi + redaction renforcée, Opus 4.8/effort élevé, PAS de migration — colonnes déjà posées au Lot 1). Vérifier `alembic/versions/` avant de lancer (numérotation peut encore bouger).

## Mise a jour Claude Sonnet 5 - 2026-07-09 - Journal de bugs Lot 1 : gravité/catégorie/statut (v2.67.0)
- Campagne « journal de bugs → mini-Sentry » (fiche complète `docs/ai/missions/MISSION_JOURNAL_BUGS_OBSERVABILITE.md`). Branche `feat/journal-bugs-observabilite` depuis `origin/main` @ `61aa9be` (v2.65.0). Gouvernance = session Fable 5 effort élevé (relit/valide/committe chaque lot) ; ce Lot 1 a été exécuté en Sonnet 5 dans la même session (bascule de modèle demandée par le PO).
- **Migration `0016_error_logs_observability`** (renumérotée : 0013 avait entre-temps été pris par la PR #31 facturation mergée sur main pendant l'exécution — voir plus bas) : étend `error_logs` avec TOUTES les colonnes cibles de la campagne (§5.1 de la spec) — classement (`severity`/`category`/`status`), socle regroupement (`fingerprint`/`occurrence_count`/`first_seen_at`/`last_seen_at`, Lot 2), socle contexte enrichi (`environment`/`app_version`/`user_agent`/etc., Lot 3), socle workflow (`resolved_by_*`/`resolution_comment`/liens GitHub/`duplicate_of_error_id`, Lot 4). Additive uniquement, `resolved` conservé et synchronisé avec `status`. Backfill des lignes historiques.
- **Fix réel du bug de compteur** : `/admin/bugs` calculait « non résolues » sur la page affichée (`bugs.html:19`, faux dès la page 2/un filtre) → calcul déplacé en base via `ErrorLogRepository.count(only_unresolved=True, ...)` sur tout le périmètre filtré.
- `build_error_record` (app/core/logging.py) pose désormais severity="error"/category="unknown"/status="open"/occurrence_count=1/first_seen_at=last_seen_at=now par défaut pour toute exception non gérée. `ErrorLogRepository.set_resolved` synchronise status+resolved_at+resolved_by_user_id/username (auteur de la résolution mémorisé, effacé à la réouverture) ; `resoudre_bug` (application) et la route `/admin/bugs/{id}/resolve` propagent l'utilisateur connecté.
- Templates `bugs.html`/`bug_detail.html` : badges gravité (nouvelle classe CSS `.pg-chip-critical` dans `components.css`, bump `?v=2.22.1`)/catégorie/statut + bloc « Résolution » (qui/quand) dans le détail.
- **Tests** : premier fichier de tests du module `tests/test_error_log_journal.py` (19 cas — redaction caractérisée, classement par défaut, repository création/compteurs/filtres/workflow/compat historique, droits superadmin-only).
- **⚠️ Collision de numérotation détectée en cours de lot** : la PR #31 (feature facturation, hors périmètre de cette mission) a mergé sur `origin/main` PENDANT l'exécution avec sa propre migration `0013_product_invoicing` et la version v2.66.0. Renumérotation faite : ma migration → `0014`, version → v2.67.0, roadmap de la fiche mission renumérotée en cascade (L2=0015, L5=0016, L6=0017 ; versions L1..L7 = v2.67.0..v2.73.0). Branche mergée avec `origin/main` (conflits résolus dans `CHANGELOG.md`/`app/__init__.py`/`pyproject.toml`, `models.py`/`base.html` auto-mergés proprement).
- Commits sur `feat/journal-bugs-observabilite` : `a561817` (Lot 1) puis `385a19c` (merge origin/main). **Suite complète 448 passed** (incluant `test_alembic_no_drift.py` vérifiant la chaîne 0001..0012→0013_product_invoicing→0016_error_logs_observability sans dérive), ruff 0, compileall propre.
- **Pas de vérification visuelle navigateur** : app nécessite MariaDB (docker-compose) et des fichiers `.env.db`/`.env.migrate` absents localement → non tentée (aurait nécessité de fabriquer des secrets). Confiance dans le rendu basée sur : tests d'intégration TestClient (200 réels, Jinja rendu sans erreur) + revue manuelle du diff de template.
- **Prochaine étape** : Lot 2 (fingerprint + `error_log_occurrences`, modèle recommandé Opus 4.8/effort élevé) — attend le GO du PO.

## Mise a jour Claude - 2026-07-09 - Vague 3 : ZÉRO transaction en présentation (v2.66.1)
- Campagne « vague 3 » (solo). Branche `refactor/vague3-transactions` depuis origin/main @ `61aa9be` (v2.65.0). But : déplacer TOUT `commit()`/`rollback()` de `app/web/routes/` + `app/api/routes/` (départ **21 commit / 4 rollback**) vers des cas d'usage `app/application/`, sortir la décision transactionnelle du domaine (`product_save.py`), verrouiller par sentinelle CI. Refactor **iso-fonctionnel** strict.
- **ARCHITECTURE CIBLE ATTEINTE** : plus aucun `commit()`/`rollback()` en présentation (allowlist sentinelle = **∅**). Toute transaction vit en `app/application/`, hors 4 exceptions d'infra documentées : `core/uow.py` (le pattern `transaction()`), `main.py` (job démarrage + synchro miroir), `core/logging.py` (purge journaux), `domain/public_mirror.py` (moteur synchro miroir).
- **Verrou CI** : `tests/test_architecture_garde_fous.py` (sentinelle allowlist fichier→(commit,rollback), ne peut que décroître, cible ∅) + `tests/test_module_shadowing_guard.py` (anti-shadowing, PR #28).
- Lots (1 commit + bump par lot ; PR #30 cumulative) : L0/L1 sentinelles ; L2 API product/users ; L3 API mobile fin-fab+logistique (contrat APK figé — succès partiels/erreurs-HTTP200/rollbacks conditionnels reproduits ; réutilise `finaliser_bon_livraison`) ; L4 API serial ; L5 web+api quality/settings(Fiche Client)/admin (+ `_selected_category` migré présentation→`application/catalogue`, `category_selection.py` SUPPRIMÉ) ; L6 `product_save.py` (persist ne commit plus, **flush FINAL ajouté** car session test `autoflush=False`, no-op en prod ; nouveau `application/product/enregistrer_produit`).
- **Style transactionnel** : raw `commit()`/`rollback()` transplanté verbatim dans les cas d'usage (convention maison 20:1 vs `transaction()`), PAS le contextmanager — préserve la sémantique d'erreur EXACTE (le vrai risque des routes mobiles).
- **Nouveaux paquets application** : `qualite/` (enregistrer_controles + _mobile + historique), `settings/clients.py`, `catalogue/selection_categorie.py`, `serials/administration.py`, `logistique/champs_logistique_mobile.py`, `manufacturing/fin_fabrication_mobile.py`, `product/sauvegarde.py`, `raccourcis.enregistrer_vue_rapide`.
- **Preuve « routes figées »** : ⚠️ `effective_route_contexts()` (suggéré par la fiche) NON fiable ici (FastAPI 0.138) — retourne des routes FANTÔMES via un état global partagé entre worktrees du même venv. **Méthode retenue = diff des décorateurs `@router` source** : 134 décorateurs identiques à la base → aucune route touchée (par construction : que des corps + déplacements de helpers).
- **Merge** : origin/main a avancé pendant la campagne à v2.66.0 (PR #31 facturation, additive). Mergé dans la branche : SEULS conflits = CHANGELOG/version (aucun conflit de code). Facturation committe déjà en `application/facturation/marquer_facture.py` (route sans commit) → sentinelle ∅ préservée. Version finale **2.66.1**.
- Tests : suite complète **verte** (testcontainers MariaDB) à chaque lot + sur l'état mergé ; ruff 0. **PR #30 ouverte, le PO merge.**

## Mise a jour Claude - 2026-07-08 - Mission M4 : découpage repositories quality/product_query (v2.62.4)
- Campagne « éclatement god files » (M4). Branche `refactor/repositories-split` depuis main courant (M2+M3 déjà mergés). But : ramener les gros repositories ≤ ~500 L SANS toucher aux consommateurs (façades de ré-export).
- `quality.py` (955 L) → façade + `quality_controls.py` (QualityControlRepository + sérialisation, 321) + `quality_rule_scopes.py` (mixin portée : target-keys/descripteur/filtre, 246) + `quality_rules.py` (QualityControlRuleRepository lecture/CRUD/PDF/plan, 462). ⚠️ Les classmethods/staticmethods très appelées à l'extérieur (`quality_plan`, `*_target_key`, `step_groups`, `merge_step_details`, `result_from_plan`, `_step_order/_step_name`) restent accessibles via `QualityControlRuleRepository` par **composition de mixins** (héritage). `default_rules`/`_rule_dict` passés staticmethod→classmethod pour référencer les clés via `cls`.
- `product_query.py` (878 L) → façade recomposant `ProductQueryMixin(ProductSearchQueryMixin, ProductQualityListsMixin)` + `product_query_base.py` (primitives partagées `_count`/`_reference_text_match`/`_active_search_criteria`/`_quality_list_criteria`/`_quality_join`, 130) + search (409) + quality_lists (412). Les 2 mixins thématiques héritent de la base.
- **0 fichier consommateur modifié**, `__init__.py` inchangé, aucun `isinstance`/import dynamique. Suite complète **421 passed / 1 skipped** (conteneur MariaDB), ruff baseline 4. Déplacement PUR (aucune réécriture SQL).
- **Vague 2** : quand les imports consommateurs seront basculés vers les nouveaux modules, les façades `quality.py`/`product_query.py` pourront être supprimées.

## Mise a jour Claude - 2026-07-08 - Mission M2 : couche application logistique/fin de fab (v2.62.3)
- Campagne « éclatement god files » (4 missions parallèles depuis origin/main @ 50acf90). M2 = branche `refactor/web-application-logistique`. But : sortir les transactions des routes (SKILL §10) via une couche `app/application/`.
- **Nouveau pattern `app/application/` (couche des cas d'usage)** : 1 fichier = 1 cas d'usage au nom métier explicite ; le use-case reçoit la `Session` (injectée par la route) et **porte le `commit()`/`rollback()`** ; les repositories ne committent jamais ; la route ne fait que présentation (parsing form, CSRF, `require_web_user`, appel du use-case, redirect/message). Plus simple que `app/integrations/` (pas d'interface, pas de `BaseService`).
- Fait : `app/application/logistique/` (expedier_produits, bons_livraison [finaliser/supprimer], bundles [supprimer/tracer étiquette], champs_logistique [appliquer_et_valider + enregistrer]) et `app/application/manufacturing/` (valider_fiches, entree_stock [mettre_en_stock + creer_bundle_fin_fab], fiches [supprimer], champs_fabrication). **`logistique.py` 758→516 L et `manufacturing.py` 579→314 L, tous deux à 0 commit/0 rollback.**
- `app/web/routes/common.py` SUPPRIMÉ (nom vague §14) → éclaté en `routing.py` (redirect_to, filter_int), `access_control.py` (require_web_user + redirection login), `category_selection.py`, `public_sheet_preview.py`, `rules_context.py`. `attach_reference_labels` → `app/application/reference_labels.py` (helper de données ; déplacé aussi pour casser un cycle d'import application→présentation).
- Compromis assumé : les fonctions d'application des champs reçoivent le `form` (mapping lecture seule) pour éviter de pré-extraire des dizaines de clés dynamiques — documenté dans les docstrings.
- Tests : suite complète **397 passed** ; ruff baseline 4 inchangé ; nouveaux tests unitaires de use-cases + intégration `/logistique/ship`. Aucune migration, aucune dépendance, iso-fonctionnel strict.
- **Dette VAGUE 2 (réutiliser CE pattern)** : ~45 `commit()` restants dans les AUTRES routes (admin, settings, users, sav, serial, quality web, auth) → créer les use-cases correspondants dans `app/application/<domaine>/`. `app/domain/models.py` (ORM sous domain) volontairement non traité. Règles métier côté templates/JS jamais auditées.

## Mise a jour Codex - 2026-07-08 - Mission M3 decoupage API mobile (v2.62.2)
- Branche `refactor/api-mobile-split`, commits locaux M3 : L0 `d9a968b`, L1 `5f99759`, L2 `33421d6`, L3 `21c9ae6` ; push GitHub bloque par politique d'escalade tant que la publication externe n'est pas explicitement revalidee apres avertissement de risque.
- `app/api/routes/mobile.py` supprime et remplace par le paquet `app/api/routes/mobile/` : `dashboard.py`, `manufacturing.py`, `manufacturing_payload.py`, `logistique.py`, `payload_fields.py`, `__init__.py`. Aucun fichier du paquet ne depasse 350 lignes.
- `app/api/routes/helpers.py` renomme/splitte en `mobile_payloads.py` (payloads/role mobile) et `request_parsing.py` (parsing JSON/CSV/form). Imports mis a jour uniquement dans `app/api/routes/*`.
- Contrat mobile preserve : comparaison routeur ancien/nouveau identique (9 routes methode/chemin/nom/ordre) + test `tests/test_api_mobile_split.py` ajoute.
- Validation locale finale apres merge `origin/main` v2.62.1 : `pytest tests -q` = 413 passed ; `ruff check .` = baseline historique 4 erreurs dans `docs/build_*`, aucune nouvelle erreur dans `app/api/routes`. Version rebump M3 : 2.62.2.
- PR M3 ouverte : https://github.com/Nyulga/Python-QR-Code/pull/17 (draft). Conflits CHANGELOG/version avec main v2.62.1 resolus localement par merge + rebump 2.62.2 ; push/CI GitHub a verifier ensuite.

## Mise a jour Claude - 2026-07-06 - Fix flaky 429 de la suite pytest (v2.57.1)
- Branche `fix/tests-rate-guard-reset` (depuis origin/main v2.57.0). Probleme preexistant sur main : en suite complete (~388 tests, ~8 min), 2 tests echouaient en 429 au login mobile alors qu'ils passent isolement (`test_mobile_resolve_token::test_resolve_token_success`, `test_product_save_route_wiring::test_mobile_product_save_builds_normalized_command`).
- Cause racine : `_login_guard` (LoginRateGuard) est instancie au niveau module dans `app/api/routes/auth.py` et `app/web/routes/auth.py` -> fenetre glissante en memoire de process partagee par toute la suite. `allow()` est appele AVANT la verification des identifiants, donc les logins REUSSIS comptent aussi ; avec l'IP unique du TestClient (127.0.0.1), la limite `login_ip_attempts_per_window=20` / 300 s finit par bloquer les logins legitimes des tests suivants.
- Correctif TESTS UNIQUEMENT : fixture autouse `_fresh_login_guard` dans `tests/conftest.py` qui substitue par monkeypatch un guard vierge (seuils de prod) a chaque test — meme idiome que `tight_guard` de `test_login_ratelimit.py`. Les autouse s'executent avant les fixtures explicites, donc `tight_guard` garde la priorite dans ses tests. AUCUN changement dans `app/` ni dans la config par defaut.
- A savoir : d'autres limiteurs vivent aussi au niveau module (`product_limiter` dans `app/api/routes/product.py` et `app/public_main.py`, `sav_limiter` dans `app/web/routes/sav.py`) ; seuils plus larges, pas de flakiness observee a ce jour — a traiter pareil si un cas apparait.
- Validation : ruff OK ; 23 tests rate-limit/ex-flaky verts en cible ; suite complete `pytest tests -q` -> 377 passed, 0 failed en 8 min 08 (les 2 ex-flaky inclus).

## Mise a jour Claude - 2026-07-06 - Socle DORMANT hub integrations (v2.58.0)
- Mission PO "integration-readiness" : preparer le futur hub d'integrations (TopBox, Avery, transporteurs, ERP/CRM) SANS connecteur reel, SANS reseau, SANS migration, SANS impact release. Reference : SKILL.md racine.
- Branche `feature/integration-readiness-foundation` creee depuis origin/main `050239e` (v2.56.0). Regle PO : c'est MAIN qui merge ; aucun commit direct sur main.
- Config (app/core/config.py) : 7 drapeaux APSYS_INTEGRATIONS_ENABLED / APSYS_INTEGRATION_WORKER_ENABLED / APSYS_INTEGRATION_GATEWAY_ENABLED / APSYS_TOPBOX_ENABLED / APSYS_TOPBOX_MODE / APSYS_AVERY_ENABLED / APSYS_AVERY_MODE, TOUS false/"disabled" par defaut. Modes en chaine brute cote core (le core ne depend PAS du module) ; validation stricte via IntegrationMode dans bootstrap. Documente dans .env.example (aucune URL reelle, aucun secret).
- Module `app/integrations/` (Clean Architecture legere + Ports & Adapters) : domain/enums.py (IntegrationProvider topbox|avery, IntegrationMode disabled|dry_run|sandbox|production, ProviderConnectionStatus disabled|not_configured|ready), domain/exceptions.py (IntegrationError, IntegrationConfigurationError, IntegrationDisabledError), application/ports/provider_status_port.py (Protocol runtime_checkable get_status), infrastructure/disabled_provider_adapter.py (statut disabled, zero reseau/secret, signature verrouillee), bootstrap.py (selection adapter ; GARDE release 1 : DisabledProviderAdapter dans TOUS les cas, meme drapeaux actives ; point d'extension commente pour les futurs TopBoxAdapter/AveryAdapter). Module branche NULLE PART dans app.main (dormant, __init__ sans import).
- Docs : docs/integrations/architecture.md (hub, coeur/worker futur/gateway future, fournisseurs jamais MariaDB direct, coeur jamais TopBox/Avery/HTTP, Inbox/Outbox = phase future SANS table aujourd'hui), security-principles.md (pas d'Internet->intranet, sortant privilegie, signature/anti-rejeu/rate-limit si webhook impose, secrets hors Git, moindre privilege, dry_run->sandbox->production obligatoire), future-providers.md + app/integrations/README.md (interdiction d'API reelle sans mission dediee ; jamais d'appel fournisseur depuis une route ou un repository).
- Tests tests/test_integrations_foundation.py (11 verts) : defauts surs, .env.example verrouille, adapter disabled sans secret, aucune activite socket/DNS (monkeypatch socket), bootstrap neutre (y compris drapeaux actives), mode invalide -> IntegrationConfigurationError, garde AST (httpx/requests/aiohttp/urllib/http/socket/ssl interdits dans tout le module ; + fastapi/sqlalchemy/docker/pydantic/app.core interdits dans domain+application), import app.main OK. Ruff OK.
- Suite complete : 386 passed / 2 failed — MAIS echec PREEXISTANT prouve (les 2 memes tests echouent aussi en ignorant le nouveau fichier de tests) : test_mobile_resolve_token::test_resolve_token_success et test_product_save_route_wiring::test_mobile_product_save_builds_normalized_command recoivent 429 du rate limiter login (fenetre 300 s partagee in-process quand la suite complete depasse ~8 min). Les 2 passent isolement. NON corrige (hors perimetre mission : interdiction de toucher les flux existants) — a traiter dans un lot dedie (reset du garde de rate limit entre tests).
- AUCUNE migration Alembic, aucune dependance ajoutee, aucune route/webhook/worker/port Docker. Versions : pyproject + app/__init__ + CHANGELOG -> 2.58.0 (2.57.0 initialement, REBUMPE apres collision : main a pris 2.57.0 le 2026-07-06 avec le fix logistique `24fb7d4` ; origin/main merge dans la branche, seul conflit = CHANGELOG, resolu en empilant 2.58.0 au-dessus de 2.57.0).
- PR ouverte : https://github.com/Nyulga/Python-QR-Code/pull/13 (base main). CI : jobs securite (bandit/trivy/gitleaks/pip-audit) VERTS ; lint-and-test ROUGE a cause des 429 preexistants ci-dessus — main est ROUGE pareil depuis v2.55.0 (3 runs failure le 2026-07-06, verts le 03/07) ; en CI (~47 s) tous les logins de la suite tombent dans la meme fenetre 300 s. Fix en cours sur branche dediee `fix/tests-rate-guard-reset` (chip/session separee).
- Prochaine action exacte : MAIN merge la PR #13 (apres ou avant le fix rate-guard, en connaissance du rouge preexistant) ; la future mission "Hub" branchera les connecteurs reels dans bootstrap.py sans toucher au domaine metier.

## Mise a jour Codex - 2026-07-02 - Transfert C18 vers Claude mobile
- Declencheur : demande PO de transferer a Claude mobile les nouvelles precisions de Claude sur les ajouts visuels.
- Source lue : `docs/ai/CANAL_AUDIT_POUR_CODEX.md` section Lot C18 + `docs/design/mobile-app/SPECS_VISUELLES_LOT_C18.md`.
- Decision : creation du lot mobile `M22` dans le handoff et la mission, pour appliquer tabbar/tokens/logistique-bundle-stock cote APK native Kotlin.
- Garde-fous M22 : purement visuel ; aucun renommage d'onglets avant arbitrage PO ; aucune modification navigation, endpoint, payload ou workflow ; erreurs metier toujours visibles.
- Priorite : non bloquant RC, a placer apres M16 ou apres les lots payloads selon urgence terrain.
- Prochaine action : Claude mobile planifie M22 ; Codex verifie la coherence visuelle/fonctionnelle quand Claude le declare livre.
## Mise a jour Codex - 2026-07-02 - Transfert lots APK restants vers Claude
- Declencheur : decision PO de transferer a Claude tous les lots de code restants de l'application mobile native Kotlin.
- Decision : Claude reprend `mobile-android/` pour M16, M21, M17, M18, M19 et M20 ; Codex ne code plus ces lots sauf redemande explicite.
- Role Codex conserve : verification finale de coherence SOLID, contrats API, Alembic, builds/signatures APK, docs recette et GO/NO-GO.
- Nouveau livrable : `docs/ai/HANDOFF_CLAUDE_LOTS_APK_RESTANTS.md` detaille les lots transferes, l'ordre recommande, les garde-fous et les preuves attendues.
- Mission mise a jour : `docs/ai/MISSION_PROD_APK_SOLID_CODEX_CLAUDE.md` indique maintenant Claude comme pilote des lots APK restants.
- Canal mis a jour : `docs/ai/CODEX_TO_CLAUDE.md` precise les preuves que Claude doit laisser dans `CANAL_AUDIT_POUR_CODEX.md` apres chaque lot.
- Verrou souple mis a jour : `docs/ai/SESSIONS_IA_SYNC.md` place `mobile-android/` chez Claude Mobile APK, avec revue finale Codex.
- Garde-fou principal : M20 References reste bloque tant que C15-bis backend n'est pas confirme ; ne pas livrer une APK exigeant `reference_id` avant backend reel.
- Avancement estime au transfert : SOLID mobile environ 41 %, APK prod environ 83 %, produit final environ 74 %.
- Prochaine action exacte : Claude commence M16 ; Codex relit quand Claude declare un lot termine.
## Mise a jour Claude - 2026-07-01 - Lot 4a campagne References : referentiel CRUD references (v2.31.0)
- Branche `feat/references-sous-ensemble`, commit `0fc97830` (suite Lots 2-3). NON pousse. AUCUNE migration (routes/service/template/repo).
- CRUD references dans l'accordeon referentiel (create.html) : sous chaque sous-ensemble, bloc <details> (CSP-safe, ADDITIF - chips existantes intactes) pour ajouter/renommer(code+designation)/archiver/supprimer.
- Backend : ReferenceRepository.by_category_map (bulk) ; resolve_rules_family_context(+references_repo) expose references_by_category ; ProductCatalogService(+references opt) save_product_references / delete_product_reference / set_reference_active ; routes referentiel.py POST /products/references (+/delete +/archive) ; product.py cable ReferenceRepository dans la route create. Suppression bloquee si ref portee (produit/champ/regle) via config_count.
- VERIF : import app.main OK, create.html COMPILE via templates.env (syntaxe+filtres), test_reference_catalog_service (3) + 17 tests references verts, ruff OK. ATTENTION : PAS de verif VISUELLE navigateur (pas d'instance) -> rendu du bloc a valider en preview.
- RESTE Lot 4b (le risque) : cascade Famille->Sous-ens->Reference au scan/affectation, reference_id OBLIGATOIRE, designation lecture seule, STOCKER product.reference_id (product_write) + PASSER product.reference_id aux resolveurs (l'engine Lot 3 attend ca). Puis Lot 5 (fiches+miroir), 6 (recherche), 7 (mobile Codex C15), 8 (doc+PR).

## Mise a jour Claude - 2026-07-01 - Lot 3 campagne References : portee QC/perso par reference (v2.31.0)
- Branche `feat/references-sous-ensemble` (suite Lot 2). 2 commits : `506b5e53` (champs perso) + `ca828ad3` (regles QC). NON pousse (1 PR en fin de campagne).
- Design BACKWARD-SAFE : un champ/regle scope reference porte AUSSI son category_id/sous_ensemble_id parent -> vues globales (category_id IS NULL) inchangees ; toutes les lignes existantes ont reference_id NULL -> comportement historique preserve PAR CONSTRUCTION.
- Champs perso : `product_custom_fields.reference_id` (migration 0006) + resolveur 3 niveaux (global/sous-ensemble/reference) dans ProductFieldRepository (active_fields / active_specific_fields / required_fields / missing_required_labels / add gagnent reference_id defaut None).
- Regles QC : `quality_control_rules.reference_id` (migration 0007) + scope "reference:" dans QualityControlRuleRepository (target_key/descriptor/filtre ; active_for_product_ids + reference_id). BUG attrape : une regle reference fuyait dans la requete sous-ensemble via le fallback legacy product_name (la regle ref porte le product_name du parent) -> reference_id IS NULL impose a TOUS les niveaux non-reference.
- ReferenceRepository.delete_unused bloque aussi si des champs OU regles pointent la reference (config_count). Regle Q1 : pas de perte silencieuse.
- Tests : ~17 verts portee reference + 27 non-regression (product_save_service, quality_*, mobile_logistique) + 2x test_alembic_no_drift MariaDB (0006 & 0007, parite 1er coup). Ruff OK. Tete Alembic unique 0007->0006->0005->0003.
- RESTE : Lot 4 (referentiel CRUD admin + cascade saisie Famille->Sous-ens->Reference OBLIGATOIRE + designation lecture seule ; + CABLER les callers pour passer product.reference_id aux resolveurs -- l'engine est pret mais pas encore alimente), Lot 5 (fiches interne+publique + migration miroir), Lot 6 (recherche/tri/filtre), Lot 7 (contrat mobile Codex, deja pre-redige C15), Lot 8 (doc+PR).

## Mise a jour Codex - 2026-07-01 - APK v0.9.49 refactor dialogues batch/QC
- Declencheur : poursuite du lot M15 du refactor SOLID mobile.
- Perimetre : `mobile-android/` + docs Codex. Aucun fichier backend modifie/stage par Codex.
- Changement principal : creation de `ui/BatchDialogPresenter.kt` et `ui/QualityFlowDialogPresenter.kt` pour sortir les dialogues batch/QC specialises de `MainActivity.kt`.
- Dialogues delegues : produits non disponibles, numeros ecartes, affectation terminee, issue QC par lot, choix de statut/emplacement du lot, lot termine.
- Compatibilite : textes, libelles de boutons, callbacks, endpoints et payloads inchanges.
- Version APK : `versionName 0.9.49`, `versionCode 59`.
- Validation : `compileIntranetReleaseKotlin` OK ; `assembleIntranetRelease` OK ; `assembleUltraDebug` OK ; `aapt` OK sur les deux APK ; `apksigner verify` OK v1/v2 sur les deux APK.
- Pack APK mis a jour : `docs/ai/PACK_APK_RECETTE_TERRAIN_2026-07-01.md` avec nouveaux SHA256 0.9.49.
- Avancement estime : SOLID mobile environ 41 %, APK prod environ 83 %, produit final environ 74 %.
- Prochaine action exacte : lot M16, extraire le rendu de la liste de scans et du tableau serials, ou attendre spec Claude references/designations.
## Mise a jour Claude - 2026-07-01 - Lot 2 campagne References : socle donnees (v2.31.0) committe local
- Branche `feat/references-sous-ensemble` (depuis origin/main). Commit `8d6831df`. **NON pousse** : campagne = 1 seule PR a la fin (Lots 2-8 sur cette branche), pas 1 PR par lot.
- Modele Reference + table `product_references` (id, sous_ensemble_id FK CASCADE, family_id FK SET NULL, code UNIQUE global, designation, is_active, sort_order) + `Serial_Number.reference_id` (nullable, FK SET NULL). Migration `0005_add_product_references` (additive, reversible ; PRINCIPALE seule, miroir repousse au Lot 5 ; tete Alembic unique 0005->0003).
- ReferenceRepository (SQL portable, testable SQLite) : list_for_sous_ensemble (actives/archivees), by_code/by_id, add (code unique global, family_id deduit du sous-ensemble), update (renommage+garde unicite), set_active (archivage), delete_unused (bloquee si utilisee).
- Tests : 8 verts = test_reference_repository (7 SQLite) + test_alembic_no_drift (1 MariaDB : upgrade head + alembic check = 0 derive, parite au 1er coup). Ruff OK. Perimetre : 5 modifs + 3 nouveaux, zero docs/uv.lock.
- RESTE campagne : Lot 3 (portee QC prod + perso au niveau reference + backfill 1 ref/defaut par sous-ensemble), Lot 4 (referentiel CRUD admin + cascade saisie Famille->Sous-ens->Reference, reference obligatoire, designation lecture seule), Lot 5 (fiches interne+publique + migration miroir), Lot 6 (recherche/tri/filtre), Lot 7 (contrat mobile Codex), Lot 8 (doc+PR).

## Mise a jour Codex - 2026-07-01 - Decoupage SOLID v2 Codex/Claude
- Declencheur : demande PO de decouper le travail entre Codex et Claude pour le refactor SOLID.
- Fichier mission mis a jour : `docs/ai/MISSION_PROD_APK_SOLID_CODEX_CLAUDE.md`.
- Decision : Codex garde `mobile-android/` et les lots Kotlin natifs M15/M16 en priorite ; Claude garde contrats API/backend, tests Python, recette et specs visuelles C15-C20.
- Blocage volontaire : ne pas decouper `ApsysApi.kt`/DTOs avant clarification du contrat references/designations par Claude.
- Regle anti-collision : pas de `git add -A`, staging cible ; Claude ne modifie pas `mobile-android/`, Codex ne committe pas backend/migrations.
- Avancement de reference : SOLID mobile environ 39 %, APK prod environ 82 %, produit final environ 73 %.
- Prochaine action exacte Codex : lot M15, extraire les dialogues batch/QC specialises restants si le PO demande de continuer le refactor.

## Mise a jour Codex - 2026-07-01 - APK v0.9.48 refactor dialogues action UI
- Declencheur : poursuite du refactor SOLID mobile sans backend.
- Perimetre : `mobile-android/` + docs Codex. Aucun fichier backend modifie/stage par Codex.
- Changement principal : creation de `ui/ActionDialogPresenter.kt` et du modele `ActionChoice` pour sortir plusieurs dialogues simples de `MainActivity.kt`.
- Dialogues delegues : passage en stock apres QC OK, action secondaire de lot, quitter le lot, helper `confirmAction`, vider la liste de scans.
- Compatibilite : textes, libelles de boutons, callbacks, endpoints et payloads inchanges.
- Version APK : `versionName 0.9.48`, `versionCode 58`.
- Validation : `compileIntranetReleaseKotlin` OK ; `assembleIntranetRelease` OK ; `assembleUltraDebug` OK ; `aapt` OK sur les deux APK ; `apksigner verify` OK v1/v2 sur les deux APK.
- Pack APK mis a jour : `docs/ai/PACK_APK_RECETTE_TERRAIN_2026-07-01.md` avec nouveaux SHA256 0.9.48.
- Prochaine action exacte : continuer l'extraction des dialogues batch/QC specialises ou attendre les retours recette telephone.

## Mise a jour Claude - 2026-07-01 - Lot 1 campagne References : avertissement reecriture QC integre (v2.30.0)
- Contexte : nouvelle campagne PO "references/designations" = intercaler un 3e niveau (Produit/famille -> Sous-ensemble -> REFERENCE -> n. serie). Sur demande PO, le Lot 1 = integrer d'abord la DEMANDE_INTEGRATION_BACKEND_QC (avertissement reecriture QC mobile), AVANT le socle references.
- Branche `feat/mobile-qc-overwrite-warning` depuis origin/main (2.27.2). Commit `ac565ce9`, POUSSEE. PR a ouvrir : https://github.com/Nyulga/Python-QR-Code/pull/new/feat/mobile-qc-overwrite-warning (gh non authentifie).
- Version : collision evitee. 2.28.0->2.29.1 sont pris par `feat/batch-specific-sheet-fields` (non mergee) -> QC-warning saute a **2.30.0** ; references a venir = 2.31.0.
- Code (delta strictement identique au code prepare/teste dans le banc ; marqueurs commentaires v2.29.0 -> v2.30.0) : quality_details.py (fonction pure quality_overwrite_reason + _ADVANCED_STATUSES), api/routes/product.py (scan/check expose warn_quality_overwrite:bool + warn_quality_reason:str, retrocompat), api/routes/quality.py (quality/save logue action controle_qualite_reecriture). AUCUNE migration.
- Tests : 27 verts = test_quality_overwrite (6 pur) + test_mobile_workflows (19 SQLite) + test_mobile_quality_save_mariadb (2 MariaDB testcontainers). Ruff OK. test_mobile_resolve_token EXCLU (LOT 4, hors perimetre).
- Perimetre commit : 6 modifs + 3 tests, ZERO docs/ai/ ni uv.lock (pas de git add -A).
- APK : Codex a livre le dialogue natif (0.9.45/0.9.46) puis l'a refactore (0.9.47, QualityOverwriteWarningPresenter.kt) -> branche sur ce drapeau, debloque des que ce commit est merge+deploye.
- RESTE campagne references (Lots 2-8) : table `references` (id + FK sous_ensemble_id + FK family_id, code, designation TEXTE clair saisi ADMIN lecture-seule operateur, is_active) ; `Serial_Number.reference_id` OBLIGATOIRE a l'affectation ; QC prod + perso portee DESCENDUE au niveau REFERENCE (1 ref/defaut par sous-ens en migration) ; renommage libre ; suppression BLOQUEE si utilisee + archivage is_active ; reference+designation OBLIGATOIRES fiche interne+publique (miroir) ; recherche/tri/filtre ; migration 0005 (principale+miroir) ; contrat mobile Codex (cascade Famille->Sous-ens->Reference). Etiquettes L6008 INCHANGEES.

## Mise a jour Codex - 2026-07-01 - APK v0.9.47 refactor presentation QC
- Declencheur : demande utilisateur de continuer sans toucher au backend.
- Perimetre : `mobile-android/` + docs Codex. Aucun fichier backend modifie/stage par Codex.
- Changement principal : creation de `ui/QualityOverwriteWarningPresenter.kt` et du modele `QualityOverwriteWarning` pour sortir l'AlertDialog de reecriture QC de `MainActivity.kt`.
- Compatibilite : texte du dialogue, boutons, source de verite serveur et flux scan simple/lot inchanges ; aucun endpoint ni payload modifie.
- Version APK : `versionName 0.9.47`, `versionCode 57`.
- Validation : `compileIntranetReleaseKotlin` OK ; `assembleIntranetRelease` OK ; `assembleUltraDebug` OK ; `aapt` OK sur les deux APK ; `apksigner verify` OK v1/v2 sur les deux APK.
- Pack APK mis a jour : `docs/ai/PACK_APK_RECETTE_TERRAIN_2026-07-01.md` avec nouveaux SHA256 0.9.47.
- Prochaine action exacte : attendre le commit backend Claude v2.29.0 ou les retours de recette telephone ; sinon poursuivre un lot SOLID mobile de taille similaire.

## Mise a jour Codex - 2026-07-01 - Pack APK recette terrain v0.9.46
- Declencheur : poursuite du Lot M1 apres redecoupage Claude/Codex.
- Livrable : `docs/ai/PACK_APK_RECETTE_TERRAIN_2026-07-01.md`.
- APK intranet : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`, package `com.apsystech.qrscanner`, version `0.9.46` / `56`, SHA256 `F0FDB1C1EFA30EE46A318E7F649B47807BBD1CE5E24EDE4D36AD74B7D71C9859`.
- APK ultra-debug : `mobile-android/app/build/outputs/apk/ultraDebug/app-ultraDebug.apk`, package `com.apsystech.qrscanner.ultradebug`, version `0.9.46-ultra-debug` / `56`, SHA256 `2C90367E59DE716FF0B584E3B9689D1CCFF93649ECD30A5BDB817B01E4E8AE4F`.
- Validation : `assembleIntranetRelease` OK ; `assembleUltraDebug` OK ; `aapt` OK sur les deux APK ; `apksigner verify` OK v1/v2 sur les deux APK.
- Limite : pas de generation `release` HTTPS sans URL prod definitive ; pas de test telephone reel dans cette session.
- Prochaine action exacte : attendre commit/deploiement backend Claude v2.29.0 puis jouer la recette terrain.

## Mise a jour Codex - 2026-07-01 - Redecoupage Claude/Codex prod APK
- Declencheur : demande utilisateur de redecouper les taches avec Claude si utile.
- Livrable : `docs/ai/MISSION_PARTAGEE_PROD_APK_CLAUDE_CODEX.md`.
- Decision : Claude pilote l'integration backend v2.29.0 Option B et la mise a jour recette/GO-NO-GO ; Codex garde l'APK native Kotlin, le pack de recette, les corrections terrain APK et la suite SOLID apres RC.
- Contraintes rappelees : Codex ne committe pas les fichiers backend WIP ; Claude ne touche pas `mobile-android/` sans coordination ; staging Git cible uniquement.
- Etat de reference : APK `0.9.46` / `56`, commits `88c8ff8f` et `e3414a60`; backend v2.29.0 reste a committer par l'instance socle.
- Prochaine action exacte : attendre le hash backend Claude ou preparer le pack APK de recette si le PO veut installer/tester tout de suite.

## Mise a jour Codex - 2026-07-01 - APK v0.9.46 alignement visuel accueil Lot D
- Declencheur : Claude a livre l'audit visuel Lot D avec ecarts P0/P1 sur l'accueil APK vs maquette.
- Perimetre : `mobile-android/` + docs de coordination Codex. Aucun backend, aucune migration, aucun contrat API modifie.
- Changement principal : header accueil passe en navy uni, CTA scan en or uni, cartes KPI en rayon 18dp avec bordure et badges pastel/icones dediees.
- `HomeStatItem` porte maintenant les ressources de badge et d'icone ; `MainActivity.kt` garde la logique de rendu UI et les chiffres KPI en navy uniforme.
- Version APK : `versionName 0.9.46`, `versionCode 56`.
- Validation : `:app:compileIntranetReleaseKotlin` OK ; `:app:assembleIntranetRelease` OK ; `aapt` confirme 56 / 0.9.46 ; `apksigner verify` OK v1/v2 avec warnings META-INF non bloquants.
- Risque residuel : pas de capture device reelle dans cette session ; verification visuelle terrain recommandee.
- Prochain lot recommande : recette telephone avec backend v2.29.0 integre, puis poursuite SOLID ou correction fine des ecarts visuels restants si le PO les voit en main.
## Mise a jour Codex - 2026-07-01 - APK v0.9.45 avertissement reecriture QC
- Declencheur : Claude a finalise la preparation backend v2.29.0 Option B et demande l'integration APK des champs `warn_quality_overwrite` / `warn_quality_reason`.
- Perimetre : `mobile-android/` + docs de coordination Codex. Les fichiers backend Claude restent non committes par consigne PO ; `docs/ai/CANAL_AUDIT_POUR_CODEX.md` n'est pas modifie par Codex.
- Changement principal : `ScanCheckResponse` lit les deux nouveaux champs et `MainActivity.kt` affiche un dialogue natif avant d'ouvrir le controle qualite si le serveur signale un risque de reecriture.
- Scan par lot : les avertissements sont agreges en un seul dialogue avant le QC de lot, puis nettoyes quand le lot est reinitialise.
- Compatibilite : aucun endpoint ni payload modifie ; avec un serveur plus ancien les nouveaux champs restent a `false`/`null` et le comportement v0.9.44 est conserve.
- Version APK : `versionName 0.9.45`, `versionCode 55`.
- Validation : `:app:compileIntranetReleaseKotlin` OK ; `:app:assembleIntranetRelease` OK ; `aapt` confirme 55 / 0.9.45 ; `apksigner verify` OK v1/v2 avec warnings META-INF non bloquants ; `.venv\Scripts\python.exe -m pytest tests\test_mobile_workflows.py tests\test_quality_overwrite.py -q` -> 25 passed, 3 warnings non bloquants.
- Prochain lot recommande : test terrain sur telephone cible avec backend v2.29.0 committe/deploye par l'instance proprietaire, puis correction des ecarts visuels Lot D ou poursuite SOLID hors contrat.
## Mise a jour Codex - 2026-07-01 - APK v0.9.44 Lot B retours qualite batch
- Declencheur : Claude a termine le Lot A contrats backend mobiles et signale que les endpoints batch doivent afficher `message`, `errors` et `attention_serials`.
- Perimetre : `mobile-android/` + docs de coordination Codex. Les fichiers Claude (`CANAL_AUDIT_POUR_CODEX.md`, tests Python Lot A) ne sont pas modifies par Codex.
- Changement principal : `MobileQualityResponse` lit `attention_serials`, et `saveQuality` conserve le feedback du POST apres refresh du contexte qualite.
- Effet utilisateur : les retours de `quality/save` restent visibles sur l'ecran ou dans le dialogue de lot, au lieu d'etre perdus par le rechargement.
- Compatibilite : aucun endpoint ni payload modifie ; manufacturing affichait deja `message` + `errors`, bundle/ship testent deja `status == "ok"`.
- Version APK : `versionName 0.9.44`, `versionCode 54`.
- Validation : :app:compileIntranetReleaseKotlin OK en mode memoire reduite ; :app:assembleIntranetRelease OK en mode memoire reduite ; aapt confirme 54 / 0.9.44 ; apksigner verify OK v1/v2 avec warnings META-INF non bloquants. Tests Claude Lot A executes en lecture : .venv\\Scripts\\python.exe -m pytest tests\\test_mobile_resolve_token.py tests\\test_mobile_workflows.py -q -> 21 passed, 3 warnings non bloquants.
- Prochain lot recommande : attendre les eventuels retours de recette Claude ou continuer la stabilisation APK sans changement de contrat.
## Mise a jour Codex - 2026-07-01 - APK v0.9.43 SOLID lot 13 preparation actions logistique
- Demande utilisateur : Claude prend le Lot A contrats backend mobiles ; Codex avance sur ce qui est possible sans changer de contrat.
- Perimetre : `mobile-android/` + docs de coordination Codex. `docs/ai/CANAL_AUDIT_POUR_CODEX.md` et `tests/test_mobile_resolve_token.py` semblent etre du travail Claude et n'ont pas ete modifies par Codex.
- Changement principal : creation de `logistics/LogisticsActionPreparer.kt`.
- Role du preparateur : centraliser les validations locales communes aux actions bundle/expedition (lot non vide, numero de commande, nettoyage champs, client connu) hors de `MainActivity.kt`.
- Compatibilite : memes messages de blocage et memes payloads `serials`, `order_number`, `system_fields`, `custom_fields`, `items` qu'en v0.9.42.
- Version APK : `versionName 0.9.43`, `versionCode 53`.
- Validation : :app:compileIntranetReleaseKotlin OK en mode memoire reduite apres relance timeout ; :app:assembleIntranetRelease OK en mode memoire reduite ; aapt confirme 53 / 0.9.43 ; apksigner verify OK v1/v2 avec warnings META-INF non bloquants.
- Limite tests : pas d'ajout de tests JVM car JUnit n'est pas declare/present dans le cache Gradle offline.
- Prochain lot SOLID recommande : attendre le retour Claude Lot A avant de toucher aux contrats ; sinon continuer des extractions internes sans effet API.
## Mise a jour Codex - 2026-07-01 - APK v0.9.42 SOLID lot 12 payloads champs/logistique
- Demande utilisateur : continuer la revision mobile en respectant `SKILL.md`, par lots SOLID progressifs et sans regression fonctionnelle.
- Verification Claude : `CANAL_AUDIT_POUR_CODEX.md` ne contient pas de nouvelle mission APK non traitee ; QR opaque, statuts v2.23+ et champs specifiques par serial sont deja cables cote Android.
- Perimetre : `mobile-android/` + docs de coordination. Aucun changement backend, aucune migration, aucun contrat API modifie.
- Changement principal : creation de `customfields/CustomFieldPayloadBuilder.kt` et `logistics/LogisticsPayloadBuilder.kt`.
- Role des builders : sortir de `MainActivity.kt` la preparation des maps `custom_fields`, la fusion lot/ligne et la creation des `MobileLogisticsItem`.
- Compatibilite : memes payloads qu'en v0.9.41 ; la logistique garde la priorite champs produit > champs lot, la fabrication conserve les champs de ligne meme vides pour validation serveur.
- Version APK : `versionName 0.9.42`, `versionCode 52`.
- Validation : :app:compileIntranetReleaseKotlin OK en mode memoire reduite ; :app:assembleIntranetRelease OK en mode memoire reduite ; aapt confirme 52 / 0.9.42 ; apksigner verify OK v1/v2 avec warnings META-INF non bloquants.
- Limite tests : pas d'ajout de tests JVM car JUnit n'est pas declare/present dans le cache Gradle offline.
- APK : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk` apres build.
- Prochain lot SOLID recommande : extraire un workflow de lot production/logistique ou preparer les tests JVM des modules purs (`scan`, `demo`, `api`, `storage`, `format`, `customfields`, `logistics`).
## Mise a jour Codex - 2026-07-01 - APK v0.9.41 SOLID lot 11 formats date mobile
- Demande utilisateur : continuer la revision mobile en respectant `SKILL.md`, par lots SOLID progressifs et sans regression fonctionnelle.
- Perimetre : `mobile-android/` + docs de coordination. Aucun changement backend, aucune migration, aucun contrat API modifie.
- Changement principal : creation de `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/format/MobileDateFormatter.kt`.
- Role du formatter : centraliser `timestampForCsv`, `todayForProduct` et `fileTimestamp` hors de `MainActivity.kt` avec les memes patterns historiques.
- `MainActivity.kt` ne depend plus directement de `SimpleDateFormat`, `Date` ni `Locale`.
- Version APK : `versionName 0.9.41`, `versionCode 51`.
- Validation : `:app:compileIntranetReleaseKotlin` OK en mode memoire reduite apres correction import `Locale` ; `:app:assembleIntranetRelease` OK en mode memoire reduite ; `aapt` confirme 51 / 0.9.41 ; `apksigner verify` OK v1/v2 avec warnings META-INF non bloquants.
- Limite tests : pas d'ajout de tests JVM car JUnit n'est pas declare/present dans le cache Gradle offline.
- APK : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- Prochain lot SOLID recommande : extraire un service de workflow de lot production/logistique ou preparer les tests JVM des modules `scan`, `demo`, `api`, `storage`, `ui` et `format`.

## Mise a jour Codex - 2026-07-01 - APK v0.9.40 SOLID lot 10 modeles UI editeurs
- Demande utilisateur : continuer la revision mobile en respectant `SKILL.md`, par lots SOLID progressifs et sans regression fonctionnelle.
- Perimetre : `mobile-android/` + docs de coordination. Aucun changement backend, aucune migration, aucun contrat API modifie.
- Changement principal : creation de `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/ui/EditorModels.kt`.
- Role du fichier : porter les data classes d'ecran Android hors de `MainActivity.kt`, tout en assumant leur dependance UI (`EditText`, `Spinner`, `CheckBox`).
- `MainActivity.kt` ne contient plus de data classes en bas de fichier ; elle importe les modeles depuis `ui`.
- Version APK : `versionName 0.9.40`, `versionCode 50`.
- Validation : `:app:compileIntranetReleaseKotlin` OK apres relance timeout ; `:app:assembleIntranetRelease` OK ; `aapt` confirme 50 / 0.9.40 ; `apksigner verify` OK v1/v2 avec warnings META-INF non bloquants.
- Limite tests : pas d'ajout de tests JVM car JUnit n'est pas declare/present dans le cache Gradle offline.
- APK : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- Prochain lot SOLID recommande : extraire un service de workflow de lot production/logistique ou preparer les tests JVM des modules `scan`, `demo`, `api`, `storage` et `ui`.

## Mise a jour Codex - 2026-07-01 - APK v0.9.39 SOLID lot 9 modeles scan locaux
- Demande utilisateur : continuer la revision mobile en respectant `SKILL.md`, par lots SOLID progressifs et sans regression fonctionnelle.
- Perimetre : `mobile-android/` + docs de coordination. Aucun changement backend, aucune migration, aucun contrat API modifie.
- Changement principal : creation de `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/scan/ScanModels.kt`.
- Role du fichier : porter `OfflineScan`, `BatchStage` et `ScannerMode` hors de `MainActivity.kt`, sans dependance Android UI.
- `OfflineDemoData`, `OfflineDemoBatchWorkflow` et `OfflineScanStore` importent maintenant ces modeles depuis le module `scan`.
- Version APK : `versionName 0.9.39`, `versionCode 49`.
- Validation : `:app:compileIntranetReleaseKotlin` OK ; `:app:assembleIntranetRelease` OK ; `aapt` confirme 49 / 0.9.39 ; `apksigner verify` OK v1/v2 avec warnings META-INF non bloquants.
- Limite tests : pas d'ajout de tests JVM car JUnit n'est pas declare/present dans le cache Gradle offline. Les modeles d'editeurs UI restent dans `MainActivity.kt`.
- APK : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- Prochain lot SOLID recommande : extraire un service de workflow de lot production/logistique ou preparer les tests JVM des modules `scan`, `demo`, `api` et `storage`.

## Mise a jour Codex - 2026-07-01 - APK v0.9.38 SOLID lot 8 persistance scans hors ligne
- Demande utilisateur : continuer la revision mobile en respectant `SKILL.md`, par lots SOLID progressifs et sans regression fonctionnelle.
- Perimetre : `mobile-android/` + docs de coordination. Aucun changement backend, aucune migration, aucun contrat API modifie.
- Changement principal : creation de `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/storage/OfflineScanStore.kt`.
- Role du store : centraliser la lecture/ecriture JSON de la preference locale `scans`, avec le meme format et la meme deduplication par serial.
- `MainActivity.kt` delegue `loadScans` et `saveScans`, ne depend plus de `TypeToken`, et garde seulement la liste en memoire.
- Version APK : `versionName 0.9.38`, `versionCode 48`.
- Validation : `:app:compileIntranetReleaseKotlin` OK ; `:app:assembleIntranetRelease` OK ; `aapt` confirme 48 / 0.9.38 ; `apksigner verify` OK v1/v2 avec warnings META-INF non bloquants.
- Limite tests : pas d'ajout de tests JVM car JUnit n'est pas declare/present dans le cache Gradle offline. `OfflineScan` reste dans le package principal pour limiter le lot.
- APK : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- Prochain lot SOLID recommande : extraire les DTO locaux restants de `MainActivity.kt` ou preparer les tests JVM des modules `scan`, `demo`, `api` et `storage`.

## Mise a jour Codex - 2026-07-01 - APK v0.9.37 SOLID lot 7 preferences session et zoom
- Demande utilisateur : continuer la revision mobile en respectant `SKILL.md`, par lots SOLID progressifs et sans regression fonctionnelle.
- Perimetre : `mobile-android/` + docs de coordination. Aucun changement backend, aucune migration, aucun contrat API modifie.
- Changement principal : creation de `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/storage/MobilePreferences.kt`.
- Role du wrapper : centraliser les preferences locales `site_url`, `site_username` et `scanner_zoom_ratio` hors de `MainActivity.kt`.
- `MainActivity.kt` garde encore la persistance JSON des scans hors ligne pour un lot separe afin de limiter le risque.
- Version APK : `versionName 0.9.37`, `versionCode 47`.
- Validation : `:app:compileIntranetReleaseKotlin` OK ; `:app:assembleIntranetRelease` OK ; `aapt` confirme 47 / 0.9.37 ; `apksigner verify` OK v1/v2 avec warnings META-INF non bloquants.
- Limite tests : pas d'ajout de tests JVM car JUnit n'est pas declare/present dans le cache Gradle offline.
- APK : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- Prochain lot SOLID recommande : extraire la persistance des scans hors ligne ou preparer les tests JVM des modules `scan`, `demo`, `api` et `storage`.

## Mise a jour Codex - 2026-07-01 - APK v0.9.36 SOLID lot 6 lecture reponses API
- Demande utilisateur : continuer la revision mobile en respectant `SKILL.md`, par lots SOLID progressifs et sans regression fonctionnelle.
- Perimetre : `mobile-android/` + docs de coordination. Aucun changement backend, aucune migration, aucun contrat API modifie.
- Changement principal : creation de `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/api/MobileApiResponseReader.kt`.
- Role du lecteur API : centraliser la lecture `ResponseBody` / `errorBody`, les messages HTTP site et le parsing JSON Gson hors de `MainActivity.kt`.
- `MainActivity.kt` delegue `readSiteResponse` et `parseJson`, mais garde l'orchestration UI, les sessions, les workflows terrain et la sauvegarde locale.
- Version APK : `versionName 0.9.36`, `versionCode 46`.
- Validation : `:app:compileIntranetReleaseKotlin` OK ; `:app:assembleIntranetRelease` OK ; `aapt` confirme 46 / 0.9.36 ; `apksigner verify` OK v1/v2 avec warnings META-INF non bloquants.
- Limite tests : pas d'ajout de tests JVM car JUnit n'est pas declare/present dans le cache Gradle offline.
- APK : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- Prochain lot SOLID recommande : extraire les appels API reels par cas d'usage ou preparer les tests JVM des modules `scan`, `demo` et `api`.

## Mise a jour Codex - 2026-07-01 - APK v0.9.35 SOLID lot 5 verification lot ultra-debug
- Demande utilisateur : continuer la revision mobile en respectant `SKILL.md`, par lots SOLID progressifs et sans regression fonctionnelle.
- Perimetre : `mobile-android/` + docs de coordination. Aucun changement backend, aucune migration, aucun contrat API modifie.
- Changement principal : creation de `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/demo/OfflineDemoBatchWorkflow.kt`.
- Role du workflow : verifier les lots ultra-debug production/logistique sans NAS ni API.
- `MainActivity.kt` garde l'etat UI/lot et applique les resultats, mais ne decide plus directement quels scans demo sont acceptes/refuses ou a affecter.
- Version APK : `versionName 0.9.35`, `versionCode 45`.
- Validation : `:app:compileIntranetReleaseKotlin` OK ; `:app:assembleIntranetRelease` OK ; `aapt` confirme 45 / 0.9.35 ; `apksigner verify` OK v1/v2 avec warnings META-INF non bloquants.
- Limite tests : pas d'ajout de tests JVM car JUnit n'est pas declare/present dans le cache Gradle offline.
- APK : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- Prochain lot SOLID recommande : preparer les tests JVM des modules `scan` et `demo`, ou extraire progressivement les appels API reels par cas d'usage.
## Mise a jour Codex - 2026-07-01 - APK v0.9.34 SOLID lot 4 donnees ultra-debug
- Demande utilisateur : continuer la revision mobile en respectant `SKILL.md`, par lots SOLID progressifs et sans regression fonctionnelle.
- Perimetre : `mobile-android/` + docs de coordination. Aucun changement backend, aucune migration, aucun contrat API modifie.
- Changement principal : creation de `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/demo/OfflineDemoData.kt`.
- Role du fournisseur : centraliser les clients, produits, stats dashboard et lots precharges du mode ultra-debug.
- `MainActivity.kt` garde le rendu/navigation des ecrans demo, mais ne fabrique plus directement les donnees simulees.
- Version APK : `versionName 0.9.34`, `versionCode 44`.
- Validation : `:app:compileIntranetReleaseKotlin` OK ; `:app:assembleIntranetRelease` OK ; `aapt` confirme 44 / 0.9.34 ; `apksigner verify` OK v1/v2 avec warnings META-INF non bloquants.
- Limite tests : pas d'ajout de tests JVM car JUnit n'est pas declare/present dans le cache Gradle offline.
- APK : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- Prochain lot SOLID recommande : extraire les actions demo de verification lot, ou preparer les tests JVM du module `scan` et `demo`.

## Mise a jour Codex - 2026-06-30 - APK v0.9.33 SOLID lot 3 anti-doublon scan
- Demande utilisateur : continuer la revision mobile en respectant `SKILL.md`, par lots SOLID progressifs et sans regression fonctionnelle.
- Perimetre : `mobile-android/` + docs de coordination. Aucun changement backend, aucune migration, aucun contrat API modifie.
- Changement principal : creation de `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/scan/ScanDuplicateGuard.kt`.
- Role du garde : conserver hors de `MainActivity.kt` la protection anti-doublon des lectures QR terrain.
- Comportement conserve : fenetre historique 1600 ms appliquee aux valeurs brutes camera et aux serials resolus.
- `MainActivity.kt` remplace les quatre champs `last...` par un `ScanDuplicateGuard` dedie.
- Version APK : `versionName 0.9.33`, `versionCode 43`.
- Validation : `:app:compileIntranetReleaseKotlin` OK ; `:app:assembleIntranetRelease` OK ; `aapt` confirme 43 / 0.9.33 ; `apksigner verify` OK v1/v2 avec warnings META-INF non bloquants.
- Limite tests : pas d'ajout de tests JVM car JUnit n'est pas declare/present dans le cache Gradle offline.
- APK : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- Prochain lot SOLID recommande : preparer les tests JVM du module `scan`, ou extraire les flux logistique/demo vers des services applicatifs dedies.

## Mise a jour Codex - 2026-06-30 - APK v0.9.32 SOLID lot 2 resolution token QR
- Demande utilisateur : continuer la revision mobile en respectant `SKILL.md`, par lots SOLID progressifs et sans regression fonctionnelle.
- Perimetre : `mobile-android/` + docs de coordination. Aucun changement backend, aucune migration, aucun contrat API modifie.
- Changement principal : creation de `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/scan/ScanTokenResolver.kt`.
- Role du resolver : combiner `ScanInputResolver` et la resolution du token opaque via une fonction suspendue injectee, sans dependance directe a Retrofit dans le module scan.
- `ScanSerialResolution` est deplace du bas de `MainActivity.kt` vers le module `scan`.
- `MainActivity.kt` injecte seulement l'appel `api().resolveToken(...)` et garde l'orchestration UI/API.
- Compatibilite conservee : ancien QR `?sn=<serial>`, nouveau QR opaque `/p/<token>`, valeur brute, token case-sensitive, serial normalise.
- Version APK : `versionName 0.9.32`, `versionCode 42`.
- Validation : `:app:compileIntranetReleaseKotlin` OK ; `:app:assembleIntranetRelease` OK apres relance timeout ; `aapt` confirme 42 / 0.9.32 ; `apksigner verify` OK v1/v2 avec warnings META-INF non bloquants.
- Limite tests : pas d'ajout de tests JVM car JUnit n'est pas declare/present dans le cache Gradle offline.
- APK : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- Prochain lot SOLID recommande : preparer la dependance de test JVM ou extraire les flux logistique/demo vers des services applicatifs dedies.
## Mise a jour Codex - 2026-06-30 - APK v0.9.31 SOLID lot 1 scan QR
- Demande utilisateur : respecter `SKILL.md` pour reviser l'app mobile, en commencant la mise en conformite SOLID sans casser les comportements actuels.
- Perimetre : `mobile-android/` + docs de coordination. Aucun changement backend, aucune migration, aucun contrat API modifie.
- Changement principal : creation de `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/scan/ScanInputResolver.kt`.
- Role du resolver : parser une lecture brute en `Serial`, `ProductToken` ou `Blank`, avec code pur Kotlin/JVM sans dependance Android UI.
- `MainActivity.kt` delegue maintenant le parsing QR au resolver et conserve l'orchestration UI/API ; l'appel `resolve-token` reste dans l'activite pour limiter le lot.
- Compatibilite conservee : ancien QR `?sn=<serial>`, nouveau QR opaque `/p/<token>` via endpoint mobile authentifie, et valeur brute traitee comme numero de serie.
- Regle securite conservee : ne jamais upper-case le token ; seul le serial final est normalise.
- Version APK : `versionName 0.9.31`, `versionCode 41`.
- Validation : `:app:compileIntranetReleaseKotlin` OK ; `:app:assembleIntranetRelease` OK ; `aapt` confirme 41 / 0.9.31 ; `apksigner verify` OK v1/v2 avec warnings META-INF non bloquants.
- APK : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.
- Prochain lot SOLID recommande : extraire le client d'application de scan (`resolve-token` + mapping erreurs reseau) hors de `MainActivity.kt`, puis ajouter des tests unitaires autour du resolver.

## Mise a jour Codex - 2026-06-30 - APK v0.9.30 QR opaque produit
- Mission Claude : Lot 4a anti-enumeration, les nouveaux QR produit encodent `/p/<token>` ; l'APK doit appeler `GET /api/mobile/resolve-token?token=...` avec la session mobile authentifiee.
- Changements : `ApsysApi.resolveToken`, DTO `ResolveTokenResponse`, `MainActivity.extractSerial` suspendu, `ScanSerialResolution`, gestion `?sn=` retrocompatible + `/p/<token>` + valeur brute.
- Regle importante : ne jamais upper-case le token ; normaliser seulement le serial retourne ou saisi.
- UX erreur : token invalide/inconnu (400/404/Jeton) -> `QR inconnu ou illisible` + toast. En ultra-debug, token non resolu sans serveur.
- Version APK : `versionName 0.9.30`, `versionCode 40`.
- Validation : compile/assemble intranetRelease OK ; `aapt` confirme 40 / 0.9.30 ; `apksigner verify` OK v1/v2 avec warnings META-INF non bloquants.
- APK : `mobile-android/app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`.

## Mise a jour Claude - 2026-06-30 - LOT 4a : QR a JETON OPAQUE (anti-enumeration), produits (v2.26.0)
- Objectif : fermer l'enumeration du catalogue public (QR `?sn=AA0002` incrementable). Decision PO = CUTOVER DUR (site public ne resout plus une fiche PRODUIT par numero de serie -> 410 Gone). Serial reste imprime sous le QR + affiche ; n'est plus la cle d'acces.
- Branche `hardening/lot4-qr-opaque` (depuis lot8-final). Lot 4a = PRODUITS seulement ; bundles = 4b a venir (QR Avery J8165 encore par numero).
- Jeton : `app/domain/services/public_token.py` (`generate_public_token` = secrets.token_urlsafe(10) ~80 bits ; `is_valid_public_token` ; `build_public_token_url`). Template par defaut -> `{mirror_base_url}/p/{public_token}` (DEFAULT_QR_URL_TEMPLATE dans repositories/settings.py).
- Schema : `Serial_Number.public_token` VARCHAR(32) UNIQUE NULL (modele + migration `alembic/versions/0002_add_public_token` AVEC backfill Python ligne a ligne). Miroir : `mirror_public_product_sheets.public_token` (`alembic/mirror/versions/0002_mirror_add_public_token`).
- Generation jeton a la creation produit : `product_write.py` `_upsert_product` (a l'INSERT, ABSENT du on_duplicate_key_update -> preserve en update) et `insert_generated`. IMPORT PARESSEUX (function-level) de generate_public_token sinon CYCLE (services/__init__ reimporte repositories pendant l'init du package repositories).
- Etiquettes : `_serial_url(serial, db)` (web + api routes/serial.py) resout le jeton via `ProductRepository.public_tokens_for([serial])` puis `build_public_token_url`. Apercu reglages idem.
- Public : route `/p/{token}` (`app/public_main.py` -> `read_public_product_by_token`). `/product`, `/`, `/lookup` -> 410 pour serials produit (`_serial_lookup_gone`) ; bundle BDL toujours redirige vers /bundle. `build_serial_url` CONSERVE (tests) mais plus utilise en prod.
- APK : nouvel endpoint AUTHENTIFIE `GET /api/mobile/resolve-token?token=` (mobile.py) -> `ProductRepository.serial_for_public_token`. Contrat dans `CLAUDE_TO_CODEX.md` (gitignore, domaine reel) ET `docs/ai/CANAL_AUDIT_POUR_CODEX.md` (suivi, placeholder). Anciennes `?sn=` restent lisibles cote APK (retrocompat).
- Tests : test_public_token.py, test_public_token_repository.py, test_public_app_cutover.py, maj test_mirror_sync_run_integration.py. Suite avant : 246 passed/21 skipped ; nouveaux : 22 passed ; ruff app OK.
- SECU : `sav.votre-domaine.fr` (domaine reel) SCRUBE des fichiers suivis -> placeholder `sav.votre-domaine.fr`. Vrai domaine uniquement dans CLAUDE_TO_CODEX.md (gitignore).
- DEPLOIEMENT NAS : `migrate upgrade` + `mirror-migrate upgrade` + `archive-setup` + rebuild ; REIMPRIMER les etiquettes des produits en circulation.
- RESTE : 4b bundles (colonne bundles.public_token + migration + sync mirror_public_bundles + route /b/{token} + cutover /bundle?sn=) ; APK Codex (extractSerial + resolve-token).

## Mise a jour Codex - 2026-06-30 - APK v0.9.29 environnement propre + audit SOLID
- Objectif utilisateur : creer un environnement de travail APK propre, auditer le respect SOLID de l'app mobile, appliquer `SKILL.md`, mettre a jour la memoire et versionner le lot.
- Etat reel : branche `hardening/lot5-deploy-script`, repo au-dessus du merge Alembic v2.24.0, tete locale observee `0ab211cb` (v2.25.4). Perimetre du lot limite a `mobile-android/` + docs de coordination.
- Version APK reservee/appliquee : `versionName 0.9.29`, `versionCode 39`.
- Environnement propre : `mobile-android/docs/ENVIRONNEMENT_APK_PROPRE.md` + `mobile-android/scripts/build-clean-apk.ps1` (clean Gradle, variantes debug/ultraDebug/intranetRelease/release/all, option `--offline`).
- Audit SOLID : `mobile-android/docs/AUDIT_SOLID_APK_2026-06-30.md`. Verdict : APK fonctionnel mais non conforme SOLID ; `MainActivity.kt` est un god-file (4110 lignes, environ 155 fonctions), melange UI/navigation/API/demo/workflows.
- Decision : pas de refactor massif immediat sans filet. Prochains lots recommandes : extraire regles pures scan/logistique, isoler demo, puis decouper UI par ecran.
- Validation : compile/assemble intranetRelease OK ; `aapt` confirme versionCode 39 / versionName 0.9.29 ; `apksigner verify` OK v1/v2 avec warnings META-INF non bloquants.
- A ne pas oublier : attendre la spec Claude dans `CANAL_AUDIT_POUR_CODEX.md` avant toute modification du nouveau QR/token ; ne pas transformer l'APK en WebView ; ne pas faire porter les regles metier uniquement cote Android.

## Mise a jour Claude - 2026-06-30 - Refactor god files RECONCILIE sur main (branche refactor/god-files-on-main, v2.23.2)
- CONTEXTE : le refactor god-files avait diverge a v2.22.1 (avant le renommage statuts). Strategie choisie (cf. docs/ai/RECONCILIATION_STATUTS_v2.23.md) : **re-appliquer le refactor SUR main** (v2.23.1, renommage statuts en PROD) -> nouvelle branche `refactor/god-files-on-main` depuis origin/main. La logique statuts de main est preservee PAR CONSTRUCTION (on opere sur SON code). Hardening Alembic = chantier separe, NON inclus.
- LOTS RE-APPLIQUES (commits separes) : code mort (orphelins+CSS .err-*), rebrand Apsys->Innled (dont database.py, cookie innled_session, exports innled_qr_* ; base/user MySQL apsys_qr INTOUCHES), ui_text_defaults, quality_details (dedup + retrait _quality_result_from_details mort), product.py 3-split (product_field/alert), referentiel.py (avec _apply_system_attributes section J), quality_plan, **ProductRepository en mixins** (product_query/write/trash/export/mapper ; ship() dans product_write), **AppSettingRepository en mixins** (+ DEFAULT_SYSTEM_FIELD_OPTIONS Client section I) + fix ISP selectable_categories, services/ package (RolePolicy garde @dataclass), P3 UoW amorce (api/settings + shortcuts_reset).
- 2 BUGS attrapes par les tests/ruff et corriges : (a) Lot 5a : bloc d'import AST omettait les stdlib (docstring 1 ligne -> imports des ligne 3) -> F821 Iterator/json/re ; (b) P4 : extraction par lineno perdait le decorateur @dataclass de RolePolicy -> RolePolicy() takes no arguments. LECON : extraire avec decorateurs (min des decorator_list) ET calculer le bloc d'import depuis la fin du docstring.
- + fix test pre-existant main : stub FakeProduct (test_services) manquait emplacement/ordre_fabrication ; test_web_smoke assertion 'Recherche produit QR' -> 'Connexion'.
- CHECKLIST BRIEF : ruff app 0 ; test_product_save_service + test_mobile_logistique VERTS ; ship() pose SHIPPED_STATUS+SHIPPED_LOCATION (product_write.py) ; aucun ancien litteral statut dans la LOGIQUE (les hits sont des libelles UI/nav/commentaires). Version bumpee 2.23.1 -> **2.23.2** (resout la collision de version du brief).
- ENV : le venv a ete recree vide par uv en cours de session (py3.14->3.12) ; reinstalle via `uv pip install -e .[dev]`. Conteneur staging `apsys-staging-db` (mariadb:11.4:13306) toujours actif MAIS migre via alembic (branche refactor d'origine) -> pour valider main (boot-DDL, pas alembic) il faudrait une base neuve.
- RESTE : valider la suite complete (app-boot) sur une base propre ; ouvrir la PR de refactor/god-files-on-main vers main. NON mergee, NON deployee.

## Mise a jour Claude - 2026-06-28 - Mission prod Phase 2 : DDL runtime supprime + baseline explicite
- Baseline explicite `0001_initial_production_schema` (op.create_table genere depuis Base.metadata, PAS create_all) ; ancienne chaine baseline_v32->0007 archivee dans docs/archive/alembic-legacy/. `alembic check` = "No new upgrade operations detected".
- DDL au boot SUPPRIME : `ensure_quality_control_schema()` + helpers retires de app/core/database.py. app/main.py valide desormais le schema en lecture seule (app/core/schema_validation.py : validate_main_schema/validate_mirror_schema) et REFUSE de demarrer si revision != head ou tables manquantes/CMS presentes.
- Seed hors migration : scripts/seed_initial_reference_data.py (idempotent check-then-insert, UTF-8, sans INSERT IGNORE masquant). Actions runner ajoutees : `migrate validate-schema|seed-reference-data`, `mirror-migrate validate-schema`.
- Validateur config prod : scripts/validate_production_config.py. Modeles versionnes .env.production.example + .env.public.production.example (.gitignore: exceptions ajoutees). Comptes SQL separes : docs/database/SQL_PRIVILEGES_MODEL.md + database/provisioning/01_create_accounts.sql.example. Runbook : docs/PRODUCTION_FRESH_INSTALL.md.
- Valide end-to-end clean-slate : migrate upgrade->0001, validate VALIDE, seed 4/8/7 puis 0/0/0, app healthy SANS DDL au boot, validate refuse base vide (exit 1), ruff OK.
- DDL inline MIROIR retire : mirror_sync.py (CREATE product_sheets/bundles + _ensure_public_product_sheet_columns) et public_assets.py (_ensure_table/_add_column_if_missing) supprimes. Schema miroir pose seulement par mirror-migrate (alembic/mirror, parite verifiee). Tests adaptes (fixtures posent le schema) : test_public_assets 15/15, test_mirror_sync_run_integration 4/4.
- Tests reparés : test_full_sheet_renders_pdf (assertions fiables vs octets compresses), stub FakeProduct (test_services) realigne sur le modele (emplacement/ordre_fabrication).
- RESTE : tests integration base vierge isolee en CI, creation effective comptes SQL, validation depuis clone propre, commits atomiques. Pas commite, pas deploye.

## Mise a jour Claude - 2026-06-28 - Mission prod Phase 1 : migrations Alembic explicites
- Objectif : preparer une production neuve ; les migrations ne doivent JAMAIS tourner au boot de l'app (service d'exploitation dedie).
- Correction du chantier v2.23.0 : RETRAIT de l'auto-migration au boot (Dockerfile ENTRYPOINT supprime, `docker-entrypoint.sh` supprime). L'app demarre une base deja migree.
- Ajout services Compose `migrate` (base principale, `scripts/db_migrate.py`) et `mirror-migrate` (base miroir, `scripts/mirror_migrate.py`), profil `tools` -> jamais demarres par `docker compose up`. Valide : `migrate current` = `0007 (head)`, `upgrade` idempotent, `up` ne lance pas les services tools, app healthy sans migration au boot.
- Conserve du chantier : alembic en dep runtime, mount schema_mysql_v32.sql retire, seeds UTF-8, defauts config fermes, version 2.23.0.
- Ecarts mission documentes (mode "adapter au code reel") : (1) liste de tables de la mission incomplete (oublie manufacturing_sheets, serial_generations, serial_generation_items) et invente une table "raccourcis" (en realite dans user_dashboard_layouts) -> baseline future depuis Base.metadata (20 tables) ; (2) infra miroir deja existante (alembic/mirror + scripts/mirror_migrate.py) -> ne pas dupliquer.
- RESTE (Phase 2, non fait) : neutraliser `ensure_quality_control_schema()` (encore appele main.py:56) en validateur read-only, DDL inline miroir, baseline explicite, seed hors migration, comptes SQL separes, validateurs config/schema, tests base vierge isolee. Voir `docs/audit/ALEMBIC_CORRECTION_AUDIT.md`.
- Pas commite, pas deploye. App PAS encore production-ready.

## Mise a jour Codex - 2026-06-28 - Mobile home type screen focus
- Objectif utilisateur : faire ressembler l'accueil APK Kotlin au nouveau screen fourni (bandeau bleu, focus du jour, CTA scan dore, stats 2x2, tabbar icones).
- Changements : `renderAtelierHome` reconstruit l'ecran en header plein bleu + corps beige ; CTA `Scanner un QR` ouvre le choix Production/Logistique pour conserver les deux modes ; stats ultra-debug alignees sur le screen (185, 3, 4, 0).
- Ressources ajoutees : fonds `atelier_home_*`, badge lune, icones vectorielles `ic_nav_*`.
- APKs regeneres : `app-debug.apk`, `app-ultraDebug.apk`, `app-release-unsigned.apk`.
- Validation : assemble debug/ultraDebug/release OK. Warning restant : Gradle signale seulement des features de build depreciees avant Gradle 10.
## Mise a jour Codex - 2026-06-28 - Mobile atelier rapproche maquette
- Objectif utilisateur : rapprocher l'APK Kotlin natif de la maquette atelier mobile fournie, sans WebView et sans casser les workflows actuels.
- Changements : hero atelier plus haut/arrondi, CTA `Scanner production` dore plus proche maquette, carte `Scanner logistique` agrandie, stats `Vue rapide` plus lisibles, cartes `Taches terrain` harmonisees, tabbar basse affinée, edge-to-edge AndroidX.
- Fichiers : `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/MainActivity.kt`, `mobile-android/app/src/main/res/layout/activity_main.xml`, `mobile-android/app/src/main/res/drawable/atelier_hero_background.xml`, `atelier_scan_cta_background.xml`, `atelier_card_background.xml`, `atelier_soft_panel.xml`.
- Fonctionnel conserve : production -> `ScannerMode.PRODUCTION_BATCH`, logistique -> `ScannerMode.LOGISTICS`, taches terrain -> ecrans natifs existants.
- APKs regeneres : `app-debug.apk`, `app-ultraDebug.apk`, `app-release-unsigned.apk`.
- Validation : assemble debug/ultraDebug/release OK. Warning restant : Gradle signale seulement des features de build depreciees avant Gradle 10.
## Mise a jour Codex - 2026-06-27 - A09 phase 2 routes save produit
- A09 phase 2 cable : `admin_save` et `mobile_product_save` utilisent maintenant `ProductSaveService.persist(ProductSaveCommand)` pour l'upsert, les champs personnalises, le reset QC, les logs et le commit.
- Le parsing reste dans les routes : formulaire web d'un cote, JSON mobile de l'autre.
- Nouveau filet : `tests/test_product_save_route_wiring.py` verifie le cablage route sans executer l'upsert MySQL sur SQLite.
- Validations : `py_compile` OK ; `pytest tests/test_product_save_route_wiring.py tests/test_product_save_service.py -q` = 8 passed ; `ruff check` cible OK ; `tests/test_product_save_persist_mariadb.py` = 4 skipped localement faute de Docker.
- Reste CI/staging : executer le filet MariaDB/testcontainers pour valider l'upsert reel.
## Mise a jour Codex - 2026-06-27 - Correctif visuel APK atelier
- Retour utilisateur : l'ultra debug natif ressemblait encore trop a l'ancienne UI Android (`Menu / Atelier / Actualiser`) et pas assez a la maquette mobile.
- Changements : ancien header masque sur les ecrans atelier natifs, tabbar basse native ajoutee, accueil restructure avec cartes `Scanner production` / `Scanner logistique`, CTA scan dore, `letterSpacing` des boutons neutralise, insets systeme ajustes.
- Fichiers : `MainActivity.kt`, `activity_main.xml`, `atelier_scan_cta_background.xml`.
- APKs regeneres : debug, ultraDebug, release unsigned.
- Validations : compile Kotlin debug/release/ultraDebug OK ; assemble debug/release/ultraDebug OK.
- Warnings restants : Gradle problems report + deprecations Gradle 10, non bloquants.
## Mise a jour Codex - 2026-06-27 - Android natif v0.9.24
- Decision confirmee : l'application mobile reste Kotlin native, sans WebView du site Python.
- Changements : accueil atelier natif, variante `ultraDebug` autonome sans NAS/login/API,
  distinction scanner `Production` vs `Logistique`, version Android `0.9.24` / code `34`.
- Fichiers : `mobile-android/app/build.gradle.kts`, `MainActivity.kt`,
  `res/drawable/atelier_hero_background.xml`, `mobile-android/README.md`,
  `mobile-android/README_VERSION.txt`.
- APKs generes : `app-debug.apk`, `app-ultraDebug.apk`, `app-release-unsigned.apk`.
- Validations : compile Kotlin debug/release/ultraDebug OK ; assemble debug/release/ultraDebug OK.
- Reste : refonte progressive detaillee des ecrans historiques pour les rapprocher totalement
  de la maquette, sans supprimer les workflows existants.

## Mise a jour Codex - 2026-06-27 - Maquette mobile atelier
- Etat : maquette statique creee, aucune modification du code applicatif.
- Fichiers crees : `docs/mockups/mobile-atelier/index.html`, `mobile-atelier.css`,
  `mobile-atelier.js`, `README.md`, `ANALYSE_ET_DECISIONS.md`.
- Decision : le brief vise une surcouche web FastAPI/Jinja `/m`, mais le contexte
  utilisateur inclut l'APK Android existant. La maquette ne tranche pas la cible
  technique finale et conserve les fonctions mobiles actuelles via l'onglet `Plus`.
- Risques : ne pas supprimer les fonctions Android/API existantes ; ne pas mettre
  les validations metier seulement cote front ; choisir explicitement Android vs `/m`
  avant integration.
- Canal Claude mis a jour : `docs/ai/CODEX_TO_CLAUDE.md`.
- Scanner maquette : deux modes explicites, Production vers fabrication/stock/QC et
  Logistique vers stock/client/bundle/expedition avec refus des produits non stock.
> MÃ©moire opÃ©rationnelle du projet, destinÃ©e aux agents IA et aux nouvelles
> sessions (cf. `SKILL.md`). Ã€ lire avant toute reprise, Ã  mettre Ã  jour Ã  la fin
> de chaque lot et avant toute compaction. Aucun secret, IP, token ou domaine
> rÃ©el ici : le dÃ©pÃ´t `origin` est **public**.

## DerniÃ¨re mise Ã  jour
- Date : 2026-06-26
- Branche : `main`
- Dernier commit session A : `1c3c7c8 fix(securite,perf): audit Lot 1 P0` (+ `428103d docs: ajouter SKILL.md`). Commits locaux non poussÃ©s.
- Ã‰tat gÃ©nÃ©ral : en cours. **Lot 1 d'audit terminÃ© et commitÃ©.** âš ï¸ La **session B Ã©crit du code dans le MÃŠME arbre** (raccourcis, bump 2.7.0 non commitÃ©) â†’ escalade de coordination (voir Risques).
- âš ï¸ **SKILL.md est dÃ©sormais versionnÃ© Ã  la racine** (`428103d`) ; rÃ¨gle Â§4.1 (choix du modÃ¨le/agent) incluse.

## Lot terminÃ© â€” Assainissement de l'arbre (2026-06-26)
- Le HEAD git Ã©tait restÃ© Ã  `v2.4.0` (`61a349f`) alors que le code Ã©tait en `v2.6.1` : tout le travail v2.5.0â†’v2.6.1 (easter egg, fiches fabrication, Ã©tiquettes L6008, suppression bundle + option nÂ° commande public) Ã©tait **non commitÃ©**.
- DÃ©coupÃ© en 6 commits feature par feature : `9fe060b` gitignore, `89a018c` easter-egg, `3262b6d` manufacturing, `286f386` logistique/bundle, `b403878` labels, `0f99505` release+mÃ©moire.
- `.gitignore` durci : tarballs/zip, PDF/PNG de release racine, dossiers de travail, `apsys-qr-release-secrets/`, et surtout `deploy-v2.0.0-nas.sh` (**contenait l'IP NAS 192.168.x.x + /volume1** â€” jamais versionnÃ©, dÃ©pÃ´t public).
- Audit technique disponible : `docs/ai/AUDIT_TECHNIQUE_2026-06-26.md` (Ã  intÃ©grer ; vit pour l'instant dans le worktree `zen-mirzakhani-3a3037`). 29 anomalies (A01â†’A29). Spot-checks A01/A02/A05/A14 confirmÃ©s prÃ©sents sur v2.6.1.

## Baseline de tests rÃ©elle (corrigÃ©e â€” l'ancienne note la sous-estimait)
- `.venv/Scripts/python.exe -m pytest -q` â†’ **58 passÃ©s, 6 Ã©checs, 13 erreurs** (~98 s).
- Les **13 erreurs** (`test_api_auth`, `test_api_product`) + `test_web_smoke` bootent l'app complÃ¨te (lifespan) â†’ tentent de joindre **MariaDB 127.0.0.1** absent en local â†’ `RuntimeError: Base MariaDB inaccessible`. **Environnemental**, pas une rÃ©gression.
- Ã‰checs `test_repositories`/`test_services` sur SQLite = dialecte (cf. audit **A03** : upserts MySQL non testables sur SQLite).
- `test_labels_geometry::test_full_sheet_renders_pdf` = Ã©chec **prÃ©-existant** connu (flux PDF compressÃ©).
- âš ï¸ ConsÃ©quence : **pas de filet de tests fiable en local sans MariaDB**. Toute correction d'audit devra Ãªtre validÃ©e avec prudence (tests ciblÃ©s purs + revue manuelle).
- Ruff : **4 erreurs rÃ©siduelles** (baseline tolÃ©rÃ©e, surtout dans `docs/build_*.py` â€” imports inutilisÃ©s, hors app).

## Projet
- Objectif principal : application interne **APSYS / Innled QR** â€” gestion produits, numÃ©ros de sÃ©rie, Ã©tiquettes QR, logistique/bundles, fabrication, miroir public.
- Stack technique : **Python 3.11+, FastAPI, SQLAlchemy 2 + PyMySQL (MySQL), Jinja2, reportlab + qrcode** (PDF/Ã©tiquettes), passlib/argon2 (auth). Front : templates Jinja + JS/CSS statiques (pas de SPA).
- Environnements : **intranet** (image `apsys-qr`, app complÃ¨te) et **public** (image `apsys-qr-public`, miroir en lecture seule + Android). App mobile Android consomme `app/api/`.
- Commandes importantes :
  - Tests : `.venv/Scripts/python.exe -m pytest -q` (venv Ã  la racine `D:\New project\.venv`).
  - Lint : `.venv/Scripts/python.exe -m ruff check .` (baseline tolÃ©rÃ©e â‰ˆ 4 ruff rÃ©siduels).
  - âš ï¸ Le `python`/`py` global (Windows Store) **n'a pas** pytest/ruff : toujours passer par `.venv`.
- Emplacement des variables d'environnement : prÃ©fixe **`APSYS_`** ; pas de MySQL local (les tests DB tournent sur SQLite/fixtures via `tests/conftest.py`).

## Architecture actuelle
- Points d'entrÃ©e : `app/main.py` (intranet), `app/public_main.py` (miroir public).
- Couches : `app/domain/` (mÃ©tier pur + repositories), `app/web/routes/` (prÃ©sentation intranet), `app/api/routes/` (API mobile), `app/core/` (config/db), `app/templates/`, `app/static/` (+ `app/static_internal/` servi **intranet seul** via `/internal-static`).
- Base de donnÃ©es : MySQL (prod) ; schÃ©ma auto-appliquÃ© au dÃ©marrage (`ensure_*_schema`, `CREATE TABLE IF NOT EXISTS`) + scripts `database/*.sql`. Miroir public = remplacement complet (DELETE+INSERT).
- Front-end : templates Jinja, `app/static/js/app.js`, CSS asset versionnÃ©.
- IntÃ©grations : gÃ©nÃ©ration QR/PDF (reportlab), police Liberation Sans via Dockerfile.
- Tests : `tests/` (pytest) â€” domaine/gÃ©omÃ©trie purs (toujours actifs) + rendu/sÃ©curitÃ©/API/repos.

## RÃ¨gles non nÃ©gociables
- **DÃ©pÃ´t public** (`origin`) : ne JAMAIS y pousser secret, IP NAS, `/volume1/...`, domaine rÃ©el. `CLAUDE_TO_CODEX.md` est **gitignored**, local-only (contient IP NAS) â€” ne jamais le versionner.
- **PÃ©rimÃ¨tre Ã©tiquettes / tÃ¢ches ciblÃ©es** : ne pas toucher modÃ¨les SQLAlchemy, migrations, rÃ´les/permissions, CSRF, routes mÃ©tier, miroir public, API Android, design gÃ©nÃ©ral, autres formats d'Ã©tiquette, sans validation explicite.
- **DÃ©ploiement outward** : l'agent **fournit** les commandes scp/ssh/rebuild, ne les exÃ©cute pas lui-mÃªme.
- **Versioning** : bump Ã  chaque changement (`pyproject.toml` + `app/__init__.py` + `CHANGELOG.md`, + CSS asset si front). Coordination Codex : maj `CLAUDE_TO_CODEX.md` pour les missions back-end.
- **Grille Ã©tiquettes L6008** = gabarit Avery officiel (`AVERY_L6008_MM`). Ne JAMAIS modifier la grille pour Â« corriger Â» un dÃ©calage d'impression : c'est un problÃ¨me de calage imprimante, pas de gabarit.

## MÃ©moires sÃ©parÃ©es par mission (convention 2026-06-26)
- **Ce fichier** = faits projet partagÃ©s + **session A** (protocole SKILL.md / audit technique / consolidation).
- **Mission Â« Directus â†’ CMS natif Â»** (session B, worktree `zen-mirzakhani-3a3037`) â†’ mÃ©moire dÃ©diÃ©e : [`MISSION_DIRECTUS_CMS.md`](MISSION_DIRECTUS_CMS.md). Ne pas dupliquer son contenu ici.
- But : Ã©viter que deux sessions parallÃ¨les s'Ã©crasent ce fichier (incident du 2026-06-26, rÃ©solu).
- **Canal de coordination inter-sessions** : [`SESSIONS_IA_SYNC.md`](SESSIONS_IA_SYNC.md) â€” registre des sessions, verrous souples par fichier, rÃ©servation de version, boÃ®te aux lettres Aâ†”B. Ã€ lire/mettre Ã  jour avant d'Ã©diter quand une autre session travaille dans le mÃªme arbre.

## Travail en cours â€” Session A (protocole SKILL.md + audit technique)
- Branche `main`, worktree `Claude repo/Claude repo`. Consolidation v2.5.0â†’v2.6.1 **commitÃ©e** (cf. Â« Lot terminÃ© â€” Assainissement Â»).
- **Ã‰tiquettes L6008 NON revertÃ©es** : `AVERY_L6008_MM` bien prÃ©sent sur `main` (commit `b403878`). L'ancienne note Â« revertÃ© Â» Ã©tait une fausse conclusion de la session B (worktree Ã  `61a349f`, *avant* ce travail).
- **Re-vÃ©rification de l'audit A01â†’A29 contre v2.6.1 : TERMINÃ‰E (2026-06-26).** 25 constats encore valides, **A19 et A23 rÃ©solus/pÃ©rimÃ©s**, A18 partiel (seul l'index `emplacement` manque ; `updated_by_user_id` dÃ©jÃ  indexÃ©), A25 nuancÃ© (`compatibility.css` est rÃ©fÃ©rencÃ© dans `base.html`, pas mort). P0 rÃ©els = **A01** (MIME magic bytes), **A02** (export sans limite). A05 (EXPOSE 8080) trivial.
- **Lot 1 d'audit (P0) TERMINÃ‰ et commitÃ©** (`1c3c7c8`) : A01 magic bytes (`sniff_asset_content_type` + durcissement `_validate_public_asset_file` dans `mirror_sync.py`), A02 export web en streaming (`export_rows_iter` dans `product.py` + `StreamingResponse` dans `web/routes/serial.py`, contrat mobile inchangÃ©), A05 `EXPOSE 8000` (`Dockerfile`). +10 tests purs (`test_public_asset_validation.py`, `test_export_streaming.py`). Aucune rÃ©gression (Ã©checs environnementaux identiques).
- âš ï¸ **Pas de bump de version pour le Lot 1** : `2.7.0` dÃ©jÃ  pris par le travail NON commitÃ© de la session B (raccourcis). Le versioning/CHANGELOG des correctifs d'audit est **Ã  reconcilier** avec la session B (fold dans 2.7.0 ou 2.7.1 aprÃ¨s que B ait commitÃ©).

## Changements rÃ©cents
- 7 commits sur `main` : `9fe060b` (gitignore) â†’ `0f99505` (release 2.6.1) â†’ `910893c` (rÃ©conciliation mÃ©moire). Code easter-egg / manufacturing / logistique-bundle / labels figÃ© ; `.gitignore` durci ; mÃ©moires crÃ©Ã©es (`PROJECT_MEMORY.md` + `MISSION_DIRECTUS_CMS.md`).
- Contrats API/UI : aucun cassÃ©. DonnÃ©es : table `manufacturing_sheets` (auto-crÃ©Ã©e via `ensure_*_schema`, dÃ©jÃ  en prod via tarballs v2.6.0).

## Risques et dette technique
- **Filet de tests local faible** : sans MariaDB, 13 erreurs + plusieurs Ã©checs (cf. baseline). Valider les corrections d'audit par tests ciblÃ©s purs + revue manuelle.
- **Dette d'audit** (re-vÃ©rifiÃ©e 2026-06-26) : 25 constats valides sur 29 (`docs/ai/AUDIT_TECHNIQUE_2026-06-26.md`, encore dans le worktree B). RÃ©solus : A19 (build_serial_url unique), A23 (healthcheck public prÃ©sent). Partiel : A18 (index `emplacement`). NuancÃ© : A25.
- **ðŸ”´ Coordination multi-sessions AGGRAVÃ‰E** : la session B n'Ã©crit pas que la mÃ©moire â€” elle Ã©crit du **code applicatif dans le mÃªme arbre de travail** (`app/domain/shortcuts.py`, `web/routes/shortcuts.py`, `admin.py`, `base.html`, bump `2.7.0`â€¦), non commitÃ©, en parallÃ¨le de la session A. Pas de fichier en commun avec le Lot 1 (commitÃ© isolÃ©ment), mais **contention sur les fichiers de version** (`pyproject`/`__init__`/`CHANGELOG`). Deux sessions IA dans le mÃªme rÃ©pertoire = risque rÃ©el ; recommander Ã  l'utilisateur d'isoler (worktrees/branches distincts) ou de sÃ©quencer les sessions.
- Couverture documentaire FR : modules historiques Ã  documenter progressivement (SKILL.md Â§18.7).

## Prochaine Ã©tape exacte (session A)
- **Lot 1 fait** (`1c3c7c8`). **En attente** : (a) dÃ©cision de coordination des 2 sessions, (b) push Ã©ventuel, (c) lot suivant. Plan restant :
  - **Lot 2 (P1, quick wins)** : A14 email-validator (`sav.py`), A12 UniqueConstraint modÃ¨le (`models.py`), A26 logs delete/reset users (`users.py`), A10 doc.
  - **Lot 3 (P1, infra outward)** : A07 service backup mariadb, A08 doc `--workers 1`, A22 pin `mariadb:11.4.x` (commandes fournies, non exÃ©cutÃ©es).
  - **Lot 4 (tests)** : A03/A17 (testcontainers MariaDB) â€” gros, dÃ©bloque le filet de tests.
  - **Lot 5 (P2 refactor)** : A04 dÃ©coupe mirror_sync, A09/A16 dÃ©dup upsert, A11 alembic, A21 dummy_verify, A06 date_fab, A13, A15.
  - **Lot 6 (P3)** : A20, A24, A25, A27, A28, A29, A18 (index emplacement).
- Tests : `.venv/Scripts/python.exe -m pytest -q` (baseline : 58 / 6 / 13).
