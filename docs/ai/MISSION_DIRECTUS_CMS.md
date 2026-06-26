# MÉMOIRE MISSION — Directus → CMS natif (session B)

> Mémoire **dédiée à la mission « Directus → CMS natif »** (session/worktree
> `zen-mirzakhani-3a3037`). Séparée de `PROJECT_MEMORY.md` pour éviter tout
> écrasement entre sessions parallèles (décision utilisateur 2026-06-26).
> Pour les faits **projet partagés** (stack, architecture, règles, baseline de
> tests), se référer à [`PROJECT_MEMORY.md`](PROJECT_MEMORY.md) — ne pas les
> dupliquer ici. Aucun secret/IP/domaine réel : dépôt public.

## Dernière mise à jour
- Date : 2026-06-26
- Worktree : `Claude repo/.claude/worktrees/zen-mirzakhani-3a3037` (branche `claude/zen-mirzakhani-3a3037` @ `61a349f`).
- État : **Étape 1 (audit/cartographie) terminée, AUCUN code écrit.** En attente d'arbitrage de périmètre.

## Objectif de la mission
- Évaluer le remplacement de Directus par un CMS/personnalisation **natif** dans l'app APSYS QR.
- Décision bloquante en attente : ce que Directus fait *réellement* encore côté NAS, et si le besoin = combler les manques identifiés OU autre chose.

## Résultat d'audit (Étape 1) — déterminant
- **Directus dans le code applicatif tracké = lien admin externe UNIQUEMENT** : setting `directus_admin_url` (`config.py`, env `APSYS_DIRECTUS_ADMIN_URL`/`DIRECTUS_ADMIN_URL`, vide par défaut) → injecté dans tous les templates (`templating.py`) + bouton « Ouvrir Directus » dans `templates/cms/intranet.html`. **L'app QR ne contacte JAMAIS Directus** (confirmé : commentaire config + absence d'appel HTTP). Classement : **B/D** (remplaçable / résidu sans impact runtime app).
- **Directus n'est dans AUCUN docker-compose tracké** (`docker-compose.yml`, `docker-compose.public.yml`). Il tourne depuis un dossier `directus/` **gitignoré** (db/uploads/extensions + `.env.directus.example` + extension `bootstrap-cms.mjs`), déployé séparément sur le NAS (doc `docs/DIRECTUS_CMS_DEPLOYMENT.md`, collections dans `docs/DIRECTUS_CMS_COLLECTIONS.md`). Retrait = infra outward (commandes fournies, non exécutées) + sauvegarde.
- **L'essentiel du module natif demandé EXISTE DÉJÀ** (risque majeur de duplication SKILL.md §14) :
  - *Libellés personnalisables* : `ui_text`/`ui_edit` (`templating.py`) + `AppSettingRepository` (`UI_TEXTS`, `default_ui_texts`/`DEFAULT_UI_TEXT_GROUPS` = registre à clés whitelistées, cache, validation longueur). ⚠️ **GLOBAL uniquement** — pas de hiérarchie perso > rôle > global (gap vs mission §5).
  - *Dashboard/widgets par utilisateur* : `PageModuleLayoutRepository` (`layout.py`) = registre `ALLOWED_MODULES` par page (liste blanche), grille 12 col, visibilité/ordre/position/taille, `get/save/reset_layout`, validation (refuse module inconnu/doublon/hors page), stocké dans table `UserDashboardLayout`. Couvre largement mission §6/§8.
  - *Colonnes de tableaux par utilisateur* : `TableColumnLayoutRepository` (idem, + `ui_key` par colonne).
  - *Mode personnalisation* : flags `ui_customizer_enabled` (tout user connecté) / `inline_ui_edit_enabled` (superadmin/admin) déjà posés dans `render()`.
  - *CMS éditorial* (ce que Directus faisait) : déjà natif via `CmsContentRepository`/`CmsMediaRepository` (contenus + médiathèque en base) — cf. `web/routes/cms.py`.
- **Vrais manques vs mission** : (1) hiérarchie de libellés perso/rôle/global ; (2) concept **raccourcis (shortcuts)** = INEXISTANT (aucun registre) ; (3) à VÉRIFIER : filtrage des modules/widgets par permissions effectives de l'utilisateur (§6 fin, §8).

## Risques et dette technique
- **Risque #1 (duplication)** : construire un « CMS natif » from scratch dupliquerait `layout.py` + `ui_text` + CMS éditorial. À éviter (SKILL.md §14/§22) → cibler uniquement les vrais manques.
- Le retrait Directus touche de l'**infra outward non versionnée** (NAS) : sauvegarde obligatoire (§14) avant tout ; commandes fournies mais non exécutées par l'agent.

## Prochaine étape exacte
- Première action : **obtenir l'arbitrage de périmètre** — savoir ce que Directus fait réellement encore côté NAS et si le besoin = combler les 3 manques OU autre chose.
- Fichiers à ouvrir si reprise : `app/domain/repositories/layout.py`, `app/core/templating.py`, `app/domain/repositories/settings.py` (bloc `ui_texts`), `app/web/routes/cms.py`, `docs/DIRECTUS_CMS_COLLECTIONS.md`.
- Tests à lancer : `.venv/Scripts/python.exe -m pytest -q` (baseline connue, cf. `PROJECT_MEMORY.md`).
- Critère de fin Étape 1 : périmètre validé + plan par lots approuvé.
