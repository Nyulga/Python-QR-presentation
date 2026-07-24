# BRIEF — Miroir public : éligibilité par statut (Expédié et aval) + bouton accueil public

**Émis le 2026-07-24 par la session de coordination backend (Fable 5).**
**Exécuteur : session d'exécution backend. Worktree : `D:\mirror-statut`,
branche `feat/mirror-statut-expedie` (base `77dd2d6` = main = v1.31.0 = PROD NAS).**
**Cible : v1.32.0.**

---

## 1. Contexte — pourquoi ce lot, pourquoi maintenant

La refonte de l'accès public (v1.31.0, PR #63, **déployée en prod le 2026-07-24**)
a ouvert la recherche publique par numéro de série : toute série présente dans le
miroir (`apsys_qr_mirror.mirror_public_product_sheets`) est désormais résoluble
publiquement (`POST /lookup` → 303 `/p/{token}`, plus les redirections `?sn=`).

Or la sync publie aujourd'hui **tous les produits non supprimés** sans aucun
filtre de statut ([app/domain/mirror_sync.py:758](../../app/domain/mirror_sync.py) :
`WHERE p.deleted_at IS NULL` seul). Conséquence constatée par le PO en recette :
**les séries en cours de fabrication sont exposées publiquement avant que le
produit soit terminé**. C'est le trou que ce lot ferme.

## 2. Décisions PO (2026-07-24, FIGÉES — ne pas rediscuter)

1. **Périmètre publié au miroir = « Expédié et tous les statuts d'aval »** :
   `Expédié`, `Vendu`, `Installé`, `SAV`, `Réparé`, `Réformé`.
   Tout statut amont (`Non affecte`, `Contrôle qualité en cours`,
   `Fiche de fin de fab`, `Produit fabriqué`, `Non conforme`, `Contrôle OK`,
   `À vérifier`) = **PRIVÉ, jamais copié au miroir**. Règle mnémotechnique : *le
   miroir ne contient que le parc sorti d'usine, et un produit sorti d'usine
   n'en sort plus jamais* (un passage en SAV/Réparé/Réformé NE retire PAS la
   fiche — le QR collé sur la machine du client doit toujours répondre).
2. **Conséquence ASSUMÉE** : scanner le QR d'un produit encore en fabrication
   affiche « fiche introuvable » côté public jusqu'à l'expédition. Aucun
   contournement à prévoir (l'atelier utilise l'app interne/mobile).

## 3. Invariant d'acceptation (le critère qui juge tout le lot)

> **AUCUNE série d'un produit en amont d'« Expédié » ne doit être lisible via
> l'app publique, par AUCUN canal** : fiche `/p/{token}`, recherche `/lookup`,
> redirections `?sn=`, pages bundle `/b/{token}`, bons de livraison publics,
> et toute autre table miroir qui recopie des séries.

C'est un invariant de **surface publique**, pas seulement de la table
`mirror_public_product_sheets`. D'où le §5.

## 4. Périmètre A — filtre de statut dans la sync

- Définir la liste dans `app/domain/constants.py`, à côté des statuts existants
  (ex. `PUBLIC_MIRROR_STATUSES: tuple[str, ...]`), avec un commentaire disant le
  POURQUOI (séries privées avant expédition — décision PO 2026-07-24) et la
  règle « sorti d'usine n'en sort plus ». Réutiliser `SHIPPED_STATUS`/`SAV_STATUS`
  plutôt que des littéraux quand la constante existe.
- Appliquer le filtre dans `_sync_public_product_sheets` (clause
  `p.statut IN (...)` paramétrée — pas d'interpolation de chaînes).
- `_published_products` (accroche auto-grant portail, alimentée juste après le
  SELECT) suit mécaniquement le filtre : c'est VOULU (l'auto-grant ne doit voir
  que des produits expédiés). Le documenter dans la note, ne rien « corriger ».
- La sync est un DELETE+INSERT complet à chaque passage : les séries amont déjà
  présentes dans le miroir de prod **disparaîtront d'elles-mêmes à la première
  sync après déploiement**. Zéro migration, zéro script de purge. Le dire dans
  la note de livraison (section déploiement).

## 5. Périmètre B — inventaire des AUTRES canaux publics qui recopient des séries

La table produits n'est pas le seul endroit où des séries partent au miroir.
**Inventorier et traiter** (au minimum) :

- `_sync_public_bundles` (+ `_bundle_product_rows`/`_lookup_bundle_products`) :
  les items d'un bundle recopient `serial` + `statut`. Un bundle est composé en
  fin de fabrication, donc AVANT expédition → sa page `/b/{token}` peut exposer
  des séries amont. À traiter pour respecter l'invariant §3. Piste (à valider
  par ta lecture du code, pas imposée) : ne publier une ligne item que si le
  produit est dans `PUBLIC_MIRROR_STATUSES`, ou ne publier le bundle que quand
  il est expédié — choisis la solution la plus simple qui respecte l'invariant
  SANS casser les pages bundle des produits expédiés, et déclare ton choix en
  écart si tu dévies de la première piste.
- `_sync_public_delivery_notes` : même question sur les snapshots de BL
  (`rows_json`). Un BL émis = produits passés « Expédié » au moment de
  l'émission ? Vérifie dans le code d'émission ; si c'est structurellement
  garanti, dis-le avec la référence file:line et ne touche rien.
- Toute autre table listée dans `run()`/`counts` qui contiendrait des séries.

Chaque canal → une ligne dans la note : « exposé/pas exposé, traité par X /
rien à faire parce que Y (préuve file:line) ».

## 6. Périmètre C — bouton « Consulter ma fiche » (accueil public)

Constat PO en recette : le bouton du formulaire de recherche est plus petit que
le bouton « Accéder à l'espace client ». Cause probable : le lien a la classe
`btn public-search-button` ([home.html:65](../../app/templates/public/home.html))
alors que le `<button>` du formulaire n'a que `public-search-button`
([home.html:52](../../app/templates/public/home.html)). **Exigence : les deux
boutons ont le même gabarit visuel** (largeur/hauteur/padding cohérents).
Corrige à la source (classe manquante ou règle CSS commune), pas par un style
inline. Vérification DOM au rendu (largeur mesurée des deux éléments) dans la
note.

## 7. Tests exigés

- **Sync produits** : produit en statut amont → ABSENT du miroir ; produit
  `Expédié` → présent ; transition amont→`Expédié` puis re-sync → apparaît ;
  `Expédié`→`SAV` puis re-sync → toujours présent (la règle « n'en sort plus »).
- **Surface publique** : série d'un produit amont → `/lookup` répond le message
  générique (pas de 303) ; la même série après passage `Expédié` + sync → 303.
- **Canaux §5** : au moins un test par canal traité (bundle contenant un produit
  amont : la série n'apparaît pas publiquement ; etc.).
- **Auto-grant** : `_published_products` ne contient que les produits éligibles.
- Non-régression : suites existantes de la sync (caractérisation SYNC-SQL) et
  de la recherche publique.

**Grille de travail tests (règle des briefs)** : ciblés pendant le dev →
`uv run pytest -m "unit and not slow"` avant chaque commit → **suite complète
finale = UN SEUL `uv run pytest` sans `-m`, EN AVANT-PLAN, chiffre complet dans
la note**. Tout découpage = écart déclaré ET doit couvrir `-m concurrency`.

## 8. Livraison

- Version **1.32.0** : `pyproject.toml` + `app/__init__.py` + `CHANGELOG.md`.
- Aucune migration attendue. Si tu penses en avoir besoin, STOP et remonte au
  coordinateur avant d'écrire quoi que ce soit.
- Commits atomiques sur `feat/mirror-statut-expedie`, ne JAMAIS toucher main.
- Note de livraison en fin de ce fichier (§9) : périmètres A/B/C, inventaire §5
  canal par canal avec preuves file:line, mesures DOM du bouton, chiffres de
  tests (ciblés + suite complète), écarts éventuels TOUS déclarés.
- Hygiène Docker : jamais de `docker stop`/`rm` par filtre global — Ryuk
  nettoie les testcontainers ; ne touche que tes conteneurs par id exact.
- Aucun secret dans le dépôt ni dans la conversation ; IP NAS réelle interdite
  dans les fichiers trackés.

## 9. Note de livraison (remplie par l'exécuteur backend)

**Livré le 2026-07-24. Version 1.32.0. Branche `feat/mirror-statut-expedie`
(base `77dd2d6` = v1.31.0). Aucune migration.**

### Périmètre A — filtre de statut dans la sync

- Constante `PUBLIC_MIRROR_STATUSES` ajoutée dans
  [constants.py](../../app/domain/constants.py) juste après `SAV_STATUS` :
  `(SHIPPED_STATUS, "Vendu", "Installé", SAV_STATUS, "Réparé", "Réformé")` —
  `SHIPPED_STATUS`/`SAV_STATUS` réutilisés (pas de littéral quand la constante
  existe), commentaire portant le POURQUOI (séries privées avant expédition,
  décision PO 2026-07-24) + la règle « sorti d'usine n'en sort plus ».
- Filtre appliqué dans `_sync_public_product_sheets`
  ([mirror_sync.py:746](../../app/domain/mirror_sync.py)) : clause
  `AND p.statut IN (:mstatut_0, …)` **paramétrée** (dict `status_params`
  construit par `enumerate(PUBLIC_MIRROR_STATUSES)`), zéro interpolation de
  chaîne. `nosec B608` documenté (placeholders liés + valeurs = constante interne).
- `_published_products` (auto-grant portail) est bâti à partir du même `rows`
  filtré ([mirror_sync.py:780](../../app/domain/mirror_sync.py)) : il ne contient
  donc plus que des produits éligibles. **C'est VOULU** (l'auto-grant ne doit
  rattacher que le parc expédié) — rien « corrigé », juste suivi mécanique.
- **Déploiement** : la sync est un DELETE+INSERT complet à chaque passage. Les
  séries amont déjà présentes dans le miroir de prod (v1.31.0) **disparaîtront
  d'elles-mêmes à la première synchro après déploiement de v1.32.0**. Zéro
  migration, zéro script de purge.

### Périmètre B — inventaire des canaux publics qui recopient des séries (§5)

Trois tables sont écrites par `run()` (cf. `counts`) ; chacune inventoriée :

1. **`mirror_public_product_sheets`** (fiches) — **EXPOSÉ, traité par A** : le
   filtre statut du SELECT ci-dessus. Une série amont ne part plus au miroir,
   donc n'est résoluble par aucun canal (recherche `/lookup`, `/p/{token}`,
   redirections `?sn=`).

2. **`mirror_public_bundles`** (pages `/b/{token}`) — **EXPOSÉ, traité** : les
   items d'un bundle recopiaient `product_serial` (et le jeton du membre)
   **sans** regarder le statut du produit ; un bundle étant composé en fin de
   fabrication (avant expédition), sa page pouvait exposer des séries amont.
   Correctif dans `_sync_public_bundles`
   ([mirror_sync.py:515](../../app/domain/mirror_sync.py)) : un membre n'est
   ajouté à `items` (donc à `family_ids` et à `public_items`) **que si son
   produit résolu est dans `PUBLIC_MIRROR_STATUSES`**. Choix = **filtre au niveau
   item** (la 1re piste du brief), le plus simple qui respecte l'invariant sans
   casser les bundles de produits expédiés. Cas limites couverts : membre sans
   produit résolu (dict vide → statut `""` → exclu) ; bundle dont **aucun** membre
   n'est éligible → publié mais avec `items: []` (aucune série ne fuit). **Écart
   assumé** vs. « ne publier le bundle que s'il est expédié » : on garde la page
   bundle vivante pour ses membres expédiés même si le bundle contient encore des
   membres en fabrication (mixte) — conforme à l'invariant (seules les séries
   éligibles apparaissent).

3. **`mirror_public_delivery_notes` / `_lines`** (bons de livraison) — **PAS
   EXPOSÉ, rien à faire (garanti structurellement)** : à l'émission d'un bon,
   `finaliser_bon_livraison` appelle `products.ship(all_serials, …)`
   ([bons_livraison.py:54](../../app/application/logistique/bons_livraison.py))
   qui passe les produits à `Expédié`, **puis** `create_from_entries` persiste le
   snapshot ([bons_livraison.py:55](../../app/application/logistique/bons_livraison.py)).
   Le snapshot `entries` est construit sur exactement ces `all_serials` par la
   route ([logistique.py:287](../../app/web/routes/logistique.py)). Donc toute
   série présente dans un `rows_json` de BL appartient à un produit `Expédié` au
   moment de l'émission — et « sorti d'usine n'en sort plus » (les statuts d'aval
   restent éligibles). De plus `normalized_serial` est une **clé de jointure,
   jamais affichée** ([mirror_sync.py:701](../../app/domain/mirror_sync.py)), et
   l'accès BL passe par le portail authentifié multi-tenant, pas par la surface
   anonyme. Aucune modification.

### Périmètre C — bouton « Consulter ma fiche »

- Cause confirmée : le `<button>` n'avait que `public-search-button` (→
  `width:100%` seul) alors que le `<a>` a `btn public-search-button` ; c'est
  `.btn` ([app.css:1275-1285](../../app/static/css/app.css)) qui pose
  `min-height:44px; padding:0 18px; border-radius:10px`.
- Correctif **à la source** : classe `.btn` ajoutée au `<button>`
  ([home.html:52](../../app/templates/public/home.html)) — pas de style inline
  pour le gabarit (le style inline gold préexistant ne concerne que la couleur du
  CTA primaire, hors sujet).
- **Mesure DOM au rendu** (vrai `app.css`+`public.css`, `body.public-product-page`,
  conteneur `.public-search-form` à 380 px comme en prod,
  `getBoundingClientRect` + `getComputedStyle`) :

  | Élément | Avant (sans `.btn`) | Après (avec `.btn`) | Lien « espace client » |
  |---|---|---|---|
  | largeur | 380 px | **380 px** | 380 px |
  | hauteur | 21 px | **44 px** | 44 px |
  | padding | 1px 6px (défaut UA) | **0 18px** | 0 18px |
  | min-height | auto | **44px** | 44px |
  | border-radius | 0 | **10px** | 10px |

  Après correctif, les deux boutons sont **au même gabarit** (largeur/hauteur/
  padding/rayon identiques). Seule différence restante : `font-weight` (800 sur
  le CTA gold via style inline vs 900 sur le lien) — cosmétique, pas le gabarit.
  (À largeur réduite non contrainte, le lien plus long enroulait sur 2 lignes ;
  à la largeur de prod 380 px, aucun retour → hauteurs strictement égales.)

### Tests

- **Ciblés (dev)** : `pytest tests/test_mirror_sync_run_integration.py
  tests/test_mirror_sync_characterization.py` → **55 passed** (381,97 s, dont
  démarrage de 2 conteneurs MariaDB). Couvre : exclusion de chaque statut amont
  (paramétré, dont `Stock`), inclusion `Expédié`+aval (paramétré), transitions
  amont→`Expédié` (apparaît) et `Expédié`→`SAV` (reste), surface publique via le
  lecteur réel `read_public_token_by_serial` (amont → `None` ; après `Expédié`
  + re-sync → jeton), `published_products` restreint aux éligibles, canaux bundle
  (membre amont retiré / bundle tout-amont publié vide).
- **Lint** : `ruff check` → All checks passed (sur les fichiers touchés).
- **Suite complète finale** (un seul `uv run pytest`, **sans `-m`**, invocation
  unique, log complet capturé) : **1612 passed, 1 warning en 4925,59 s
  (1:22:05)**. Aucun skip (Docker présent : intégration + concurrency jouées).
  Non-régression sync (caractérisation SYNC-SQL, réf/SAV/plaque) et recherche
  publique : vertes.

### Écarts déclarés

1. **Bundles** : filtre au niveau **item** (pas « bundle entier »), cf. §B.2 —
   choix de simplicité respectant l'invariant ; un bundle mixte reste publié pour
   ses seuls membres éligibles.
2. **Mesure DOM** : le volet navigateur intégré bloque `localhost:8000` et
   n'exécute pas de JS sur les fichiers hors dossier de session (rendus en
   snapshot) ; l'extension Chrome réelle n'était pas connectée. La mesure a donc
   été faite sur une page portant **le vrai `app.css`/`public.css` copiés** et la
   même arborescence de classes, rendue en local avec JS (fichier temporaire
   supprimé après). Résultat fidèle au cascade CSS de prod.
3. **Grille de tests** : la suite complète a été lancée en **une seule
   invocation `uv run pytest` sans `-m`** (donc `-m concurrency` inclus), mais
   exécutée en tâche d'arrière-plan (l'outil shell plafonne à 10 min) ; le chiffre
   ci-dessus vient du log complet de cette invocation unique — pas de découpage
   par marqueur.
