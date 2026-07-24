# BRIEF — Fiche publique : la plaque comme surface UNIQUE (+ affichage obligatoire gouverné)

> Émis le 2026-07-24 par la coordination backend (Fable 5). **Lot BACKEND, duo backend.**
> Worktree `D:\fiche-plaque`, branche `feat/fiche-plaque-unique`, base `124ba55` = main =
> **v1.33.0** = prod NAS. Aucun secret / URL / IP dans le lot. **Aucune migration Alembic**
> (le contenu plaque est un AppSetting JSON, pas de schéma).

## 0. But & décisions PO (FIGÉES — validées le 2026-07-24)

Le PO veut **une seule surface publique gouvernée** sur la fiche produit `/p/{token}` : la
**plaque signalétique**. Aujourd'hui la fiche affiche les données produit DEUX fois (plaque +
mini-cartes redondantes en dessous). Quatre décisions :

- **D1** — **Retirer les mini-cartes** de la fiche publique. La plaque devient le seul affichage
  des données produit. Blocs **Média/Ressources** et **Contact SAV** INCHANGÉS.
- **D2** — La plaque a deux natures de contenu (déjà le cas dans le code, à préserver) :
  - **bloc identité fabricant** = lignes `text` GLOBALES (toutes plaques), texte libre saisi dans
    l'onglet fiche publique, **hors garde-fou Sync SQL** (les lignes `text` s'affichent toujours) ;
  - **autres champs** = lignes `field` qui pointent un champ produit, **soumises au garde-fou
    Sync SQL** (affichées seulement si le champ est synchronisé — filtre déjà en place).
- **D3** — Nouvel **interrupteur « affichage obligatoire »** sur des parties de la plaque,
  activable **admin / super admin UNIQUEMENT** (opérateur exclu). Garantit qu'une partie (le bloc
  identité fabricant en priorité) ne peut pas disparaître de la plaque.
- **D4** — Conflit « obligatoire » vs champ produit NON synchronisé : **Sync SQL gagne** (le champ
  ne s'affiche pas) **+ une ALERTE est levée pour l'admin/super-admin** (mini-Sentry). L'obligatoire
  ne force JAMAIS l'affichage d'un champ non autorisé. **Le garde-fou Sync SQL reste inviolable.**

## 1. Modèle / effort

**Claude Opus 4.8, effort medium.** Le lot est de taille moyenne mais porte un **invariant de
sécurité** (le garde-fou Sync SQL ne doit jamais pouvoir être contourné) et plusieurs couches
(template JSON, éditeur, permissions, synchro, alerte). Les 3 points de vigilance du §7 doivent
être traités avec soin ; escalade au coordinateur en cas d'ambiguïté.

## 2. Contexte technique (cartographié — chemins réels dans `D:\New project`)

- **Fiche publique** `/p/{public_token}` → `app/public_main.py:495` rend `product/show.html`. La
  vue publique est la branche **`{% if mirror_public %}`** (`show.html:27-178`, commentée « ne pas
  modifier » — on la modifie ici, autorisé PO). La vue intranet est le `{% else %}` (l.180+),
  **hors périmètre**.
- **Mini-cartes à retirer** : `show.html:118-135` (commentaire `{# ═══ CARTES D'INFOS ═══ #}`,
  `{% if payload %}` … `{% endif %}`). Ce bloc **ne dépend que de `payload`** (défini `show.html:48`),
  utilisé NULLE PART ailleurs. **`values`** (hero + plaque) et le hero/plaque ne dépendent PAS de
  `payload` — ne pas y toucher.
- **Plaque = template global** : AppSetting JSON clé `nameplate_template`
  (`NameplateRepository`, `app/domain/repositories/nameplate.py`). `template()` (nameplate.py:84)
  retourne `{enabled, made_in_france, sections:[{title, rows:[{label, kind, value}]}]}`. `kind` ∈
  `_ROW_KINDS = ("text","field","specs")` (nameplate.py:43). Le bloc identité fabricant = 4 lignes
  `text` de la section « Identité » (`_default_template`, nameplate.py:46-74).
- ⚠️ **`_clean_sections` (nameplate.py:135-161) whiteliste STRICTEMENT les clés** (`label/kind/value`
  par row, `title/rows` par section). **Toute clé non gérée y est SUPPRIMÉE à la sauvegarde** →
  c'est le point de passage obligé pour un nouveau flag.
- **Filtrage Sync SQL des lignes `field`** : `resolve_sections(..., allowed_fields=...)`
  (nameplate.py:178-226) — une ligne `field` dont la clé n'est pas dans `allowed_fields` est
  écartée (nameplate.py:213-214). Les lignes `text` passent toujours.
- **Synchro miroir** : `_sync_public_product_sheets` (`app/domain/mirror_sync.py:723`) construit
  `allowed_nameplate_fields = set(selected_fields) | ({reference_code, reference_designation} si
  publish_reference)` (mirror_sync.py:740-742) puis appelle `resolve_sections(..., allowed_fields=)`
  par produit (mirror_sync.py:917-922). Le template et `allowed_nameplate_fields` sont **globaux**
  (une valeur par run de synchro).
- **Éditeur** : `app/templates/settings/public_product_sheet.html` (+ `static/js/nameplate-editor.js`
  qui sérialise les rows en JSON dans l'input caché `template_json`). Sauvegarde : POST
  `/settings/nameplate-identity` → `settings_nameplate_identity_save` (settings.py:350) →
  `enregistrer_identite_plaque` (`app/application/settings/fiche_publique.py:111`) →
  `repo.set_template(...)`. **Permission actuelle de toute l'édition plaque = `reglages.modifier`.**
- **Alerte mini-Sentry** : `record_system_event(category, message, *, severity="error",
  metadata=None, dedup_key=None)` (`app/core/logging.py:571`). Écrit dans `error_logs`, visible
  `/admin/bugs` (`app/web/routes/logs.py`, perm `journal.consulter`). Patron d'incohérence de config
  = mission P0-1 (`app/application/settings/portal_auto_grant.py:103`, catégorie `"portal"`,
  `severity="warning"`, `dedup_key=…`). Catégories autorisées : mirror/backup/migration/archive/
  portal/system. **⚠️ NE JAMAIS appeler depuis `app/public_main.py`** (isolation F3 — écrirait dans
  la base principale). `mirror_sync` s'exécute côté intranet → appel autorisé là.
- **Permissions** : registre `app/domain/permissions.py`. Domaine « Réglages » : `reglages.modifier`
  (édition générale), **`reglages.systeme`** (« réglages système / miroir public », détenu par
  `admin` par défaut, jamais par `operateur`). `SUPERADMIN_ROLE = "superadmin"` court-circuite tout
  (permission_resolver.py:38,86). Le template settings reçoit déjà `is_superadmin` (settings.py:305).

## 3. Livrable D1 — retirer les mini-cartes

- Supprimer le bloc `show.html:118-135` (mini-cartes). Retirer aussi le `{% set payload = ... %}`
  devenu inutile (`show.html:48`) **après avoir vérifié** qu'aucune autre partie du template
  n'utilise `payload` (grep : seules occurrences = l.48/119/121).
- **NE PAS toucher** `values`, le hero, la plaque, les blocs Média/Ressources, Contact SAV, QC.
- **Nettoyage miroir (optionnel, prudent)** : `public_mirror.py:_map_public_product_row` retourne
  une clé `"payload"` (visible_payload) désormais inutilisée par le template. Tu PEUX cesser de la
  retourner (public_mirror.py:96) **à condition de vérifier** que `values`/hero/plaque (issus du
  même `payload_json`) restent intacts. En cas de doute, laisse la donnée au miroir et contente-toi
  du retrait template — zéro risque. Déclare ton choix.

## 4. Livrable D2/D3 — flag « affichage obligatoire » sur la plaque

- **Modèle** : ajouter un flag booléen `mandatory` au niveau **ligne** (row) du template plaque.
  (Si tu juges plus naturel de l'exposer aussi au niveau **section** pour couvrir « le bloc identité
  fabricant » d'un coup, c'est un variant acceptable à déclarer — mais le niveau row est le minimum.)
- **⚠️ `_clean_sections` (nameplate.py:135-161)** : ajouter `mandatory` à la normalisation
  (lecture + ré-émission) SINON il est effacé à chaque sauvegarde. C'est le point critique du lot.
  Défaut `False`. Idem si tu ajoutes un flag section.
- **Éditeur** (`public_product_sheet.html` + `nameplate-editor.js`) : exposer une case « obligatoire »
  par ligne (et/ou section), **rendue et modifiable UNIQUEMENT** pour un utilisateur habilité (voir
  permission ci-dessous). Sérialiser le flag dans `template_json`.

### Permission — « admin / super admin uniquement » (D3)
- L'édition **normale** de la plaque reste `reglages.modifier`.
- **Poser/retirer un flag `mandatory`, ou supprimer une ligne actuellement `mandatory`, exige
  `reglages.systeme`** (détenu par admin + superadmin par défaut, jamais par operateur). C'est le
  cran « admin/super-admin » demandé, sans créer de nouvelle permission.
- **Enforcement SERVEUR (ne pas faire confiance au client)** : dans `enregistrer_identite_plaque` /
  `set_template`, si l'utilisateur **n'a pas** `reglages.systeme`, **fusionner** avec le template
  stocké de sorte que le POST ne puisse NI ajouter/retirer un `mandatory`, NI supprimer une ligne
  aujourd'hui `mandatory`. Autrement dit : un `reglages.modifier` seul peut éditer le contenu, mais
  **jamais** dénouer une obligation. Un test doit le prouver.
- Passer au template le fait que l'utilisateur a `reglages.systeme` (à côté de `is_superadmin`) pour
  conditionner l'affichage de la case.

## 5. Livrable D4 — alerte quand un champ obligatoire n'est pas synchronisé

- **Détection GLOBALE, une fois par synchro** (pas par produit) : le template et
  `allowed_nameplate_fields` sont globaux. Dans `_sync_public_product_sheets`
  (`mirror_sync.py`, là où `allowed_nameplate_fields` et `nameplate_template` sont en portée,
  ~l.740/906), parcourir les lignes `field` du template marquées `mandatory` et, pour chacune dont
  la clé **n'est pas** dans `allowed_nameplate_fields` :
  - `record_system_event("system", "<message clair : champ obligatoire '<clé>' non publié par Sync
    SQL — la plaque ne l'affichera pas>", severity="warning", metadata={"field": key, ...},
    dedup_key=f"nameplate_mandatory_unsynced|{key}")`.
  - **dedup_key par clé de champ** (un groupe d'alerte par champ incohérent, pas un par produit).
  - Appel **depuis la synchro intranet uniquement** (jamais `public_main`).
- **Aucune modification du comportement d'affichage** : `resolve_sections` continue de filtrer les
  lignes `field` non autorisées (Sync SQL gagne). Le flag `mandatory` ne fait qu'**alerter** ici et
  **verrouiller** dans l'éditeur (§4). Il ne force jamais l'affichage. Les lignes `text` (identité
  fabricant) s'affichent toujours et ne déclenchent aucune alerte.

## 6. Tests (obligatoires, dans ce lot)

- **`_clean_sections` round-trip** : un template avec `mandatory: true` sur une ligne survit à
  `set_template`→`template()` (le flag n'est PAS effacé) ; `mandatory` absent → `False`.
- **Enforcement permission** : un utilisateur `reglages.modifier` sans `reglages.systeme` ne peut ni
  poser/retirer `mandatory`, ni supprimer une ligne `mandatory` (le save fusionne/préserve) ; un
  utilisateur `reglages.systeme` (ou superadmin) le peut.
- **Alerte synchro** : template avec une ligne `field` `mandatory` dont la clé n'est PAS dans
  `allowed_nameplate_fields` → `record_system_event` appelé 1× avec le bon `dedup_key` (spy/mock) ;
  si la clé EST synchronisée → aucun appel ; ligne `text` `mandatory` → aucun appel ; détection une
  seule fois par run (pas par produit).
- **Affichage inchangé** : `resolve_sections` filtre toujours les `field` non autorisés (Sync SQL
  gagne), même marqués `mandatory`.
- **Template public** : rendu de `product/show.html` en mode `mirror_public` — le bloc mini-cartes a
  disparu ; hero + plaque + Média + SAV toujours rendus ; aucune erreur Jinja si `payload` absent.
- **Non-régression** : synchro miroir (caractérisation SYNC-SQL) et fiche publique restent vertes ;
  garde-fou `tests/test_architecture_garde_fous.py` vert.

**Grille de travail tests (règle des briefs)** : ciblés pendant le dev → `uv run pytest -m "unit and
not slow"` avant chaque commit → **suite complète finale = UN SEUL `uv run pytest` sans `-m`, EN
AVANT-PLAN, chiffre complet dans la note**. Tout découpage = écart déclaré ET doit couvrir
`-m concurrency`.

## 7. Points de vigilance (les 3 pièges du lot)

1. **`_clean_sections` efface les clés inconnues** → sans gestion explicite, `mandatory` disparaît
   silencieusement à la 1re sauvegarde. C'est LE piège n°1.
2. **Isolation F3** : `record_system_event` JAMAIS depuis `app/public_main.py`. L'alerte se lève
   dans la synchro intranet (`mirror_sync`), qui tourne côté principal.
3. **Ne jamais laisser l'obligatoire contourner Sync SQL** (D4). Le filtre `resolve_sections`
   (nameplate.py:213-214) reste l'autorité d'affichage ; `mandatory` = alerte + verrou éditeur, pas
   un override. Un test doit garantir qu'un champ non synchronisé marqué obligatoire NE s'affiche PAS.

## 8. Versioning

Bump mineur : `pyproject.toml` + `app/__init__.py` + `CHANGELOG.md` + **`uv.lock`** (ne pas oublier,
cf. incident C4bis). **Numéro visé : `1.34.0`** — ⚠️ **le lot SAV S2 vise aussi 1.34.0**. Prendre le
prochain mineur libre **au moment de l'intégration** selon l'état réel de `main` ; le coordinateur
tranche l'ordre si les deux visent le même numéro (patron C4bis/mirror-statut). Le signaler dans la
note.

## 9. Interdits / garde-fous

- Pas de migration (contenu = AppSetting JSON). Ne pas toucher la vue intranet de `show.html`
  (`{% else %}`), ni `values`/hero/plaque, ni les blocs Média/SAV/QC.
- Aucun `commit`/`rollback` hors couche application ; les cas d'usage/settings portent la
  transaction. `record_system_event` jamais depuis l'app publique.
- Le garde-fou Sync SQL reste l'autorité d'affichage (D4). `mandatory` ne force jamais un affichage.
- Pas de `git add -A` ; indexe seulement les fichiers du lot. Branche parallèle, jamais `main`.
  Aucun push sans revue indépendante + GO PO.
- Hygiène Docker : jamais de `docker stop`/`rm` par filtre global (Ryuk nettoie les testcontainers ;
  ne touche que tes conteneurs par id exact). Aucun secret / IP NAS réelle dans les fichiers trackés.

## 10. Livraison attendue

Fichiers touchés + diff exact ; `pytest` complet vert (chiffre, un seul run sans `-m`) ; ruff vert ;
version bumpée (4 fichiers, numéro confirmé à l'intégration) ; note de livraison §11 remplie
(choix nettoyage miroir §3, niveau row vs section du flag, enforcement permission, détection alerte,
écarts TOUS déclarés). **Déploiement NAS visible** ensuite (code-only : rebuild apsys-qr +
apsys-qr-public, une synchro, recette navigateur : mini-cartes disparues, plaque intacte, case
obligatoire visible pour admin, alerte sur misconfig). Puis arrêt sur « Revue fiche-plaque ».

## 11. Note de livraison (remplie par l'exécuteur — 2026-07-24)

### Fichiers touchés
- **D1** `app/templates/product/show.html` — retrait du bloc mini-cartes + du
  `{% set payload %}` (vue `mirror_public` uniquement ; `{% else %}` intranet
  intact).
- **D2/D3** `app/domain/repositories/nameplate.py` — `mandatory` géré dans
  `_clean_sections` ; `set_template(..., can_edit_mandatory=)` + gel
  `_merge_preserving_mandatory` / `_row_signature`. `app/application/settings/
  fiche_publique.py` — passe `can_edit_mandatory`. `app/web/routes/settings.py` —
  calcule `reglages.systeme` (route + contexte template `nameplate_can_mandatory`).
  `app/templates/settings/public_product_sheet.html` — case « Obligatoire »
  conditionnelle + cadenas ; bump cache-buster JS 1.34.0.
  `app/static/js/nameplate-editor.js` — sérialise `mandatory`.
- **D4** `app/domain/mirror_sync.py` — `_alert_unsynced_mandatory_fields` appelé
  1×/run dans `_sync_public_product_sheets`.
- **Tests** `tests/test_nameplate_mandatory.py` (16 cas purs),
  `tests/test_nameplate_mandatory_http.py` (1 cas HTTP bout-en-bout),
  `tests/test_public_sheet_plaque_only.py` (3 rendus Jinja réels),
  `tests/test_portal_web_search.py` (assertion de contenu alignée sur D1 global).
- **Version** `pyproject.toml` + `app/__init__.py` + `CHANGELOG.md` + `uv.lock`
  → **1.34.0**.

### Choix & décisions (tous les écarts déclarés)
1. **Nettoyage miroir §3 = CHOIX ZÉRO-RISQUE** : `public_mirror.py` continue de
   retourner la clé `payload` (non modifié). `values`/hero/plaque proviennent du
   même `payload_json` ; seul le template cesse d'utiliser `payload`. Aucun risque.
2. **Niveau du flag = ROW** (minimum du brief). Pas de flag section : le gel de
   `_merge_preserving_mandatory` couvre déjà « une ligne obligatoire ne peut pas
   disparaître », y compris si toute la section Identité est retirée (réintroduite).
3. **Permission D3 = `reglages.systeme`** (pas de nouvelle permission, comme
   demandé). ⚠️ **Écart de fait vs le brief §2/§4** : `reglages.systeme` est au
   seed **superadmin uniquement** (migration `0021` / `permissions.py`), PAS
   admin-par-défaut comme l'affirme le brief. C'est cohérent : toute la config
   Sync SQL (`/settings/mirror-sync`) est déjà gouvernée par `reglages.systeme`.
   Donc **par défaut seul le superadmin** peut poser/dénouer une obligation ;
   un admin l'obtient si on lui délègue `reglages.systeme` via l'UI des rôles.
   « Opérateur exclu » : garanti (il n'a ni `reglages.modifier` ni `.systeme`).
   Aucune migration n'est faite pour élargir le seed (interdit + hors périmètre).
4. **Détection alerte D4 = GLOBALE, 1×/run**, dédupliquée par clé de champ
   (`dedup_key=nameplate_mandatory_unsynced|<clé>`), gardée par `enabled`
   (plaque désactivée ⇒ rien affiché ⇒ pas de bruit). Jamais depuis `public_main`.
5. **RÉGRESSION découverte + décision PO** : le brief §2/§3 affirme que le bloc
   mini-cartes (`payload`) n'est « utilisé NULLE PART ailleurs » — **faux** :
   l'espace **client portail** (`app/portal_web/routes.py:401`) rend le MÊME
   `product/show.html` en `mirror_public`. Le retrait cassait
   `test_portal_web_search.py::test_fiche_produit_autorisee_rendue_sans_aucun_token`
   (le produit « Muza » ne s'affichait que via les cartes). **Décision PO
   2026-07-24 : appliquer D1 GLOBALEMENT (public + portail), MAJ du test.**
   L'assertion de contenu vérifie désormais n° série + « Driver » (rendus par le
   hero) ; les garde-fous sécurité A9 (aucun token/URL QR) restent intacts.

### Invariant de sécurité (piège n°3)
`resolve_sections` reste la SEULE autorité d'affichage : un `field` marqué
`mandatory` mais hors `allowed_fields` **n'est pas affiché** (test dédié). Le flag
`mandatory` n'alerte (D4) et ne verrouille l'éditeur (D3) que — il ne force jamais
un affichage. Le garde-fou Sync SQL est inviolable.

### Tests
- Ciblés en dev (`-m "unit and not slow"`) puis suites liées.
- **Suite complète finale = UN SEUL `uv run pytest` sans `-m`, en avant-plan :
  `1634 passed, 0 failed` en 1 h 25 min 22 s** (inclut MariaDB integration +
  concurrency, Docker up ; 1 warning = dépréciation upstream `conftest_mariadb`
  connue). Aucun découpage. **ruff : all checks passed.** `uv lock --check` : OK.

### Versioning
Bump `1.33.0 → 1.34.0` sur les 4 fichiers (dont `uv.lock`). ⚠️ **SAV S2 vise
aussi 1.34.0** : prendre le prochain mineur libre à l'intégration selon l'état
réel de `main` ; le coordinateur tranche l'ordre (patron C4bis/mirror-statut).

### Git
Branche `feat/fiche-plaque-unique`, 5 commits atomiques (D1 / D2-D3 / D4 / tests /
release). **Aucun push** — en attente de revue indépendante + GO PO.

### Reste (hors périmètre exécuteur)
Déploiement NAS code-only (rebuild `apsys-qr` + `apsys-qr-public`, une synchro) +
recette navigateur (mini-cartes disparues, plaque intacte, case obligatoire
visible pour habilité, alerte sur misconfig) : étape PO après GO.
