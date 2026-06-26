# MÉMOIRE MISSION — Directus → CMS natif (session B)

> Mémoire **dédiée à la mission « Directus → CMS natif »** (session/worktree
> `zen-mirzakhani-3a3037`). Séparée de `PROJECT_MEMORY.md` pour éviter tout
> écrasement entre sessions parallèles (décision utilisateur 2026-06-26).
> Pour les faits **projet partagés** (stack, architecture, règles, baseline de
> tests), se référer à [`PROJECT_MEMORY.md`](PROJECT_MEMORY.md) — ne pas les
> dupliquer ici. Aucun secret/IP/domaine réel : dépôt public.

## Dernière mise à jour
- Date : 2026-06-26
- Branche de travail : **`feat/cms-natif-raccourcis`** (créée depuis `main` @ `27c7195`). Worktree `zen-mirzakhani-3a3037` (@ `61a349f`) laissé de côté/ignoré (décision utilisateur).
- État : **Étape 1 (audit) terminée + Lot 1 (raccourcis) IMPLÉMENTÉ et testé, NON commité, NON poussé.** Prochain : commit du Lot 1 puis Lot 2 (hiérarchie libellés).
- Version bumpée **2.6.1 → 2.7.0** (feature).

## Lot 1 — Raccourcis personnels : FAIT (2026-06-26)
- Créé : `app/domain/shortcuts.py` (registre pur, liste blanche clé→route→permission→icône→libellé, validation anti-URL/HTML, filtrage rôle), `app/domain/repositories/shortcuts.py` (`UserShortcutRepository`, réutilise table `user_dashboard_layouts` préfixe `user_shortcuts:` = AUCUNE migration), `app/web/routes/shortcuts.py` (`/raccourcis` GET + `/raccourcis/save` + `/raccourcis/reset`, CSRF, helper `resolve_shortcut_urls` via `request.url_path_for`), `app/templates/shortcuts/manage.html`, `tests/test_shortcuts.py` (18 tests purs).
- Modifié : `repositories/__init__.py` (export), `web/routes/__init__.py` (router), `web/routes/admin.py` (carte raccourcis dans contexte dashboard), `templates/admin/index.html` (carte « Mes raccourcis »), `templates/base.html` (lien nav), `CHANGELOG`/`pyproject`/`__init__` (2.7.0).
- Tests : **76 passés** (+18) ; 6 échecs / 13 erreurs = baseline environnementale inchangée (MariaDB/SQLite/PDF). Ruff `app/` clean.
- Limite assumée (à noter pour plus tard) : pas de drag-drop (ordre = champ numérique) ; icône non choisie par l'utilisateur (fixée au registre) ; ordre/visibilité testés au niveau domaine (persistance MySQL non testable en local sans MariaDB).

## Objectif de la mission
- Remplacer le besoin couvert par Directus par une personnalisation **native** dans APSYS QR, puis retirer Directus proprement.

## Arbitrage reçu (2026-06-26)
- **Périmètre = combler les 3 manques réels uniquement** (pas de rebuild : l'essentiel existe déjà, cf. audit). Sans duplication (SKILL.md §14/§22).
- **Directus = rien d'actif / juste installé** côté NAS → **aucune migration de données** ; seulement une **sauvegarde de précaution** avant retrait.

## Plan validé — 4 lots (détail dans le compte rendu de session ; ordre additif → point chaud → retrait)
- **Lot 1 — Raccourcis personnels** ✅ FAIT (cf. section ci-dessus).
- **Lot 2 — Hiérarchie de libellés** perso > rôle > global > défaut : étend `ui_texts` (aujourd'hui global). POINT CHAUD = `templating._load_ui_texts` (chemin de tous les rendus) + cache. Clé technique JAMAIS modifiée.
- **Lot 3 — Filtrage widgets par permissions** : vérifier/durcir (`ALLOWED_MODULES` n'a pas de champ permission aujourd'hui) ; retrait auto d'un widget devenu inaccessible.
- **Lot 4 — Retrait Directus** : app = retirer `directus_admin_url` + bouton + nettoyage docstring + archiver docs ; NAS = commandes de sauvegarde+teardown FOURNIES (non exécutées). Sauvegarde vérifiée AVANT toute suppression (§14).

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
