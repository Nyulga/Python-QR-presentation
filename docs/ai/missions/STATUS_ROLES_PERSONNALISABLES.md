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
| R1 | Modèle de données + migration 0021 + seed + PermissionResolver | Opus 4.8 | ⬜ à faire | | ⬜ |
| R2 | Bascule guards + routes + hors-guards vers permissions | Opus 4.8 | ⬜ à faire | | ⬜ |
| R3 | UI gestion des rôles + affectation utilisateurs | Sonnet 5 | ⬜ à faire | | ⬜ |
| R4 | Menus/templates par permission + API mobile serveur | Sonnet 5 | ⬜ à faire | | ⬜ |
| R5 | Matrice de non-régression + tests custom + finitions | Sonnet 5 | ⬜ à faire | | ⬜ |

## Journal

- **2026-07-16 — R0 (coordinateur, Fable 5)** : worktree `D:/feat-roles` créé depuis
  `origin/main` @ `f57daba` (v1.13.0, missions A + PR #44 mergées). Inventaire des
  permissions RE-VÉRIFIÉ post-merge (chiffres et périmètre dans l'en-tête de la
  fiche v2) : 27 fichiers guardés (36 superadmin / 42 admin / 36 scan / 28
  authentifié), cas dynamiques et comparaisons hors guards cartographiés — dont
  1 découverte nouvelle en couche application
  (`enregistrer_controles_mobile.py:143`). Briefs R1-R5 rédigés. Env de test
  installé (`uv sync --extra dev`). Prochain : exécuteur R1 (Opus 4.8).
