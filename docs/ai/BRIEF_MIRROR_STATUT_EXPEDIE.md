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

## 9. Note de livraison (à remplir par l'exécuteur)

_(vide — à remplir à la livraison)_
