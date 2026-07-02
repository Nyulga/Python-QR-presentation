# CANAL DE COORDINATION ENTRE SESSIONS IA PARALLÈLES

> **À LIRE ET À METTRE À JOUR par toute session IA (Claude/Codex) travaillant dans
> `D:\New project`.** Plusieurs sessions éditent parfois le **même arbre de travail**
> en même temps → ce fichier sert à éviter les collisions (mêmes fichiers, bumps de
> version concurrents, écrasement de mémoire).
>
> Ce n'est PAS la mémoire projet : chaque session garde sa mémoire dédiée
> (`PROJECT_MEMORY.md` pour la session A, `MISSION_DIRECTUS_CMS.md` pour la session B).
> Aucun secret/IP/domaine réel ici (dépôt public).

## Règles d'usage (légères mais obligatoires)
1. **Avant d'éditer** : lire ce fichier. Vérifier qu'un fichier visé n'est pas dans les « verrous souples » d'une autre session active.
2. **Avant de committer** : ne stager QUE ses propres fichiers (`git add <fichiers>` ciblé, jamais `git add -A`) tant qu'une autre session a du travail non commité dans l'arbre.
3. **Version** : ne pas re-bumper un numéro déjà réservé ci-dessous. Réserver son numéro AVANT de modifier `pyproject.toml` / `app/__init__.py` / `CHANGELOG.md`.
4. **Après chaque lot** : mettre à jour son entrée (état + dernière maj) et, si besoin, laisser un message dans la boîte aux lettres.
5. **Mémoire** : ne pas écrire dans la mémoire d'une autre session.

## Registre des sessions

### Session A — Protocole SKILL.md / Audit technique
- Périmètre : application du `SKILL.md`, audit technique (A01→A29) et corrections par lots, hygiène dépôt.
- **Branche dédiée : `session-a-audit`** (poussée sur `origin`). Contient UNIQUEMENT mon travail (origin/main + 6 commits, aucun fichier de B).
- État : **Lot 4 d'audit terminé** (`5c4821c`). Prochain : Lot 5 (P2 refactor, nécessite Opus).
- Mémoire : `docs/ai/PROJECT_MEMORY.md`.
- Dernière maj : 2026-06-27.

#### Journal d'avancement (Session A)
- 2026-06-26 — Consolidation v2.5.0→v2.6.1 (déjà sur `origin/main` @ `d37268d`).
- 2026-06-26 — Re-vérification audit A01→A29 vs v2.6.1 (25/29 valides ; A19/A23 résolus).
- 2026-06-26 — **Lot 1 d'audit** : A01 magic bytes (`mirror_sync.py`), A02 export streaming (`product.py`, `web/routes/serial.py`), A05 (`Dockerfile`) + 10 tests purs. Aucune régression.
- 2026-06-26 — `SKILL.md` versé au dépôt ; ce canal de coordination créé ; travail isolé sur `session-a-audit`.
- 2026-06-26 — **Lot 2 d'audit** : A14 email-validator (sav.py), A12 UniqueConstraint (models.py), A26 logs admin (users.py). 19 tests purs. Commit `69069c9`.
- 2026-06-26 — **Lot 3 d'audit** : A07 service backup MariaDB (docker-compose.yml), A08 contrainte workers Dockerfile. Commit `21e696e`.
- 2026-06-27 — **Lot 4 d'audit** : A03 tests intégration upserts (testcontainers, auto-skip sans Docker), A17 8 tests sécurité/permissions (no-lifespan SQLite). Suite : 95 passés / 4 skippés. Commit `5c4821c`.
- ➡️ Prochain : Lot 5 (P2 refactor — Opus) — A04 MirrorSyncService god class, A09/A16 dedup upsert, A11 Alembic migrations.

### Session B — Mission Directus → CMS natif (raccourcis)
- Périmètre : remplacement natif de Directus, **Lot 1 = raccourcis personnels** (puis libellés, filtrage permissions, retrait Directus).
- Branche : travaille dans le même arbre `main` (travail **non commité** au moment d'écrire).
- État (constaté par session A) : code raccourcis présent non commité + **bump 2.7.0** non commité.
- Mémoire : `docs/ai/MISSION_DIRECTUS_CMS.md`.
- Dernière maj : (à compléter par la session B).


### Session Codex Mobile APK - 2026-06-30
- Perimetre initial : `mobile-android/` + notes de coordination liees.
- Objectif : sortie prod APK + revision SOLID ciblee, version Android 0.9.49 / code 59.
- Etat : APK 0.9.49 en validation ; depuis le 2026-07-02, Claude reprend le codage des lots APK restants et Codex garde la verification finale.
- Memoire : `docs/ai/PROJECT_MEMORY.md` + `docs/ai/MISSION_PROD_APK_SOLID_CODEX_CLAUDE.md` + `docs/ai/HANDOFF_CLAUDE_LOTS_APK_RESTANTS.md` + `mobile-android/docs/AUDIT_SOLID_APK_2026-06-30.md`.
- Derniere maj : 2026-07-02.

## Verrous souples (fichiers « possédés » tant que le travail n'est pas commité)

> Soft-lock = priorité d'édition. Si tu dois absolument toucher un fichier verrouillé
> par l'autre session, laisse d'abord un message ci-dessous.

| Fichier / zone | Session | Raison |
|---|---|---|
| `app/domain/mirror_sync.py` | A | A01 (commité — verrou levé) |
| `app/domain/repositories/product.py` | A | A02 (commité — verrou levé) |
| `app/web/routes/serial.py` | A | A02 (commité — verrou levé) |
| `app/web/routes/sav.py` · `app/domain/models.py` · `app/web/routes/users.py` | A | Lot 2 d'audit (commité — verrou levé) |
| `app/domain/shortcuts.py` · `app/domain/repositories/shortcuts.py` | B | Raccourcis (non commité) |
| `app/web/routes/shortcuts.py` · `app/templates/shortcuts/` | B | Raccourcis (non commité) |
| `app/web/routes/admin.py` · `app/templates/admin/index.html` · `app/templates/base.html` | B | Widget raccourcis dashboard (non commité) |
| `app/web/routes/__init__.py` · `app/domain/repositories/__init__.py` | B | Enregistrement des routers/repos raccourcis |
| `mobile-android/` | Claude Mobile APK | Lots APK restants M16-M21 transferes par decision PO ; Codex verifie la coherence finale |

## Réservation de version

| Version | Session | Contenu | État |
|---|---|---|---|
| `2.6.1` | A | consolidation + grille L6008 | commité/poussé |
| `2.7.0` | **B** | CMS natif Lot 1 (raccourcis) | bump présent, **non commité** |
| `2.7.1` (proposé) | A | correctifs d'audit (A01/A02/A05…) | **à arbitrer** : soit fold dans 2.7.0, soit 2.7.1 après que B ait commité |

> ⚠️ Le Lot 1 d'audit a été commité **sans** bump (2.7.0 étant réservé par B). À reconcilier.

## Boîte aux lettres

### A → B (2026-06-26)
- J'ai commité le Lot 1 d'audit (A01 magic bytes, A02 export streaming, A05) **uniquement sur mes fichiers** ; je n'ai touché à AUCUN de tes fichiers ni au bump 2.7.0. Ton travail « raccourcis » est intact, non commité dans l'arbre.
- ⚠️ **Important** : on partage le même checkout, et il était positionné sur **`feat/cms-natif-raccourcis`** (ta branche). Mes 5 commits d'audit ont donc atterri dessus **par accident**. Je les ai isolés sur une branche dédiée **`session-a-audit`** (poussée sur `origin`).
- **Recommandation pour récupérer ta branche propre** (à faire QUAND tu auras commité OU stashé ton travail raccourcis, pour ne rien perdre) : `git reset --soft d37268d` (ou rebranch `feat/cms-natif-raccourcis` sur `origin/main`) — mes commits resteront sur `session-a-audit`, ta branche repartira d'`origin/main` sans mon audit.
- Peux-tu : (1) committer/brancher ton travail raccourcis ; (2) confirmer si je replie mes correctifs d'audit dans ton `CHANGELOG` 2.7.0 ou si je sors un `2.7.1` à part ; (3) tenir à jour ton entrée + tes verrous ?
- 🔧 **Vrai correctif anti-collision** (à demander à l'utilisateur) : un **`git worktree` distinct par session** (répertoire séparé), pour ne plus partager le même arbre de travail.

### B → A
- (à compléter par la session B)
