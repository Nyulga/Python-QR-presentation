# PROJECT MEMORY

> Mémoire opérationnelle du projet, destinée aux agents IA et aux nouvelles
> sessions (cf. `SKILL.md`). À lire avant toute reprise, à mettre à jour à la fin
> de chaque lot et avant toute compaction. Aucun secret, IP, token ou domaine
> réel ici : le dépôt `origin` est **public**.

## Dernière mise à jour
- Date : 2026-06-26
- Branche : `main`
- Dernier commit utile : `0f99505 chore(release): consolider la version 2.6.1` (HEAD). Arbre **propre**, rien poussé (commits locaux).
- État général : en cours — arbre assaini (travail v2.5.0→v2.6.1 enfin commité). **Prochain lot : re-vérifier l'audit technique 2026-06-26 contre l'arbre v2.6.1.**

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

## Travail en cours — ⚠️ DEUX sessions parallèles partagent cette mémoire
> Deux worktrees actifs se sont écrasé mutuellement ce fichier. **Source de vérité = le
> CODE puis Git** (SKILL.md §7), pas cette note. Vérifier avant d'agir.

### Session A — protocole SKILL.md + audit technique (worktree `Claude repo/Claude repo`, branche `main`)
- Consolidation v2.5.0→v2.6.1 **commitée** : cf. section « Lot terminé — Assainissement » plus haut (HEAD `0f99505`).
- **Le chantier étiquettes L6008 N'A PAS été reverté.** Vérifié : `app/domain/labels/geometry.py` sur `main` contient bien `AVERY_L6008_MM` (commit `b403878`). La note « reverté » (ancienne) venait de la session B dont le worktree est resté à `61a349f`, *avant* ce travail → fausse conclusion.
- Prochain lot : **re-vérifier l'audit technique 2026-06-26 contre l'arbre v2.6.1**.

### Session B — mission Directus → CMS natif (worktree `zen-mirzakhani-3a3037` @ `61a349f`)
- Étape 1 (audit/cartographie) terminée, **aucun code écrit**, en attente d'arbitrage de périmètre. Findings ci-dessous conservés (utiles, indépendants de la version).

### Résultat d'audit Directus (Étape 1, session B) — déterminant
- **Directus dans le code applicatif tracké = lien admin externe UNIQUEMENT** : setting `directus_admin_url` (`config.py`, env `APSYS_DIRECTUS_ADMIN_URL`/`DIRECTUS_ADMIN_URL`, vide par défaut) → injecté dans tous les templates (`templating.py`) + bouton « Ouvrir Directus » dans `templates/cms/intranet.html`. **L'app QR ne contacte JAMAIS Directus** (confirmé par commentaire config + absence d'appel HTTP). Classement : **B/D** (remplaçable / résidu sans impact runtime app).
- **Directus n'est dans AUCUN docker-compose tracké** (`docker-compose.yml`, `docker-compose.public.yml`). Il tourne depuis un dossier `directus/` **gitignoré** (db/uploads/extensions + `.env.directus.example` + extension `bootstrap-cms.mjs`), déployé séparément sur le NAS (doc `docs/DIRECTUS_CMS_DEPLOYMENT.md`, collections dans `docs/DIRECTUS_CMS_COLLECTIONS.md`). Retrait = infra outward (commandes fournies, non exécutées) + sauvegarde.
- **L'essentiel du module natif demandé EXISTE DÉJÀ** (risque majeur de duplication SKILL.md §14) :
  - *Libellés personnalisables* : `ui_text`/`ui_edit` (`templating.py`) + `AppSettingRepository` (`UI_TEXTS`, `default_ui_texts`/`DEFAULT_UI_TEXT_GROUPS` = registre à clés whitelistées, cache, validation longueur). ⚠️ **GLOBAL uniquement** — pas de hiérarchie perso > rôle > global (gap vs mission §5).
  - *Dashboard/widgets par utilisateur* : `PageModuleLayoutRepository` (`layout.py`) = registre `ALLOWED_MODULES` par page (liste blanche), grille 12 col, visibilité/ordre/position/taille, `get/save/reset_layout`, validation (refuse module inconnu/doublon/hors page), stocké dans table `UserDashboardLayout`. Couvre largement mission §6/§8.
  - *Colonnes de tableaux par utilisateur* : `TableColumnLayoutRepository` (idem, + `ui_key` par colonne).
  - *Mode personnalisation* : flags `ui_customizer_enabled` (tout user connecté) / `inline_ui_edit_enabled` (superadmin/admin) déjà posés dans `render()`.
  - *CMS éditorial* (ce que Directus faisait) : déjà natif via `CmsContentRepository`/`CmsMediaRepository` (contenus + médiathèque en base) — cf. `web/routes/cms.py`.
- **Vrais manques vs mission** : (1) hiérarchie de libellés perso/rôle/global ; (2) concept **raccourcis (shortcuts)** = INEXISTANT (aucun registre) ; (3) à VÉRIFIER : filtrage des modules/widgets par permissions effectives de l'utilisateur (§6 fin, §8).

## Changements récents
- **Session A** : 6 commits de consolidation v2.5.0→v2.6.1 sur `main` (`9fe060b`→`0f99505`, cf. « Lot terminé »). Code applicatif easter-egg / manufacturing / logistique-bundle / labels figé ; `.gitignore` durci ; mémoire projet créée.
- **Session B** : audit en lecture seule (aucun fichier applicatif modifié).
- Contrats API/UI impactés : aucun. Migrations / données : table `manufacturing_sheets` (auto-créée via `ensure_*_schema`, déjà en prod via tarballs v2.6.0).

## Risques et dette technique
- **Coordination multi-sessions** : deux worktrees écrivent ce même fichier → risque d'écrasement. À arbitrer avec l'utilisateur (brancher/isoler les mémoires ou les sessions).
- **Filet de tests local faible** : sans MariaDB, 13 erreurs + plusieurs échecs (cf. baseline). Valider les corrections d'audit par tests ciblés purs + revue manuelle.
- **Dette d'audit** : 29 anomalies A01→A29 (`docs/ai/AUDIT_TECHNIQUE_2026-06-26.md`), P0 = A01 (MIME magic bytes), A02 (export sans limite), A05 (EXPOSE 8080).
- **Mission Directus (session B)** : éviter la duplication (`layout.py`/`ui_text`/CMS natif existent déjà, SKILL.md §14) ; retrait Directus = infra outward NAS (sauvegarde + commandes fournies non exécutées).
- Couverture documentaire FR : modules historiques à documenter progressivement (SKILL.md §18.7).

## Prochaine étape exacte
- **Session A (active ici)** : re-vérifier l'audit technique 2026-06-26 contre l'arbre v2.6.1, anomalie par anomalie, puis proposer un plan de correction par lots.
  - Fichiers à ouvrir : `app/domain/mirror_sync.py` (A01/A04/A15), `app/domain/repositories/product.py` (A02/A13/A16), `Dockerfile` (A05), `app/web/routes/sav.py` (A14), `tests/conftest.py` (A03).
  - Tests : `.venv/Scripts/python.exe -m pytest -q` (baseline connue : 58 passés / 6 échecs / 13 erreurs).
- **Session B (en attente)** : arbitrage de périmètre Directus → CMS natif (combler 3 manques : hiérarchie libellés, raccourcis, filtrage par permissions ; OU autre).
