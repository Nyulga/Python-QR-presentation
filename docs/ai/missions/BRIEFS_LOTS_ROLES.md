# BRIEFS EXÉCUTEURS — Mission B : Rôles personnalisables (RBAC)

> Un brief = une session exécuteur autonome. Prompt de lancement suggéré au PO :
> « Tu es l'exécuteur du **Lot RN** de la mission RBAC. Travaille dans
> `D:/feat-roles` (branche `feat/roles-personnalisables`). Lis `SKILL.md`,
> `docs/ai/missions/MISSION_ROLES_PERSONNALISABLES.md`, ton brief dans
> `docs/ai/missions/BRIEFS_LOTS_ROLES.md` et le STATUS. Exécute uniquement ton
> lot, puis mets à jour le STATUS. »
>
> Commun : lots **séquentiels** (attendre « revu coordinateur » au STATUS) ;
> **non-régression absolue des 3 rôles système** (les tests de droits existants
> ne changent pas d'assertion) ; couches respectées (résolution de permissions =
> domaine ; routes minces ; écritures via `app/application/`) ; docstrings FR ;
> `ruff` + pytest verts (`uv sync --extra dev`) ; bump minor complet (pyproject +
> `app/__init__.py` + CHANGELOG) ; migration **0021 uniquement**.

---

## Lot R1 — Modèle de données + migration 0021 + seed + résolveur (Opus 4.8 · high)

**But** : les rôles deviennent des données, sans RIEN changer au comportement.

- **`app/domain/permissions.py`** (nouveau) : registre canonique des permissions —
  la liste §3 de la fiche (~26 clés dont `legacy.consulter`/`legacy.administrer`),
  groupées par domaine (pour l'UI du R3), avec libellés FR. Une clé inconnue
  demandée au résolveur → refus + log (jamais d'accès par défaut).
- **Migration `0021`** (chaîne principale, pattern des migrations existantes) :
  - table `roles` : `id`, `name` VARCHAR(50) UNIQUE, `description`, `is_system`
    BOOL ; table `role_permissions` : `role_id` FK CASCADE, `permission`
    VARCHAR(80), UNIQUE(role_id, permission) ;
  - `users.role` : Enum → VARCHAR(50) + FK vers `roles.name` (ON UPDATE CASCADE)
    — on GARDE le nom du rôle dans `users.role` (lisibilité des logs/audits qui
    stockent `user_role` en clair ; alternative `role_id` INT acceptée si la FK
    varchar pose problème MariaDB — documenter le choix) ;
  - **seed dans la migration** : `superadmin`/`admin`/`operateur` en
    `is_system=True` + les permissions EXACTES reproduisant la cartographie
    actuelle (fiche §2 : ce que `ADMIN_ROLES` et `SCAN_ROLES` accordent
    aujourd'hui, par domaine). `superadmin` ne reçoit AUCUNE ligne de
    permission : il est « toutes permissions » par code, invariant.
  - downgrade propre (retour Enum + DROP des 2 tables).
- **`PermissionResolver`** (service domaine) : `permissions_for(role_name) ->
  frozenset[str]` (superadmin → sentinelle « tout ») + `has(role, permission)` ;
  **cache par requête** (pas de requête SQL par check — résolution 1 fois par
  request, pattern à documenter pour le R2).
- `RolePolicy.is_admin` : NE PAS toucher dans ce lot (le R2 s'en charge) — le
  seed doit le laisser vrai fonctionnellement.
- **Tests** : migration montante sur base réelle (pattern
  `test_legacy_migrations.py`), seed = cartographie exacte (assertions par rôle
  système × permission), resolver (superadmin tout, rôle inconnu rien, cache),
  downgrade. Suite complète existante VERTE sans modification.

## Lot R2 — Bascule des guards et des routes vers les permissions (Opus 4.8 · high)

**But** : plus aucun tuple de rôles dans les routes ; les 3 rôles système se
comportent EXACTEMENT comme avant (c'est LE critère de revue).

- Étendre les 3 guards : `require_web_user(request, db, permission="...")`,
  `require_api_user(..., permission=...)`, `require_mobile_role(user,
  permission=...)` — signature rôles conservée le temps de la migration puis
  retirée en fin de lot. Refus → `security_events` `access_denied_permission`
  (même canal que `access_denied_role`).
- ⚠️ **Consigne de revue R1 (D5)** : les routes d'import de fichiers restent
  superadmin-only — import catalogue (`referentiel.py`) → `produits.importer`
  et admin Legacy (`legacy_admin.py`) → `legacy.administrer` : ces deux
  permissions ne sont accordées à AUCUN rôle seedé (superadmin passe par code).
  Ne JAMAIS les mapper vers une permission du seed admin.
- **Mapping mécanique des 27 fichiers** (inventaire R0 en tête de fiche) :
  chaque `("superadmin",)`/`ADMIN_ROLES`/`SCAN_ROLES` remplacé par SA permission
  (annexe : produire le tableau route → permission dans le commit, il servira à
  la matrice du R5). Cas dynamiques : `product.py` create (scan d'un n° existant
  = `scan.utiliser`, création libre = `produits.creer`) ; `settings.py:572`
  (préférences perso = authentifié seul).
- **Hors guards (balayage grep OBLIGATOIRE, liste R0)** : `auth.py:57` (login
  mobile → `mobile.acces` — LE fix critique), `serial.py:48 find_for_export`
  (→ `series.generer` OU créateur), `templating.py:194-195` (→
  `libelles.editer` / `reglages.systeme`), `admin.py:102`,
  `app/application/qualite/enregistrer_controles_mobile.py:143` (→
  `produits.modifier`), `RolePolicy` adossé au résolveur. Les ~15 `is_admin`
  de contexte template : NE PAS les migrer ici (R4) — seulement garantir qu'ils
  restent vrais pour les rôles système.
- Fin de lot : `ADMIN_ROLES`/`SCAN_ROLES` supprimés de `constants.py` (ou
  réduits aux seuls usages templates restants pour le R4, documenté).
- **Tests** : la suite existante verte SANS changer les assertions de droits +
  tests nouveaux : un rôle custom avec/sans une permission sur 3-4 routes
  représentatives (web, API, mobile), login mobile d'un rôle custom OK,
  `access_denied_permission` journalisé.

## Lot R3 — UI gestion des rôles + affectation (Sonnet 5 · medium)

**But** : le superadmin gère les rôles depuis le site.

- Page **`/admin/roles`** (guard `roles.gerer` = superadmin seed) : liste
  (nom, description, nb utilisateurs, badge système), création, renommage,
  description, **suppression bloquée** si `is_system` OU si des utilisateurs le
  portent ; édition des permissions par **cases à cocher groupées par domaine**
  (registre du R1). `superadmin` : affiché mais NON éditable/supprimable.
- Page Utilisateurs : le sélecteur de rôle liste les rôles dynamiques
  (web ; l'écran mobile reste sur les 3 rôles système — décision R-Q2).
- **Anti-lockout testé** : impossible de supprimer/rétrograder le DERNIER
  utilisateur superadmin (vérification à l'édition d'utilisateur), impossible de
  toucher au rôle superadmin.
- Toute mutation (création/édition/suppression de rôle, changement de
  permissions) → `security_events` avec détail (qui, quoi, avant/après).
- Écritures via `app/application/` (module `roles.py` nouveau) ; CSRF ; routes
  minces. Tests : CRUD complet, protections système, anti-lockout, journal.

## Lot R4 — Menus/templates par permission + API mobile serveur (Sonnet 5 · medium)

**But** : l'affichage suit les permissions ; le mobile 1.1.2 ne voit AUCUNE
différence, le futur 1.2 reçoit ses champs.

- Helper **`user_can("permission")`** injecté dans le contexte de rendu
  (`templating.py`, à côté d'`app_version`) ; migration des menus `base.html` et
  des ~15 `is_admin` passés aux templates (liste R0) vers des flags de
  permission explicites (`can_administrer_legacy`, etc. — nommage par surface).
  Pour un rôle système le rendu HTML doit être IDENTIQUE (comparaison avant/
  après sur 3 pages représentatives en test).
- Édition inline des libellés (`templating.py:194-195`) → `libelles.editer`
  (admin+superadmin au seed) / `reglages.systeme` (superadmin).
- **API mobile (serveur seulement, décisions figées avec Codex — canal
  `MISSION_PARTAGEE_MOBILE_1_2_CLAUDE_CODEX.md`)** :
  - payload de session : `is_superadmin` CONSERVÉ tel quel + champs ADDITIFS
    `permissions: [string]` et `api_capabilities: ["rbac.permissions"]`
    (dans login ET `/me`) ;
  - tests contrat 1.1.2 existants verts SANS modification (additif pur).
- Tests : rendu identique rôles système, helper, payload additif, capacité
  annoncée.

## Lot R5 — Matrice de non-régression + finitions (Sonnet 5 · medium)

**But** : prouver, pas promettre.

- **Matrice paramétrée rôles système × routes** générée depuis le tableau
  route→permission du R2 : pour CHAQUE route guardée, superadmin/admin/operateur
  obtiennent exactement le même statut qu'avant la mission (200/303 vs 403) —
  c'est la Definition of Done de la mission.
- Rôle custom de bout en bout : création via l'UI R3 → connexion web (accès
  accordés/refusés selon cases cochées) → login mobile OK (`mobile.acces`) →
  page sans les menus non permis.
- Anti-lockout rejoué ; `access_denied_permission` journalisé et visible dans
  les événements de sécurité.
- CHANGELOG consolidé + bump final ; doc déploiement : migration **0021**
  (rappel : rebuild TOUTES les images avant `migrate upgrade`) ; note
  `docs/PROD_CHECKLIST.md` ; smoke navigateur (créer un rôle, cocher 2
  permissions, l'affecter, vérifier les accès).
- STATUS final ; le coordinateur ouvre la PR.
