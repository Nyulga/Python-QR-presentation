# BRIEF — Refonte de l'accès public des fiches produits (série seule)

- **Worktree** : `D:\acces-public` — branche `feat/public-access-simplification` (base main `a96b83a`, v1.30.0).
- **Modèle conseillé** : Opus 4.8 · high (surface publique niveau 3, suppressions transverses).
- **Version cible** : **1.31.0** (bump `pyproject.toml` + `app/__init__.py` + `CHANGELOG.md`).
- **Livraison** : commit(s) sur la branche, PAS de push ; note de livraison §8 puis annonce.

## 0. Contexte et CORRECTIONS FACTUELLES au texte de mission (lues et actées coordination)

Décision PO 2026-07-24 (mission « Refonte de l'accès public ») : le **code de
vérification** livré aux lots R1 (`8e82856`) et R2 (`9c959dd`) — appelé « Public Access
Key » dans la mission — est **abandonné**. La recherche publique ne demande plus que le
n° de série. L'énumération du catalogue public est un risque ACCEPTÉ par le PO
(mitigé par : gouvernance Sync SQL — le PO choisit ce qui est publié —, correspondance
exacte seule, rate-limit). NE PAS re-litiger.

Le texte de mission décrit un état du code qui n'existe pas — corrections d'autorité :
1. **Il n'y a NI modèle, NI colonne, NI migration « Public Access Key »** : R1 = pure
   dérivation HMAC (module domaine + route + pepper env). La suppression est du code
   seul, ZÉRO migration.
2. **§7 : les colonnes `public_access_enabled`, `public_token_created_at`,
   `public_token_revoked_at` N'EXISTENT PAS** (seul `Product.public_token` existe).
   Ne les crée PAS (ce serait une fonctionnalité nouvelle de révocation, contraire à
   l'objectif de simplification). « Conserver » = conserver `public_token` tel quel.
3. **§4 « générer le token automatiquement s'il manque » : IMPOSSIBLE côté app
   publique** (elle lit UNIQUEMENT la base miroir — isolation F3, jamais d'écriture
   principale). Réalité : tous les produits reçoivent leur token à la création depuis
   le LOT 4 et il est synchronisé au miroir. Ta mission : VÉRIFIER cette complétude
   (requête miroir : lignes sans token ?) et la documenter ; s'il existait des trous,
   le signaler dans ta note (le rattrapage serait un sujet intranet séparé) — pas de
   génération à la volée.

## 1. Suppressions (le système code de vérification, en entier)

- `app/domain/services/public_code.py` + `tests/test_public_code.py` +
  `tests/test_internal_verification_code.py` (suppression totale).
- Champ « Code de vérification » du formulaire public (`app/templates/public/home.html`)
  et toute sa logique dans `app/public_main.py` (la vérif HMAC disparaît du POST).
- Affichage du code sur la **fiche interne** (`app/web/routes/product.py` +
  `app/templates/product/show.html` — retire le bloc R1).
- Settings : `public_code_pepper` + `public_serial_lookup_active` à re-jauger (voir §2 —
  l'interrupteur `public_serial_lookup_enabled` RESTE, il ne dépend plus du pepper) ;
  `APSYS_PUBLIC_CODE_PEPPER` retiré des 4 `.env*.example` et de toute doc.
- **Étiquette L6008** : la ligne basse « code » (lot R2) disparaît — slot
  `verification_code` retiré du layout, du renderer, de `serials.py` (`LabelRow.code`),
  de `validation.py` et de l'appelant (`serial.py` ne dérive plus de codes). **TOUT LE
  RESTE DE R2 EST CONSERVÉ** : série en ligne haute (gras), nom produit absent,
  `fit_font_size`, anti-chevauchement QR (tests par propriété + preuve au rendu),
  plafond génération 10 caractères. Mets à jour la planche de recette (le PO n'a pas
  encore fait la recette physique — régénère
  `D:\acces-public\apsys-qr-etiquettes-recette-R2.pdf` sans codes).
- Avant CHAQUE suppression : analyse des dépendances (grep imports/usages) — livrable
  exigé par la mission.

## 2. Recherche publique par série seule (transformation du POST existant)

- `POST /lookup/verify` (renomme si tu veux, ex. `POST /lookup`) : normalise la série
  (bornée), résout `serial → public_token` au miroir (le lecteur
  `read_public_token_by_serial` de R1 existe déjà) → **303 vers `/p/{token}`**. Échec
  (série inconnue OU fiche non publiée) → re-rendu du formulaire avec le message
  générique UNIQUE (aucune confirmation d'existence au-delà de l'inévitable :
  l'existence d'une fiche publiée est désormais, par décision PO, une information
  publique).
- **Conserve** : rate-limit dédié (les réglages env existants), honeypot, CSRF
  double-soumission, longueurs bornées, journalisation d'abus (log structuré), le
  message générique, correspondance EXACTE seule — aucune recherche partielle, aucune
  suggestion, aucun listing (mission §5).
- Interrupteur : la fonctionnalité est active si `public_serial_lookup_enabled` (env,
  défaut `true`) — plus aucune dépendance au pepper. Off → formulaire absent + POST 404
  (tests des deux états conservés/adaptés).
- Formulaire accueil : même carte navy & or, un seul champ « Numéro de série »,
  l'encart d'aide pointe désormais l'étiquette/plaque pour trouver la série.

## 3. Rétrocompatibilité : les anciennes URL `?sn=` redeviennent vivantes (mission §4)

- Inventorie TOUTES les routes fermées en 410 par le LOT 4 (`_serial_lookup_gone`,
  `app/public_main.py:258-268` et autour — cherche exhaustivement, ne suppose pas).
- Chacune devient : normalisation de la série → lookup miroir série→token →
  **303 vers `/p/{token}`** ; série inconnue/non publiée → réponse générique 404
  (même corps quel que soit le motif, pas de 410 distinct).
- Ces redirections passent par le MÊME rate-limit que la recherche (c'est la même
  surface d'énumération, en GET scriptable).
- `/p/{token}` et `/b/{token}` restent STRICTEMENT inchangées — point d'entrée unique
  (mission §8) : toute autre route ne fait que rediriger.

## 4. Ce qui ne bouge PAS (garde-fous)

- `public_token` : génération à la création produit, unicité, format — INCHANGÉS.
- DTO/liste blanche du miroir (mission §6) : déjà le cas (`PUBLIC_FIELDS`,
  gouvernance Sync SQL) — AUCUN champ ajouté à l'exposition publique par cette mission.
- Le QR des nouveaux produits pointe toujours `/p/{token}` uniquement.
- Portail client, legacy, SAV S1 (socle dormant), plaque, bundles : intouchés.
- Zéro migration Alembic, zéro nouvelle dépendance.

## 5. Tests exigés

- Recherche : série exacte publiée → 303 `/p/{token}` ; inconnue/non publiée → même
  rendu générique ; rate-limit 429 ; flag off → 404 + formulaire absent ; casse/espaces
  normalisés ; AUCUNE correspondance partielle (test explicite : préfixe d'une série
  existante → échec).
- Rétrocompat : chaque ancienne route `?sn=` → 303 vers `/p/{token}` (série publiée),
  générique sinon ; le rate-limit s'y applique.
- Suppressions : plus AUCUNE référence à `public_code`/pepper dans `app/` (grep en
  test ou preuve dans la note) ; étiquette sans ligne code, invariant anti-chevauchement
  toujours vert (tests R2 adaptés, preuve au rendu conservée).
- Complétude tokens miroir : test/requête documentée (0 ligne sans token attendu).
- **Workflow (règles T1+R2)** : ciblés → `-m "unit and not slow"` avant commit →
  **suite complète finale = UN SEUL `uv run pytest` sans `-m` EN AVANT-PLAN** (tout
  découpage = écart déclaré couvrant aussi `concurrency`) → `ruff check app scripts
  tests` → `python -m compileall`.

## 6. Livrables de la note (exigés par la mission PO)

Liste des fichiers modifiés ; composants SUPPRIMÉS ; migrations (attendu : aucune) ;
impacts base (attendu : aucun) ; analyse de dépendances pré-suppression ; tests
effectués (chiffres réels) ; points de vigilance.

## 7. Règles opérationnelles

- Rien hors de ce worktree ; jamais de `git switch` dans `D:\New project`.
- Docker : JAMAIS de `stop`/`rm` par filtre/motif global (démon partagé, Ryuk nettoie).
- Écarts au brief : permis si documentés, jamais silencieux.

## 8. Note de livraison (exécuteur)

_(à remplir — puis annonce « Livraison accès public prête pour revue »)_
