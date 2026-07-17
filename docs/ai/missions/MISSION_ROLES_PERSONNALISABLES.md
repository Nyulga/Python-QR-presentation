# MISSION — Rôles personnalisables & gestion des droits (RBAC)

> **Fiche autonome — v1 (cadrage coordinateur Fable 5, GO PO 2026-07-16,
> recommandations actées).** Mission **B**, à lancer APRÈS le merge de la mission
> import/export (`MISSION_IMPORT_EXPORT_PRODUITS_WEB.md`) : les deux touchent les
> mêmes fichiers de routes, l'ordre séquentiel évite les conflits.
> Branche future : `feat/roles-personnalisables` depuis `origin/main` post-merge A,
> worktree dédié `D:/feat-roles`. Référence : `SKILL.md` racine (priorité 1 = sécurité).
> Tout ce qui suit a été **vérifié dans le code** d'`origin/main` @ `7cf500b` (v1.6.3).
>
> **R0 FAIT — re-vérification post-merge (2026-07-16, `origin/main` @ `f57daba`,
> v1.13.0, mission A mergée)** : l'inventaire est CONFIRMÉ et complété —
> **27 fichiers** de routes guardés ; guards : **36× `("superadmin",)`** (la mission
> A en a ajouté : import catalogue `referentiel.py`, admin Legacy `legacy_admin.py`),
> **42× `ADMIN_ROLES`** (+ `products/export`, `products/print`, `serials/generations`),
> **36× `SCAN_ROLES`** (+ consultation Legacy `legacy_consult.py`), **28×**
> authentifié-seul (sans tuple), 2 cas dynamiques (`product.py` create par scan,
> `roles`/`required_roles`). Hors guards (à balayer au R2) : `templating.py:194-195`
> (édition inline), `serial.py:48` (`find_for_export`), `role_policy.py:25`,
> `admin.py:86,102`, ~15 `is_admin` passés aux templates (routes logistique/
> manufacturing/legacy_consult/quality/product…), et **1 en couche APPLICATION** :
> `app/application/qualite/enregistrer_controles_mobile.py:143` (renommage produit
> réservé admin). Permissions `legacy.consulter`/`legacy.administrer` intégrées à la
> liste §3. Suivi : `STATUS_ROLES_PERSONNALISABLES.md` · briefs :
> `BRIEFS_LOTS_ROLES.md`.

---

## 1. Demande du PO (2026-07-16)

Avoir une **gestion des rôles sur le site** : pouvoir **créer des rôles personnalisés**
et leur donner **plus ou moins de droits**, au lieu des trois rôles figés actuels.

### Décisions actées (GO PO 2026-07-16)

| # | Question | Décision |
|---|---|---|
| **R-Q1** | Qui peut gérer les rôles ? | **superadmin uniquement**. |
| **R-Q2** | Rôles personnalisés sur l'app mobile ? | **V1 sans nouvel APK** : un rôle custom a ses droits complets sur le web, et l'**UI opérateur** sur mobile. Un APK « permissions dynamiques » reste possible plus tard si le besoin terrain se confirme. |
| **R-Q3** | Peut-on modifier les permissions des rôles existants ? | **`admin` et `operateur` : oui** (c'est l'intérêt de la feature). **`superadmin` : jamais** (toutes permissions, non modifiable, non supprimable — anti-verrouillage). |

---

## 2. État de l'existant (vérifié dans le code)

### Le rôle est un Enum figé
- `users.role` = `Enum("superadmin", "admin", "operateur")` (`app/domain/models.py:41`).
- Constantes : `ADMIN_ROLES = ("superadmin", "admin")`, `SCAN_ROLES = (les 3)`
  (`app/domain/constants.py:37-38`).
- `RolePolicy` (`app/domain/services/role_policy.py`) : stratégie légère
  (`is_admin`, statuts proposés, catégories) — à faire évoluer, pas à contourner.

### Les vérifications passent par 3 guards centraux (bonne nouvelle)
- Web : `require_web_user(request, db, roles)` (`app/web/routes/access_control.py:21`) —
  journalise déjà les refus dans `security_events` (`access_denied_role`).
- API : `require_api_user(request, db, roles=SCAN_ROLES)` (`app/core/auth.py:28`).
- API mobile : `require_mobile_role(user, roles)` (`app/api/routes/mobile_payloads.py:61`).

### Cartographie actuelle des droits (inventaire exhaustif des guards, 2026-07-16)
- **`SCAN_ROLES`** (tout utilisateur connecté) : scan/accueil (`admin.py`), consultation
  et création-par-scan produits (`product.py`), QC (`quality.py`), fabrication
  (`manufacturing.py` majorité), logistique/BL (`logistique.py` majorité), raccourcis
  (`shortcuts.py`), préférences personnelles (`settings.py:572`).
- **`ADMIN_ROLES`** : facturation, référentiel (familles/sous-ensembles/références),
  création produit sans n° de série, import/corbeille produits, règles QC
  (`quality.py:299`), suppressions logistique (`logistique.py:492,542`), validation
  fiche fin de fab (`manufacturing.py:252`), séries (`serial.py` web + API), réglages
  généraux (`settings.py` majorité).
- **`("superadmin",)`** : gestion utilisateurs (`users.py` web + API mobile), journal
  bugs/observabilité (`logs.py`, `user_bug_reports.py`), administration portail client
  (`portal_admin.py:97`), réglages système (`settings.py:145-310` : miroir public…).
- Cas particulier : `product.py:567` — rôle exigé **dynamique** (`SCAN_ROLES` si scan
  d'un n° de série, `ADMIN_ROLES` sinon) ; à traduire en 2 permissions distinctes.
- Templates : `base.html` (menus) et quelques pages testent `user.role` — 7 fichiers.
- `app/core/templating.py:194-195` : édition inline des libellés réservée
  admin/superadmin (2 niveaux distincts).

### ⚠️ Pièges identifiés
1. **Login API mobile** : `app/api/routes/auth.py:57` **rejette tout rôle hors des 3**
   (`if user.role not in ("superadmin", "admin", "operateur")`). Sans correctif, un
   utilisateur à rôle personnalisé ne peut PLUS se connecter à l'app mobile.
   → devient la permission `mobile.acces`.
2. **APK** : `MainActivity.kt:674-689` compare les chaînes `superadmin`/`admin` pour
   afficher les menus ; le payload de session expose `is_superadmin`
   (`mobile_payloads.py:80`). V1 : on n'y touche pas (décision R-Q2) — un rôle custom
   tombe dans la branche « ni admin ni superadmin » = UI opérateur, sans crash.
   L'écran « utilisateurs » mobile propose les 3 rôles en dur : il reste limité aux
   3 rôles système en V1 (création de rôles custom = web uniquement).
3. **Anti-verrouillage** : il doit être impossible de supprimer/retirer le dernier
   superadmin ou de rendre le rôle superadmin modifiable — sinon perte d'accès à la
   gestion des rôles elle-même.
4. **Miroir public / portail** : les comptes du portail client (base `apsys_qr_portal`)
   sont un système d'auth SÉPARÉ — hors périmètre, ne pas toucher.
5. **Comparaisons de rôles HORS guards** (repérées au fil des revues — le Lot R2 doit
   les balayer par grep, pas seulement les guards) :
   `SerialGenerationRepository.find_for_export` (`app/domain/repositories/serial.py`)
   compare `user.role in ("superadmin", "admin")` en couche domaine ;
   `app/core/templating.py:194-195` ; `RolePolicy.is_admin` ; et tout `user.role ==` /
   `in ADMIN_ROLES` résiduel dans routes et templates.

---

## 3. Cible technique

### Modèle de données (migration Alembic **0021** — la seule de la mission)
- Table `roles` : `id`, `name` (unique), `description`, `is_system` (bool).
- Table `role_permissions` : `role_id` FK, `permission` (clé chaîne) — une ligne par
  permission accordée.
- `users.role` : l'Enum devient une **chaîne libre référencée** (FK logique vers
  `roles.name` ou `role_id` FK — au choix du Lot R1, en gardant la lisibilité des
  logs qui stockent `user_role` en clair).
- **Seed** dans la migration : les 3 rôles système (`is_system=True`) avec leurs
  permissions actuelles EXACTES (matrice §2) — aucun utilisateur existant ne change
  de comportement au déploiement.
- `superadmin` : traité comme « toutes permissions, toujours » dans le code (pas de
  lignes de permissions à maintenir), non modifiable, non supprimable.

### Permissions = capacités métier (~23 clés, pas du par-route)
Brouillon issu de l'inventaire (le Lot R0bis de l'exécuteur R2 l'affine au moment du
câblage, par diff exhaustif des guards) :

`scan.utiliser` · `produits.consulter` · `produits.creer` · `produits.modifier` ·
`produits.corbeille` · `produits.importer` (D5 mission A) · `produits.exporter` ·
`series.generer` · `series.exporter` · `qc.effectuer` · `qc.administrer` ·
`fabrication.valider` · `logistique.expedier` · `logistique.administrer` ·
`facturation.gerer` · `referentiel.gerer` · `reglages.modifier` · `reglages.systeme` ·
`libelles.editer` · `utilisateurs.gerer` · `roles.gerer` · `journal.consulter` ·
`portail.administrer` · `mobile.acces` · `legacy.consulter` · `legacy.administrer`
(les 2 dernières arrivent avec la Legacy DB de la mission A v4)

### Guards
- Les 3 guards gagnent une variante **permission** (`require_web_user(request, db,
  permission="produits.importer")`) ; résolution rôle → set de permissions **mise en
  cache par requête** ; superadmin court-circuite.
- Les tuples de rôles disparaissent des ~20 fichiers de routes au profit des clés de
  permission. `ADMIN_ROLES`/`SCAN_ROLES` ne survivent que le temps de la transition.
- Refus journalisé `access_denied_permission` dans `security_events` (même canal
  qu'aujourd'hui).
- Templates : helper `user_can("permission")` injecté dans le contexte
  (`templating.py`) pour les menus de `base.html` et les 7 templates concernés.

### UI (superadmin)
- Nouvelle page **Rôles** (près de la page Utilisateurs) : liste, création, renommage,
  suppression (interdite si des utilisateurs portent le rôle ou si `is_system`),
  édition = cases à cocher groupées par domaine (Produits / Séries / QC / Fabrication /
  Logistique / Réglages / Administration / Mobile).
- Page Utilisateurs : le sélecteur de rôle liste les rôles dynamiques.
- Toute modification de rôle/permission journalisée dans `security_events`.

---

## 4. Lots

### Lot R0 — Setup + fiche ✅ partiellement (cette fiche) 
Au lancement : worktree `D:/feat-roles` + branche depuis `origin/main` post-merge A,
re-vérification de l'inventaire §2 (diff des guards depuis `7cf500b`), commit fiche +
STATUS + briefs. **Coordinateur (Fable 5).**

### Lot R1 — Modèle de données + migration 0021 + seed
Tables `roles`/`role_permissions`, évolution `users.role`, seed des 3 rôles système à
iso-comportement, service domaine `PermissionResolver` (rôle → set de permissions,
superadmin = tout), tests du seed et du resolver. **Opus 4.8 · high.**

### Lot R2 — Bascule des guards et des routes vers les permissions
Variante permission des 3 guards + migration mécanique des ~20 fichiers de routes
(web + API) selon la cartographie §2, cas dynamique `product.py:567` scindé,
**fix du login mobile `auth.py:57`** (`mobile.acces`), `RolePolicy` adossé aux
permissions, retrait final de `ADMIN_ROLES`/`SCAN_ROLES`. Aucun changement de
comportement attendu pour les 3 rôles système (c'est LE critère). **Opus 4.8 · high.**

### Lot R3 — UI gestion des rôles + affectation
Page Rôles superadmin (CRUD + cases à cocher par domaine + protections système/
anti-lockout), sélecteur de rôle dynamique page Utilisateurs, journalisation
`security_events` des changements. **Sonnet 5 · medium.**

### Lot R4 — Menus/templates + API mobile côté serveur
Helper `user_can` dans `templating.py`, menus `base.html` + 7 templates par permission,
`libelles.editer`/`reglages.systeme` pour l'édition inline, payload mobile :
`is_superadmin` conservé (compat APK 1.1.2) + liste `permissions` ajoutée (pour un
futur APK). **Sonnet 5 · medium.**

### Lot R5 — Tests matrice + finitions
Matrice de non-régression rôles système × routes (paramétrée sur l'inventaire §2),
tests anti-lockout (suppression dernier superadmin impossible, rôle système
intouchable), rôle custom : accès accordé/refusé selon permissions + login mobile OK +
UI opérateur, CHANGELOG + bump **minor**, doc déploiement (migration 0021 : rebuild de
TOUTES les images avant `migrate upgrade`). **Sonnet 5 · medium.**

---

## 5. Garde-fous & invariants

- **Non-régression absolue** des 3 rôles système : mêmes accès qu'aujourd'hui, prouvés
  par la matrice de tests AVANT/APRÈS (priorité 1 SKILL : sécurité, priorité 2 :
  exactitude fonctionnelle).
- **Une seule migration (0021)**, coordonnée : si une 2e s'impose, STOP et demande PO.
- `superadmin` : toutes permissions, non modifiable, non supprimable, dernier compte
  superadmin indélébile (anti-verrouillage).
- Rôles système non supprimables ; suppression d'un rôle custom bloquée s'il est porté.
- Toute mutation de rôles/permissions journalisée (`security_events`).
- Aucun changement d'APK en V1 (décision R-Q2) ; le serveur reste compatible mobile
  1.1.2 (payloads inchangés, champs ajoutés seulement).
- Portail client (`apsys_qr_portal`) hors périmètre.
- Versionnage : bump minor + CHANGELOG par lot fonctionnel ; protocole exécuteurs =
  celui de la mission A (un exécuteur à la fois, revue coordinateur entre lots).

## 6. Impact app mobile — synthèse pour le PO

- **Aucun build APK requis en V1.** Corrections côté serveur uniquement (login
  `auth.py:57`, payloads enrichis rétrocompatibles).
- Comportement V1 d'un rôle personnalisé sur mobile : connexion OK (si `mobile.acces`),
  **UI opérateur** (scan/QC/fabrication/logistique), pas de menus admin.
- Option ultérieure (hors mission) : APK 1.2 « permissions dynamiques » qui lit la
  liste `permissions` du payload au lieu des chaînes de rôle en dur
  (`MainActivity.kt:674-689`) + écran utilisateurs mobile à rôles dynamiques.
