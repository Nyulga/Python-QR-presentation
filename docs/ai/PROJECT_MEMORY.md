# PROJECT MEMORY

> Mémoire opérationnelle du projet, destinée aux agents IA et aux nouvelles
> sessions (cf. `SKILL.md`). À lire avant toute reprise, à mettre à jour à la fin
> de chaque lot et avant toute compaction. Aucun secret, IP, token ou domaine
> réel ici : le dépôt `origin` est **public**.

## Dernière mise à jour
- Date : 2026-06-26
- Branche : `main`
- Dernier commit utile : `61a349f feat(logistique): rail d'actions V2 (v2.4.0)` (HEAD) ; modifs locales non commitées en cours (étiquettes L6008 v2.6.1).
- État général : en cours — lot « calage étiquettes L6008 » terminé côté code, en attente de validation par impression réelle.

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

## Travail en cours
- Objectif actuel : **Mission Directus → CMS natif** (Étape 1 : audit/cartographie terminé, en attente d'arbitrage de périmètre avant tout dev).
- État : **audit terminé, AUCUN code écrit**. Question de périmètre bloquante posée à l'utilisateur.
- Note : le chantier étiquettes L6008 (offset, grille mm) a été **annulé/reverté** par l'utilisateur — `geometry.py`/`test_labels_geometry.py` sont revenus à l'état d'origine (points mesurés en dur, pas de `AVERY_L6008_MM`, pas de `PRINT_OFFSET`). Ne pas réappliquer sans demande explicite.

### Résultat d'audit Directus (Étape 1) — déterminant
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
- Fichiers créés : `docs/ai/PROJECT_MEMORY.md`.
- Aucun fichier applicatif modifié dans cette mission (audit en lecture seule).
- Contrats API/UI impactés : aucun. Migrations / données : aucune.

## Risques et dette technique
- **Risque #1 (duplication)** : construire un « CMS natif » from scratch dupliquerait `layout.py` + `ui_text` + CMS éditorial. À éviter (SKILL.md §14/§22) → cibler uniquement les vrais manques.
- Le retrait Directus touche de l'**infra outward non versionnée** (NAS) : sauvegarde obligatoire (§14) avant tout, commandes fournies mais non exécutées par l'agent.
- Couverture documentaire FR : modules historiques à documenter progressivement (SKILL.md §18.7).

## Prochaine étape exacte
- Première action : **obtenir l'arbitrage de périmètre** (question posée) — savoir ce que Directus fait réellement encore côté NAS et si le besoin = combler les 3 manques OU autre chose.
- Fichiers à ouvrir si reprise : `app/domain/repositories/layout.py`, `app/core/templating.py`, `app/domain/repositories/settings.py` (bloc `ui_texts`), `app/web/routes/cms.py`, `docs/DIRECTUS_CMS_COLLECTIONS.md`.
- Tests à lancer : `.venv/Scripts/python.exe -m pytest -q` (baseline avant toute modif).
- Critère de fin Étape 1 : périmètre validé + plan par lots approuvé.
