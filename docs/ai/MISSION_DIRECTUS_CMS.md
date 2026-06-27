# MÉMOIRE MISSION — Directus → CMS natif (session B)

> Mémoire **dédiée à la mission « Directus → CMS natif »** (session/worktree
> `zen-mirzakhani-3a3037`). Séparée de `PROJECT_MEMORY.md` pour éviter tout
> écrasement entre sessions parallèles (décision utilisateur 2026-06-26).
> Pour les faits **projet partagés** (stack, architecture, règles, baseline de
> tests), se référer à [`PROJECT_MEMORY.md`](PROJECT_MEMORY.md) — ne pas les
> dupliquer ici. Aucun secret/IP/domaine réel : dépôt public.

## Dernière mise à jour
- Date : 2026-06-27
- Branche de travail : **`feat/cms-natif-raccourcis`** (créée depuis `main` @ `27c7195`). Worktree `zen-mirzakhani-3a3037` (@ `61a349f`) laissé de côté/ignoré (décision utilisateur).
- État : **MISSION COMPLÈTE — Lots 1-4 COMMITÉS** sur `feat/cms-natif-raccourcis` (NON poussés) : `eaba7cc` (v2.7.0), `9ce2d48`+`6d67977` (v2.8.0), `914c39b` (v2.9.0), `c758b71` (v2.10.0). **Prochain : fusionner avec main (et session A) — décision et timing à confirmer avec l'utilisateur.**
- Versions : 2.6.1 → **2.7.0** (Lot 1) → **2.8.0** (Lots 2a+2b) → **2.9.0** (Lot 3). 2.7.1 réservé à session A.
- **Stratégie modèle (économie tokens, décidée avec l'utilisateur)** : Lot 2 = **Opus** (point chaud `_load_ui_texts`/cache, sécurité clé technique) ; Lots 3-4 = **Sonnet** (audit + suppressions mécaniques, risque faible). Pas de sous-agents (cold start plus cher que inline ici).
- Coordination : commits d'audit de session A isolés sur `origin/session-a-audit` ; ne pas les reprendre. Version 2.7.1 réservée à session A.

## Lot 1 — Raccourcis personnels : FAIT (2026-06-26)
- Créé : `app/domain/shortcuts.py` (registre pur, liste blanche clé→route→permission→icône→libellé, validation anti-URL/HTML, filtrage rôle), `app/domain/repositories/shortcuts.py` (`UserShortcutRepository`, réutilise table `user_dashboard_layouts` préfixe `user_shortcuts:` = AUCUNE migration), `app/web/routes/shortcuts.py` (`/raccourcis` GET + `/raccourcis/save` + `/raccourcis/reset`, CSRF, helper `resolve_shortcut_urls` via `request.url_path_for`), `app/templates/shortcuts/manage.html`, `tests/test_shortcuts.py` (18 tests purs).
- Modifié : `repositories/__init__.py` (export), `web/routes/__init__.py` (router), `web/routes/admin.py` (carte raccourcis dans contexte dashboard), `templates/admin/index.html` (carte « Mes raccourcis »), `templates/base.html` (lien nav), `CHANGELOG`/`pyproject`/`__init__` (2.7.0).
- Tests : **76 passés** (+18) ; 6 échecs / 13 erreurs = baseline environnementale inchangée (MariaDB/SQLite/PDF). Ruff `app/` clean.
- Limite assumée (à noter pour plus tard) : pas de drag-drop (ordre = champ numérique) ; icône non choisie par l'utilisateur (fixée au registre) ; ordre/visibilité testés au niveau domaine (persistance MySQL non testable en local sans MariaDB).

## Lot 2a — Hiérarchie de libellés : FAIT (2026-06-26, NON commité)
- Créé : `app/domain/ui_texts.py` (pur : `clean_overlay` + `resolve` cascade, validation par clés autorisées), `app/web/routes/ui_texts.py` (`/mes-libelles` GET + save + reset, CSRF, SCAN_ROLES), `app/templates/settings/user_ui_texts.html`, `tests/test_ui_texts.py` (8 tests purs).
- Modifié : `app/domain/repositories/settings.py` (surcouches rôle=`ui_texts_role:<role>` app_setting + user=`user_dashboard_layouts` page `user_ui_texts:labels` ; `resolved_ui_texts(user,role)` avec **cache (rôle,user) TTL 5s purgé à l'écriture** ; `inherited_ui_texts`, `user_ui_texts`, `set/reset_user_ui_texts`, `set_role_ui_texts` ; `invalidate_ui_texts_cache` purge aussi le cache résolu ; import `delete`/`UserDashboardLayout`/`ui_texts` resolver), `app/core/templating.py` (`_load_ui_texts(user)` → cascade ; `render()` lit l'user AVANT), `web/routes/__init__.py` (router), `base.html` (lien nav), `CHANGELOG`/`pyproject`/`__init__` (2.8.0).
- Cascade : défaut < global < rôle < utilisateur. Clé technique jamais modifiée. Compat totale (sans surcouche = comportement global actuel).
- **Lot 2b FAIT** (`6d67977`) : `/settings/libelles-roles` (superadmin) édite la surcouche rôle ; nouveau `role_ui_texts.html`, accesseur `role_ui_texts(role)`, routes dans `web/routes/ui_texts.py`, lien nav superadmin. Réutilise cascade+validation 2a. Piège `route_path` double-`?` évité (params, pas dans le chemin).
- Persistance MySQL (upserts/app_setting) non testable en local sans MariaDB → valider sur intranet.

## Objectif de la mission
- Remplacer le besoin couvert par Directus par une personnalisation **native** dans APSYS QR, puis retirer Directus proprement.

## Arbitrage reçu (2026-06-26)
- **Périmètre = combler les 3 manques réels uniquement** (pas de rebuild : l'essentiel existe déjà, cf. audit). Sans duplication (SKILL.md §14/§22).
- **Directus = rien d'actif / juste installé** côté NAS → **aucune migration de données** ; seulement une **sauvegarde de précaution** avant retrait.

## Plan validé — 4 lots (détail dans le compte rendu de session ; ordre additif → point chaud → retrait)
- **Lot 1 — Raccourcis personnels** ✅ FAIT (`eaba7cc`, v2.7.0).
- **Lot 2a — Hiérarchie de libellés** ✅ FAIT (`9ce2d48`). **Lot 2b — Libellés par rôle** ✅ FAIT (`6d67977`, v2.8.0).
- **Lot 3 — Filtrage widgets par permissions** ✅ FAIT (`914c39b`, v2.9.0). `MODULE_REQUIRED_ROLES` + `allowed_for_role()` + propagation rôle dans `get/save/validate/default_layout` + correction bug wipe-on-unknown + 16 tests purs.
- **Lot 4 — Retrait Directus** ✅ FAIT (`c758b71`, v2.10.0). App : retrait `directus_admin_url` (config + templating + cms.py + template) ; docs archivés (`docs/archive/`). NAS : commandes de sauvegarde+teardown documentées dans CHANGELOG (§2.10.0), à exécuter manuellement.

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
- Première action : **commiter le Lot 1** sur `feat/cms-natif-raccourcis` (en attente du « go » utilisateur ; rien n'est commité ni poussé). Puis valider en conditions réelles (intranet + MariaDB) car la persistance n'est pas testable en local.
- Ensuite : **Lot 2 — hiérarchie de libellés perso > rôle > global > défaut** (POINT CHAUD `templating._load_ui_texts` + cache ; clé technique jamais modifiée). Fichiers à ouvrir : `app/domain/repositories/settings.py` (bloc `ui_texts`), `app/core/templating.py`, route/UI admin.
- Tests à lancer : `tests/test_shortcuts.py` + baseline `pytest -q` (MariaDB absent en local → 6 échecs/13 erreurs environnementaux attendus).
- Contraintes Lot 2 : aucune clé technique modifiée, résolution en cascade testée, retour à la valeur héritée.
- Rien n'est poussé : ne pas pousser sans accord explicite + remote/branche précisés.
