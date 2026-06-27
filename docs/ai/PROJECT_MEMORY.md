# PROJECT MEMORY

> Mémoire opérationnelle du projet, destinée aux agents IA et aux nouvelles
> sessions (cf. `SKILL.md`). À lire avant toute reprise, à mettre à jour à la fin
> de chaque lot et avant toute compaction. Aucun secret, IP, token ou domaine
> réel ici : le dépôt `origin` est **public**.

## Dernière mise à jour
- Date : 2026-06-26
- Branche : `main`
- Dernier commit session A : `1c3c7c8 fix(securite,perf): audit Lot 1 P0` (+ `428103d docs: ajouter SKILL.md`). Commits locaux non poussés.
- État général : en cours. **Lot 1 d'audit terminé et commité.** ⚠️ La **session B écrit du code dans le MÊME arbre** (raccourcis, bump 2.7.0 non commité) → escalade de coordination (voir Risques).
- ⚠️ **SKILL.md est désormais versionné à la racine** (`428103d`) ; règle §4.1 (choix du modèle/agent) incluse.

## Lot terminé — Assainissement de l'arbre (2026-06-26)
- Le HEAD git était resté à `v2.4.0` (`61a349f`) alors que le code était en `v2.6.1` : tout le travail v2.5.0→v2.6.1 (easter egg, fiches fabrication, étiquettes L6008, suppression bundle + option n° commande public) était **non commité**.
- Découpé en 6 commits feature par feature : `9fe060b` gitignore, `89a018c` easter-egg, `3262b6d` manufacturing, `286f386` logistique/bundle, `b403878` labels, `0f99505` release+mémoire.
- `.gitignore` durci : tarballs/zip, PDF/PNG de release racine, dossiers de travail, `apsys-qr-release-secrets/`, et surtout `deploy-v2.0.0-nas.sh` (**contenait l'IP NAS 192.168.x.x + /volume1** — jamais versionné, dépôt public).
- Audit technique disponible : `docs/ai/AUDIT_TECHNIQUE_2026-06-26.md` (à intégrer ; vit pour l'instant dans le worktree `zen-mirzakhani-3a3037`). 29 anomalies (A01→A29). Spot-checks A01/A02/A05/A14 confirmés présents sur v2.6.1.

## Baseline de tests réelle (corrigée — l'ancienne note la sous-estimait)
- `.venv/Scripts/python.exe -m pytest -q` → **58 passés, 6 échecs, 13 erreurs** (~98 s).
- Les **13 erreurs** (`test_api_auth`, `test_api_product`) + `test_web_smoke` bootent l'app complète (lifespan) → tentent de joindre **MariaDB 127.0.0.1** absent en local → `RuntimeError: Base MariaDB inaccessible`. **Environnemental**, pas une régression.
- Échecs `test_repositories`/`test_services` sur SQLite = dialecte (cf. audit **A03** : upserts MySQL non testables sur SQLite).
- `test_labels_geometry::test_full_sheet_renders_pdf` = échec **pré-existant** connu (flux PDF compressé).
- ⚠️ Conséquence : **pas de filet de tests fiable en local sans MariaDB**. Toute correction d'audit devra être validée avec prudence (tests ciblés purs + revue manuelle).
- Ruff : **4 erreurs résiduelles** (baseline tolérée, surtout dans `docs/build_*.py` — imports inutilisés, hors app).

## Projet
- Objectif principal : application interne **APSYS / Innled QR** — gestion produits, numéros de série, étiquettes QR, logistique/bundles, fabrication, miroir public.
- Stack technique : **Python 3.11+, FastAPI, SQLAlchemy 2 + PyMySQL (MySQL), Jinja2, reportlab + qrcode** (PDF/étiquettes), passlib/argon2 (auth). Front : templates Jinja + JS/CSS statiques (pas de SPA).
- Environnements : **intranet** (image `apsys-qr`, app complète) et **public** (image `apsys-qr-public`, miroir en lecture seule + Android). App mobile Android consomme `app/api/`.
- Commandes importantes :
  - Tests : `.venv/Scripts/python.exe -m pytest -q` (venv à la racine `D:\New project\.venv`).
  - Lint : `.venv/Scripts/python.exe -m ruff check .` (baseline tolérée ≈ 4 ruff résiduels).
  - ⚠️ Le `python`/`py` global (Windows Store) **n'a pas** pytest/ruff : toujours passer par `.venv`.
- Emplacement des variables d'environnement : préfixe **`APSYS_`** ; pas de MySQL local (les tests DB tournent sur SQLite/fixtures via `tests/conftest.py`).

## Architecture actuelle
- Points d'entrée : `app/main.py` (intranet), `app/public_main.py` (miroir public).
- Couches : `app/domain/` (métier pur + repositories), `app/web/routes/` (présentation intranet), `app/api/routes/` (API mobile), `app/core/` (config/db), `app/templates/`, `app/static/` (+ `app/static_internal/` servi **intranet seul** via `/internal-static`).
- Base de données : MySQL (prod) ; schéma auto-appliqué au démarrage (`ensure_*_schema`, `CREATE TABLE IF NOT EXISTS`) + scripts `database/*.sql`. Miroir public = remplacement complet (DELETE+INSERT).
- Front-end : templates Jinja, `app/static/js/app.js`, CSS asset versionné.
- Intégrations : génération QR/PDF (reportlab), police Liberation Sans via Dockerfile.
- Tests : `tests/` (pytest) — domaine/géométrie purs (toujours actifs) + rendu/sécurité/API/repos.

## Règles non négociables
- **Dépôt public** (`origin`) : ne JAMAIS y pousser secret, IP NAS, `/volume1/...`, domaine réel. `CLAUDE_TO_CODEX.md` est **gitignored**, local-only (contient IP NAS) — ne jamais le versionner.
- **Périmètre étiquettes / tâches ciblées** : ne pas toucher modèles SQLAlchemy, migrations, rôles/permissions, CSRF, routes métier, miroir public, API Android, design général, autres formats d'étiquette, sans validation explicite.
- **Déploiement outward** : l'agent **fournit** les commandes scp/ssh/rebuild, ne les exécute pas lui-même.
- **Versioning** : bump à chaque changement (`pyproject.toml` + `app/__init__.py` + `CHANGELOG.md`, + CSS asset si front). Coordination Codex : maj `CLAUDE_TO_CODEX.md` pour les missions back-end.
- **Grille étiquettes L6008** = gabarit Avery officiel (`AVERY_L6008_MM`). Ne JAMAIS modifier la grille pour « corriger » un décalage d'impression : c'est un problème de calage imprimante, pas de gabarit.

## Mémoires séparées par mission (convention 2026-06-26)
- **Ce fichier** = faits projet partagés + **session A** (protocole SKILL.md / audit technique / consolidation).
- **Mission « Directus → CMS natif »** (session B, worktree `zen-mirzakhani-3a3037`) → mémoire dédiée : [`MISSION_DIRECTUS_CMS.md`](MISSION_DIRECTUS_CMS.md). Ne pas dupliquer son contenu ici.
- But : éviter que deux sessions parallèles s'écrasent ce fichier (incident du 2026-06-26, résolu).
- **Canal de coordination inter-sessions** : [`SESSIONS_IA_SYNC.md`](SESSIONS_IA_SYNC.md) — registre des sessions, verrous souples par fichier, réservation de version, boîte aux lettres A↔B. À lire/mettre à jour avant d'éditer quand une autre session travaille dans le même arbre.

## Travail en cours — Session A (protocole SKILL.md + audit technique)
- Branche `main`, worktree `Claude repo/Claude repo`. Consolidation v2.5.0→v2.6.1 **commitée** (cf. « Lot terminé — Assainissement »).
- **Étiquettes L6008 NON revertées** : `AVERY_L6008_MM` bien présent sur `main` (commit `b403878`). L'ancienne note « reverté » était une fausse conclusion de la session B (worktree à `61a349f`, *avant* ce travail).
- **Re-vérification de l'audit A01→A29 contre v2.6.1 : TERMINÉE (2026-06-26).** 25 constats encore valides, **A19 et A23 résolus/périmés**, A18 partiel (seul l'index `emplacement` manque ; `updated_by_user_id` déjà indexé), A25 nuancé (`compatibility.css` est référencé dans `base.html`, pas mort). P0 réels = **A01** (MIME magic bytes), **A02** (export sans limite). A05 (EXPOSE 8080) trivial.
- **Lot 1 d'audit (P0) TERMINÉ et commité** (`1c3c7c8`) : A01 magic bytes (`sniff_asset_content_type` + durcissement `_validate_public_asset_file` dans `mirror_sync.py`), A02 export web en streaming (`export_rows_iter` dans `product.py` + `StreamingResponse` dans `web/routes/serial.py`, contrat mobile inchangé), A05 `EXPOSE 8000` (`Dockerfile`). +10 tests purs (`test_public_asset_validation.py`, `test_export_streaming.py`). Aucune régression (échecs environnementaux identiques).
- ⚠️ **Pas de bump de version pour le Lot 1** : `2.7.0` déjà pris par le travail NON commité de la session B (raccourcis). Le versioning/CHANGELOG des correctifs d'audit est **à reconcilier** avec la session B (fold dans 2.7.0 ou 2.7.1 après que B ait commité).

## Changements récents
- 7 commits sur `main` : `9fe060b` (gitignore) → `0f99505` (release 2.6.1) → `910893c` (réconciliation mémoire). Code easter-egg / manufacturing / logistique-bundle / labels figé ; `.gitignore` durci ; mémoires créées (`PROJECT_MEMORY.md` + `MISSION_DIRECTUS_CMS.md`).
- Contrats API/UI : aucun cassé. Données : table `manufacturing_sheets` (auto-créée via `ensure_*_schema`, déjà en prod via tarballs v2.6.0).

## Risques et dette technique
- **Filet de tests local faible** : sans MariaDB, 13 erreurs + plusieurs échecs (cf. baseline). Valider les corrections d'audit par tests ciblés purs + revue manuelle.
- **Dette d'audit** (re-vérifiée 2026-06-26) : 25 constats valides sur 29 (`docs/ai/AUDIT_TECHNIQUE_2026-06-26.md`, encore dans le worktree B). Résolus : A19 (build_serial_url unique), A23 (healthcheck public présent). Partiel : A18 (index `emplacement`). Nuancé : A25.
- **🔴 Coordination multi-sessions AGGRAVÉE** : la session B n'écrit pas que la mémoire — elle écrit du **code applicatif dans le même arbre de travail** (`app/domain/shortcuts.py`, `web/routes/shortcuts.py`, `admin.py`, `base.html`, bump `2.7.0`…), non commité, en parallèle de la session A. Pas de fichier en commun avec le Lot 1 (commité isolément), mais **contention sur les fichiers de version** (`pyproject`/`__init__`/`CHANGELOG`). Deux sessions IA dans le même répertoire = risque réel ; recommander à l'utilisateur d'isoler (worktrees/branches distincts) ou de séquencer les sessions.
- Couverture documentaire FR : modules historiques à documenter progressivement (SKILL.md §18.7).

## Prochaine étape exacte (session A)
- **Lot 1 fait** (`1c3c7c8`). **En attente** : (a) décision de coordination des 2 sessions, (b) push éventuel, (c) lot suivant. Plan restant :
  - **Lot 2 (P1, quick wins)** : A14 email-validator (`sav.py`), A12 UniqueConstraint modèle (`models.py`), A26 logs delete/reset users (`users.py`), A10 doc.
  - **Lot 3 (P1, infra outward)** : A07 service backup mariadb, A08 doc `--workers 1`, A22 pin `mariadb:11.4.x` (commandes fournies, non exécutées).
  - **Lot 4 (tests)** : A03/A17 (testcontainers MariaDB) — gros, débloque le filet de tests.
  - **Lot 5 (P2 refactor)** : A04 découpe mirror_sync, A09/A16 dédup upsert, A11 alembic, A21 dummy_verify, A06 date_fab, A13, A15.
  - **Lot 6 (P3)** : A20, A24, A25, A27, A28, A29, A18 (index emplacement).
- Tests : `.venv/Scripts/python.exe -m pytest -q` (baseline : 58 / 6 / 13).
