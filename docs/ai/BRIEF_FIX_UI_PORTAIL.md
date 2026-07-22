# BRIEF — Correctif UI portail client + fiche publique desktop (PRIORITAIRE)

> Lot unique, exécuteur **Sonnet 5 · medium**, branche `fix/portail-ui-desktop`
> (worktree `D:\fix-portail-ui`), **bump 1.27.2** (patch — UI seulement).
> Émis par le coordinateur (Fable 5) le 2026-07-22 sur retour PO après le
> déploiement v1.27.1 (capture : liste Produits illisible en prod).
> PRIORITAIRE : passe AVANT le lot E1 de la mission Legacy.

## Constat PO (prod NAS, v1.27.1, écran PC)

1. **Liste Produits/BL espace client illisible** : les lignes semblent
   flotter sans tableau (en-têtes invisibles), champ de recherche tronqué
   (« Rechercher dans les cc »), contenu perdu dans le vide.
2. **Scaling général** des pages listes de l'espace client à revoir.
3. **La fiche publique est « catastrophique » sur PC** (elle a été pensée
   pour le téléphone — usage QR — et s'étire mal sur grand écran).

## Cause racine identifiée (vérifiée par le coordinateur)

`app/static/css/pages/portal-catalog.css` style le tableau avec des
surcouches translucides BLANCHES (`background: rgba(255,255,255,0.06/0.08)`,
`color: inherit`) — un habillage conçu pour FOND SOMBRE — alors que le
tableau est rendu dans `.product-sheet-body` (fond BLANC de la carte fiche
publique). Blanc sur blanc → en-têtes/bordures invisibles. Le shell utilisé
(`public-product-shell`, carte étroite de fiche) n'est pas non plus adapté à
un tableau multi-colonnes.

## Décision de design (PO, verbatim reformulé)

« La vision du portail client quand on affiche les produits doit ressembler
au **design de la liste produit intranet** » — c'est-à-dire le tableau
`pg-table` de l'onglet Produits intranet (`app/templates/product/list.html:63`
: `.pg-table-wrap` + `.pg-table`, en-têtes contrastés, lignes bordées,
densité, tri visible). L'en-tête navy & or de l'espace client (hero logo
innled) reste — c'est le CORPS de la page qui doit devenir un vrai tableau
lisible.

## Livrables

1. **Listes espace client** (`app/templates/portal/products.html`,
   `delivery_notes.html`, détail BL `delivery_note_detail.html` pour ses
   tableaux internes) : adopter le rendu tableau type intranet — réutiliser
   les classes/tokens existants (`pg-table`, variables du thème) plutôt que
   réinventer ; si `pg-table` n'est pas chargé côté public, reprendre ses
   règles dans `portal-catalog.css` avec les MÊMES tokens de couleur (navy,
   or, encre) posés sur fond blanc. En-têtes de colonnes LISIBLES (fond
   navy/texte blanc comme l'intranet, ou équivalent contrasté), lignes
   bordées/zébrées, liens de tri visibles avec indicateur de direction.
2. **Largeur/scaling** : sur les pages listes, élargir le conteneur utile
   (la carte étroite de la fiche n'est pas adaptée à un tableau) — viser un
   conteneur type intranet (~large avec marges raisonnables), le hero navy
   pouvant rester pleine largeur. Champ de recherche à largeur correcte
   (placeholder complet visible), toolbar alignée (recherche + compteur +
   Imprimer sur une ligne propre en desktop, empilés en mobile).
3. **Fiche publique sur PC** (`app/templates/public/*`, `public.css`,
   templates fiche produit publique) : rendu desktop soigné — largeur max
   contenue et centrée, typographie/espacements adaptés, éventuel passage
   2 colonnes des sections si pertinent. ⚠️ NE RIEN dégrader sur mobile :
   le téléphone (scan QR) reste l'usage principal — travailler en
   `@media (min-width: …)` ADDITIF au-dessus du rendu mobile existant.
4. **Impression préservée** : la vue imprimable de la liste filtrée
   (`@media print` de `portal-catalog.css`) doit rester fonctionnelle après
   la refonte (exigence PO de la mission rattachement) — la re-tester.
5. **Tests** : suite complète AVEC Docker 0/0 (les e2e
   `test_portal_web_catalog.py` vérifient le CONTENU, ils doivent rester
   verts sans modification de leurs assertions fonctionnelles) ; si des
   assertions HTML structurelles cassent (classes changées), les adapter en
   le signalant. Vérification VISUELLE obligatoire : rendre les pages via le
   harnais (TestClient), sauvegarder le HTML + CSS et l'ouvrir en
   navigateur (desktop ET largeur mobile) — consigner ce qui a été vérifié
   dans le STATUS de livraison. La recette visuelle finale sera faite par le
   PO sur le NAS après déploiement.

## Interdits / pièges

- AUCUN changement fonctionnel : routes, services, lecteurs, permissions,
  contenus publiés — intouchés. UI/CSS/templates seulement.
- Ne pas toucher à l'intranet ni à ses CSS partagés d'une façon qui change
  son rendu (si mutualisation, extraire proprement).
- Aucune série produit nouvelle dans le HTML, aucune mention Legacy, aucune
  régression des verrous (les tests e2e le garantissent).
- Mobile d'abord : toute règle desktop = additive par media query.
- `uv sync --extra dev` ; bump 1.27.2 (pyproject + `app/__init__.py` +
  CHANGELOG) ; commit unique sans push ; écarts signalés dans la section
  livraison ci-dessous.

## Livraison (à remplir par l'exécuteur)

- Commit : _(à renseigner)_
- Suite complète Docker : _(x/0/0, durée)_
- Vérification visuelle effectuée : _(pages, largeurs testées)_
- Écarts : _(le cas échéant)_
