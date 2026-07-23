# Suivi des modifications — APSYS QR Intranet

> But de ce document : éviter de re-scanner toute la base à chaque session.
> Il consigne **ce qui a été changé**, **pourquoi**, et les **faits d'architecture**
> coûteux à redécouvrir (couplages, ce qu'il ne faut PAS toucher).

---

## v2.3.0 — Recalibrage du générateur d'étiquettes L6008 + nom produit (familles ou libre)

> ⚠️ **Partiellement caduc depuis v1.29.1 (lot R2).** Le découpage du paquet, la
> géométrie de grille et le QR décrits ci-dessous restent exacts, mais **le contenu
> des deux lignes de texte a changé** : ligne haute = numéro de série (gras), ligne
> basse = code de vérification ; **le nom produit ne figure plus sur l'étiquette**
> (donc plus de `_fit_product_name`, plus de champ « famille produit » dans l'UI,
> plus de `product_families` dans `serials_generate`). La police s'ajuste
> automatiquement (`renderer.fit_font_size`) pour ne jamais franchir la marge avant
> le QR, et la génération plafonne les séries à 10 caractères. Détail complet :
> `CHANGELOG.md` § 1.29.1.

**Intention métier.** Garder toute la logique métier (génération de serials, URL QR,
exports, droits) et rendre la planche physiquement fidèle au gabarit Avery de référence,
avec un **QR nettement plus grand et fiable**. En plus : le nom imprimé se choisit dans la
**liste des familles produit** ou en **saisie libre**.

### Où ça vit maintenant (évite un re-scan)
- L'ancien fichier monolithique `app/domain/labels.py` est devenu le **paquet**
  `app/domain/labels/` :
  - `geometry.py` — **toutes** les constantes/coordonnées L6008, **sans reportlab**
    (donc importable/testable partout). `LABEL_LAYOUT` = positions internes par élément.
  - `qr.py` — QR **vectoriel** (`draw_qr`) + `validate_module_size` (lève `LabelDataError`
    si module < 0,25 mm). Niveau M, zone de silence ≥ 4 modules.
  - `fonts.py` — `label_fonts()` enregistre Liberation Sans (chemins conteneur / bundle /
    Arial dev Windows) avec **repli Helvetica**. Résultat mémoïsé.
  - `renderer.py` — `serial_labels_pdf` + `_draw_l6008_label` (fond blanc + QR + textes +
    pictos PNG). Ajustement du nom produit sur une ligne (`_fit_product_name`).
  - `documents.py` — `manufacturing_finish_sheet_pdf` + `bundle_label_pdf` (déplacés
    **verbatim** ; le bundle réutilise `qr.draw_qr`). Comportement inchangé.
  - `serials.py` — `build_label_rows()` : garantit **affiché == encodé** (une seule source).
  - `validation.py` — `grid_issues()` / `data_issues()` (purs).
  - `__init__.py` — ré-exporte les 3 fonctions publiques en **import paresseux** (PEP 562)
    pour que `geometry`/`validation` n'aient pas besoin de reportlab.
- **NE PAS** redupliquer la construction d'URL : le renderer reçoit `url_for_serial`
  (déjà branché sur `build_serial_url`, `app/domain/services.py`). Pas d'accès DB/HTTP/droits
  dans le renderer.

### Géométrie mesurée (au niveau des opérateurs du PDF de référence)
- Cellule 72 × 28,34646 pt (25,4 × 10 mm) ; col0 à x = 24 pt ; marge haute 38,36 pt.
- **Pas X = 79,2 pt** (PAS 28 mm), **Pas Y = 28,34646 pt**. 7×27 = 189.
- Boîte QR **30,625 pt** (10,80 mm) en local cellule (41,5 ; −1,35) → col0 absolu x = 65,5 /
  haut-page 37,432 (= les constantes de mission). La boîte dépasse la cellule par le bas
  (cadre blanc, **transparent à l'impression** — confirmé client, donc sans gêne).
- Textes (local cellule) : nom produit Arial 6 pt baseline ~(19,68 ; 12,77) ; serial
  Arial-Bold 6,07 pt baseline ~(18,15 ; 4,92) ; « innled.fr » vertical rot 90°.
- **Choix assumé** : les pictogrammes fixes (CE, logo, DEEE) restent en **PNG** à leur
  position mesurée (bande gauche 0–12 pt, sans collision avec le QR agrandi). Seul le QR
  doit impérativement rester vectoriel. Les variables (QR/serial/nom/marque) sont calibrées
  sur la référence.

### Front / UI
- `serial/generate.html` : le champ `produit` du formulaire « Étiquettes L6008 » devient
  `<input list="productFamilyOptions">` + `<datalist>` peuplé des familles
  (`CategoryRepository.family_rows()`, passé via `product_families` dans `serials_generate`).
  Conforme CSP (aucun JS). Saisie libre toujours possible. Endpoint
  `/serials/export-last-labels?produit=…` inchangé.

### Infra
- `Dockerfile` : ajout de `fonts-liberation` (apt). **Rebuild obligatoire** (intranet ET
  public — même Dockerfile). Voir [[deploy-nas-rebuild]]. Tarball `apsys-update-v2.3.0.tar.gz`.

### Pas touché (volontairement)
- Génération/format des serials, URL QR, exports XLS, droits, fiche de fin de fabrication,
  étiquette bundle J8165 (logique identique, juste déplacée). Aucune migration DB.

---

## v2.2.0 — Fiche interne : tableau unique + champs obligatoires par étape

**Intention métier.** Un seul tableau « Informations standard » (verrouillées intactes
+ nouvelles ajoutables), look maquette v2 (bascules afficher/masquer + poignées d'ordre +
aperçu live). Surtout : un champ rattaché à *Logistique* ou *Fin de fabrication* doit
être rempli pour valider l'étape — **web ET mobile**.

### Règle métier du blocage (où elle vit — évite un re-scan)
- `ProductFieldRepository.required_fields(stage)` (`app/domain/repositories/product.py`) :
  renvoie les champs actifs de l'étape SI `stage ∈ {logistique, production}`, sinon `[]`.
- `ProductFieldRepository.missing_required_labels(stage, submitted, existing)` : libellés
  encore vides. Un champ est satisfait si valeur **soumise** OU **déjà enregistrée**.
- **Points de blocage** (à connaître pour ne pas se tromper de route) :
  - étape `production` (Fin de fabrication) → `manufacturing_finish_save`
    (`web/routes/manufacturing.py`) **avant** `finalize_manufacturing_sheet`, et
    `mobile_manufacturing_save` (`api/routes/mobile.py`).
  - étape `logistique` → **expédition + bundle** (web `logistique_ship`/`logistique_bundle_create`,
    mobile `mobile_ship`/`mobile_bundle_create`), **au même endroit que le contrôle `client`
    existant** (`_serials_without_client`) via le helper `_serials_missing_logistique_fields`.
    ⚠️ PAS à l'entrée en stock (`manufacturing_stock_save`) : l'entrée en stock précède la
    phase logistique, ces champs se remplissent ensuite sur la page Logistique.

### Front (séparé du back)
- `app/templates/product/attributes.html` réécrit : `.fi-grid` 2 colonnes ; à gauche 2 forms
  conservés (SRP) — standard (`/products/system-attributes`) verrouillé + ajoutés
  (`/products/classes`) ; à droite l'aperçu `[data-fi-preview]`. **Noms de champs POST
  inchangés** + nouveaux `field_active_<id>` / `new_field_active` (bascule visibilité).
- `app/static/js/attributes-sheet.js` (nouveau, CSP-safe) : bascule→`is_active`+aperçu,
  dépliage éditeurs, drag&drop→`field_order_<id>`. Chargé via `{% block scripts %}`.
- `app/static/css/pages/products.css` : bloc `.fi-*` (toggle, handle, preview). Cache-bust `?v=2.2.0`.

### Back (séparé du front)
- `services.py save_attribute_classes()` : `is_active` lu depuis `field_active_<id>` (helper
  `_is_truthy`, défaut visible) au lieu d'être forcé à `True` ; `new_field_active` à la création.
- `core/database.py` : **fin du forçage `is_active=1`** au démarrage (sinon un champ masqué
  réapparaîtrait) ; seul `show_in_table=1` reste normalisé.
- `settings.py DEFAULT_UI_TEXT_GROUPS` : titre tableau → « Informations standard », libellés
  bascule/étapes/aide ajoutés (ASCII).

### Pas touché (volontaire)
- Stockage standard (réglages clé/valeur) vs ajoutés (`product_custom_fields`) : **non fusionné**.
- Couplage colonnes onglet Produits (`show_in_table`) : inchangé.

---

## v2.1.3 — Accents (mojibake) global + mise en page page de connexion

**1. Mojibake dans toute l'app.** 26 templates avaient des chaînes en **double
encodage** (texte UTF-8 → relu cp1252 → ré-encodé UTF-8) : `Ã©`=é, `Ã¨`=è, `Ã´`=ô,
`Ã `=à, `Ã§`=ç, `Ãª`=ê, `Ã®`=î, `Ã‰`=É, `Â·`=·, `â€”`=—, `â€¦`=…, box-drawing
`â”€`=─, emoji `ðŸ”’`=🔒. CSS/Python/JS étaient sains.
**Réparation fiable** (script `fix_mojibake.py`, racine `D:\New project`) : on repère
les *runs* maximaux de caractères qui sont des images cp1252 d'octets ≥0x80, on les
remappe vers leurs octets, on tente un `decode('utf-8')` strict ; on remplace seulement
si ça décode proprement. → Ne touche **jamais** l'ASCII ni un accent isolé déjà correct
(un seul octet ≥0x80 n'est pas un UTF-8 multioctet valide). 603 remplacements, 0 restant.
**Règle** : ne JAMAIS rééditer ces accents à la main ; vérifier après tout import/transfert
que les templates sont bien en UTF-8 simple. NB : `DEFAULT_UI_TEXT_GROUPS` (settings.py)
reste volontairement **ASCII** — c'est une *autre* couche (libellés seedés en base) et non
du mojibake ; ne pas confondre.

**2. Page d'accueil / connexion cassée.** `app.css` gardait les règles `.login-card` /
`.login-form-col` de l'**ANCIENNE** maquette (carte unique 940px, grille 2 colonnes,
`min-height:520px`, fond blanc + ombre). La maquette actuelle (`home.html`) met la grille
2 colonnes sur `.login-frame` ; `.login-card` n'est plus que l'enveloppe du formulaire
(`max-width:400px`, dans `pages/login.css`). Mais `body.login-page .login-card`
(spécificité 0,0,2,1) écrasait le `.login-card` de login.css (0,0,1,0) quel que soit
l'ordre de chargement → carte vide de 520px, et titre/sous-titre/formulaire répartis en
colonnes (chevauchement « Bienvenue » / « Pensez à bien… »). **Correctif** : suppression
des 3 blocs périmés dans `app.css` (le bloc principal + overrides `@media` 760/980/820px) ;
`pages/login.css` est désormais seul maître. Cache-bust `app.css?v=2.1.3`,
`pages/login.css?v=2.1.3`. **Règle** (récurrente) : après refonte d'une maquette, traquer
les règles legacy au sélecteur plus spécifique dans `app.css`/`compatibility.css` qui
réécrivent le nouveau CSS de page.

---

## v2.1.2 — LE vrai « affichage cassé » : colonnes de `.rules-shell` inversées

**Symptôme** : sur les 4 pages Règles, espace de travail compressé à 264px, liste
des produits étalée sur la colonne large → inutilisable. Survit au cache, au privé,
au rebuild. Ce n'était NI le cache, NI la CSP, NI les libellés.

**Diagnostic (inspection navigateur, console)** : grille `.rules-shell` bien en
`264px + 1fr`, ordre DOM correct (`.rules-side` 1er, `.rules-workspace` 2e), mais
`side.left=634 width=654` et `workspace.left=350 width=264` → **inversé**. Aucun
`order` / `grid-column` / `direction:rtl` dans le CSS : c'est l'**auto-placement**
de la grille qui plaçait le 1er enfant dans la colonne large (quirk de rendu).

**Correctif** : placement EXPLICITE dans `components.css` (après `.rules-shell`) —
`.rules-shell > .rules-side { grid-column: 1 }` / `.rules-shell > .rules-workspace { grid-column: 2 }`.
Cache-bust `components.css?v=2.1.2`. **Règle** : pour une grille à colonnes fixes
avec un ordre métier imposé, placer les enfants explicitement (ne pas se fier à
l'auto-placement).

**Aussi en 2.1.2** : le seul script inline du projet (`partials/rules_save_bar.html`)
violait la CSP `script-src 'self'` (`app/core/middleware.py`) → externalisé dans
`app/static/js/rules-save-bar.js`. Vérifié : plus aucun `<script>` inline ni handler
`on*=` dans les templates. **Règle** : la CSP interdit tout JS inline → tout script
doit être un fichier sous `/static/js/` chargé via `<script src>`.

---

## v2.1.1 — Pourquoi les modifs 2.1.0 ne s'affichaient pas

Deux **couches masquaient** le template (le code 2.1.0 était correct, mais invisible).
À retenir absolument pour ne pas repartir bredouille la prochaine fois :

1. **Libellés UI = `DEFAULT_UI_TEXT_GROUPS` dans `app/domain/repositories/settings.py`.**
   `ui_edit("clé", "défaut")` (helper `app/core/templating.py`) ne renvoie le `défaut`
   du template **que si la clé est ABSENTE** de ce dictionnaire. Donc *toute* chaîne de
   ce dict gagne sur le template. → Pour changer un libellé d'une page, c'est **ICI**
   qu'il faut éditer, pas (seulement) dans le `.html`. Bloc `attributes.*` réécrit en
   source de vérité unique (nouveau vocabulaire, clés mortes retirées). Fichier **ASCII pur**
   volontaire (pas d'accents) → ne pas introduire d'accents (mojibake).

2. **CSS qui ne bouge pas = cache-bust `?v=` figé.** La grille `.rules-shell`
   (`components.css:798`, 264px + 1fr) et `.md` (`app.css:1635`, master-detail) étaient
   correctes, mais `components.css?v=2.1.0` n'avait jamais changé pendant les
   redéploiements → navigateur sur une feuille périmée, grille non appliquée (tout empilé).
   Cache-bust avancé à `2.1.1` (`base.html` : `app.css`, `components.css` ; `attributes.html` :
   `products.css`). **Règle : à chaque modif CSS, bumper le `?v=`** (sinon invisible).

> Vérifié via le zip de l'app réellement déployée sur le NAS : **aucune dérive** de fichiers
> (diff identique). Le code déployé == la copie locale. Le souci était purement « couches qui masquent ».

---

## v2.1.0 — Fusion de la page « Personnalisation fiche interne »

**Intention métier.** Réunir les anciens blocs « Champs fixes » et « Classes » en une
seule liste « Informations de la fiche produit ». La visibilité (fiche + colonne) n'est
plus un choix sur cette page : toute information définie est toujours présente sur la
fiche ; le filtrage des **colonnes** se règle dans l'onglet **Produits**.

### Fichiers modifiés

| Fichier | Couche | Changement |
|---|---|---|
| `app/templates/product/attributes.html` | front | 3 panneaux → 2 (Aperçu + panneau unique « Informations de la fiche produit » : sous-bloc *standard* verrouillé puis *complémentaires*). Cases « Disponible sur la fiche » + « Colonne du tableau » retirées. Libellés renommés. Aperçu live simplifié (plus de bascule). |
| `app/domain/services.py` | back | `save_attribute_classes()` : `is_active` et `show_in_table` **forcés à `True`** (création + mise à jour). Sans ça, retirer les cases aurait tout désactivé. |
| `app/core/database.py` | back | Normalisation au démarrage : `UPDATE product_custom_fields SET is_active=1, show_in_table=1 WHERE is_active=0 OR show_in_table=0` (idempotent, sans marqueur). |
| `app/static/css/components.css` | front | Ajout `.r-subtitle` et `.r-separator` (tokens existants). |
| `app/templates/base.html` | front | Cache-bust `components.css?v=2.1.0`. |
| `pyproject.toml`, `app/__init__.py`, `CHANGELOG.md` | — | Version `2.0.2 → 2.1.0`. |

### Faits d'architecture à retenir (évite un re-scan)

- **Champs « fixes » / standard = réglages applicatifs clé/valeur**, PAS des lignes en base.
  Clés : `emplacement, client, date_fab, ordre_fabrication`
  (`app/domain/repositories/settings.py:33`, `SYSTEM_ATTRIBUTE_KEYS`).
  Chacun a des *options* + un *stage* (`general/production/logistique`).
  **Structurels** : `date_fab`/`ordre_fabrication` = colonnes du tableau Produits ;
  `client`/`emplacement` = saisie sur la page **Logistique** via le stage `logistique`.
  → Ne PAS les transformer en champs custom : casserait Logistique + colonnes Produits.
  Endpoint de sauvegarde : `POST /products/system-attributes`.

- **Champs « complémentaires » = table `product_custom_fields`** (lignes CRUD).
  Colonnes : `is_active`, `show_in_table`, `entry_stage`, `sort_order`, `field_options`.
  Service : `ProductCatalogService.save_attribute_classes()` (`app/domain/services.py:246`).
  Repo : `ProductFieldRepository`. Suppression bloquée si le champ est utilisé.
  Endpoints : `POST /products/classes` et `POST /products/classes/delete`.

- **Couplage avec l'onglet Produits (CRITIQUE).**
  Les colonnes du tableau Produits sont construites dans
  `app/domain/repositories/layout.py` (~l.334) : chaque champ custom → colonne
  `custom_{field_id}`, avec `default_visible = show_in_table`.
  **Les colonnes sont indexées par `id` numérique stable, jamais par label ni nom de
  section.** → Renommer libellés/sections est SANS risque pour le tableau.
  Le risque serait : supprimer la case `field_show_table_{id}` *en gardant* la lecture
  back-end (réglée par le forçage à `True`), ou régénérer les `id`.

- **Route GET** : `product_attributes` (`app/web/routes/product.py:587`) — inchangée,
  passe `system_attribute_fields` + `attribute_classes` au template.

- **Noms de champs POST à NE PAS changer** (sinon casse les sauvegardes) :
  `field_id[]`, `field_label_<id>`, `field_order_<id>`, `field_option_<id>[]`,
  `field_entry_stage_<id>`, `new_field_label`, `new_field_options`,
  `new_field_entry_stage`. (Retirés volontairement : `field_active_<id>`,
  `field_show_table_<id>`, `new_field_active`, `new_field_show_table`.)

### Dette connue (non traitée)
- **Mojibake d'encodage** dans quelques templates (`partials/rules_context.html`,
  `settings/mirror_sync.html`, `serial/generate.html`) : chaînes de repli type
  `partagÃ©`, `AperÃ§u`. Visible seulement si la clé `ui_edit` n'a pas d'override en base.

---

## Déploiement NAS (rappel)

NAS Synology `192.168.X.X`, SSH user `Steph`, projet `/volume1/docker/apsys-qr-code`,
conteneur `apsys-qr-app` (service compose `apsys-qr`).

1. Tarball d'update (fichiers modifiés) → scp vers `/tmp` puis `sudo mv` (projet root-owned).
2. `sudo tar -xzf` dans le dossier projet.
3. **TOUJOURS** `sudo docker compose up -d --build apsys-qr` (le code n'est pas monté en
   volume ; `COPY app` + `pip install .` dans le Dockerfile → sans `--build`, l'ancienne
   image est réutilisée).
4. Vérifier : `sudo docker compose exec apsys-qr python -c "import app; print(app.__version__)"`
   → doit afficher `2.1.0`. La normalisation `database.py` s'applique au démarrage.
