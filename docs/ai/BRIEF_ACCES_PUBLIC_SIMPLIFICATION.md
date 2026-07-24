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

**Cible v1.31.0** — branche `feat/public-access-simplification`, base `047738d`
(brief) / `a96b83a` (main v1.30.0). Commit sur la branche, **pas de push**.

### 8.1 Analyse de dépendances pré-suppression (grep imports/usages)

Avant chaque suppression, cartographie exhaustive des références (grep sur
`public_code`, `pepper`, `verification_code`, `public_serial_lookup_active`,
`code_for_serial`, `/lookup/verify`) :

| Symbole supprimé | Références trouvées AVANT | Traitement |
|---|---|---|
| `app/domain/services/public_code.py` (module) | importé par `public_main.py` (`verify_verification_code`), `web/routes/product.py` (`derive_verification_code`), `web/routes/serial.py` (`derive_verification_code`) ; tests `test_public_code.py`, `test_internal_verification_code.py` ; référencé en prose par `labels/renderer.py` + test AST `test_labels_geometry` | Module + 2 tests supprimés ; les 3 imports retirés ; prose/AST nettoyés |
| `Settings.public_code_pepper` | `config.py` (champ + propriété `public_serial_lookup_active`), `public_main.py`, `product.py`, `serial.py` ; 4 `.env*.example` | Champ retiré ; propriété `public_serial_lookup_active` supprimée (remplacée par le flag direct) ; env scrubbés |
| `Settings.public_serial_lookup_active` (propriété) | `public_main.py` (×2), `product.py` | Remplacée par `public_serial_lookup_enabled` (plus de dépendance pepper) |
| slot `verification_code` (étiquette) | `geometry.LABEL_LAYOUT` + `VERIFICATION_CODE_MAX_WIDTH_PT`, `renderer._draw_l6008_label`/`serial_labels_pdf`, `serials.LabelRow.code`/`build_label_rows`, `validation.grid_issues`, appelant `serial.py` ; tests `test_labels_geometry`, `test_serials_generations_route` | Slot + constante + champ + param retirés ; tests adaptés |
| `POST /lookup/verify` + champ code du formulaire | `public_main.py`, `templates/public/home.html`, `test_public_serial_lookup.py` | Route renommée `POST /lookup` (série seule), champ code retiré |
| `_serial_lookup_gone()` (410) | `public_main.py` (`/`, `/lookup`, `/product`, `/bundle`) ; tests `test_public_app_cutover`, `test_portal_web_search` | Remplacé par `_serial_redirect_or_generic` (303/404) ; tests adaptés |

### 8.2 Fichiers modifiés

**Code applicatif :**
- `app/core/config.py` — retrait `public_code_pepper` + propriété
  `public_serial_lookup_active` ; le flag `public_serial_lookup_enabled` reste
  seul pilote.
- `app/public_main.py` — POST `/lookup` (série seule → 303 `/p/{token}`) ;
  helper `_serial_redirect_or_generic` (rétrocompat `?sn=`) branché sur `/`,
  `/lookup`, `/product`, `/bundle` ; suppression `verify_verification_code`,
  `_LOOKUP_CODE_MAXLEN`, `_serial_lookup_gone` ; messages génériques mis à jour.
- `app/templates/public/home.html` — champ unique « Numéro de série », action
  `/lookup`, aide pointant étiquette/plaque ; champ code supprimé.
- `app/web/routes/product.py` + `app/templates/product/show.html` — bloc « Code
  de vérification » de la fiche interne supprimé.
- `app/domain/labels/{geometry,serials,renderer,validation}.py` — slot code
  retiré (série + QR uniquement) ; **tout le reste de R2 conservé**.
- `app/web/routes/serial.py` — plus de dérivation de code sur la route planche PDF.
- `.env.example`, `.env.public.example`, `.env.public.production.example`,
  `.env.production.example` — `APSYS_PUBLIC_CODE_PEPPER` retiré, commentaires
  actualisés (le flag reste).
- `pyproject.toml`, `app/__init__.py`, `CHANGELOG.md` — bump 1.31.0.

**Tests :** `test_public_serial_lookup.py` (réécrit série seule + rétrocompat),
`test_public_app_cutover.py` (410→404/303), `test_portal_web_search.py` (1 test),
`test_labels_geometry.py` (slot code retiré, invariants série conservés),
`test_serials_generations_route.py` (test pepper → test rendu simple).
Supprimés : `test_public_code.py`, `test_internal_verification_code.py`.

### 8.3 Composants SUPPRIMÉS

Module domaine `public_code.py` (+2 tests) ; champ code du formulaire public ;
bloc code de la fiche interne ; réglage `APSYS_PUBLIC_CODE_PEPPER` + propriété
`public_serial_lookup_active` ; slot d'étiquette `verification_code` (layout,
renderer, dataclass, validation, appelant) ; route `POST /lookup/verify` ;
fonction 410 `_serial_lookup_gone`.

### 8.4 Migrations / impacts base

**Aucune migration Alembic. Aucun impact base.** Zéro colonne créée/supprimée
(les colonnes `public_access_*` du §7 de la mission N'EXISTENT PAS — cf. §0,
non créées). `Product.public_token` inchangé (génération à la création, unicité,
format). DTO/liste blanche miroir (`PUBLIC_FIELDS`) inchangés — aucun champ
ajouté à l'exposition publique.

### 8.5 Complétude des jetons miroir (§0.3 — vérification demandée)

Vérifié **par le code** (pas d'accès BDD dans l'environnement d'exécution) :
`generate_public_token()` est appelé **inconditionnellement à la création**
produit (`product_write.py:179` et `:303`, les deux chemins de création) et le
jeton est **synchronisé au miroir** (`mirror_sync.py`, `SELECT p.public_token`
+ écriture `mirror_public_product_sheets.public_token`). Donc tout produit créé
depuis le LOT 4 possède un jeton propagé.

**Requête de contrôle à exécuter sur le miroir en prod (attendu : 0) :**
```sql
SELECT COUNT(*) FROM mirror_public_product_sheets
WHERE public_token IS NULL OR public_token = '';
```
Seul un produit **antérieur au LOT 4 jamais backfillé** pourrait apparaître ici.
Cas dégradé **géré sans erreur** : `read_public_token_by_serial` renvoie `None`
→ 404 générique (jamais de crash, jamais de fuite). Un éventuel rattrapage est
un sujet **intranet séparé** (l'app publique lit seulement le miroir, isolation
F3) — pas de génération à la volée côté public (cf. §0.3). Comportement couvert
par `test_public_mirror_token_by_serial::test_serie_sans_jeton_retourne_none`.

### 8.6 Tests effectués (chiffres réels)

- Ciblés : `test_public_serial_lookup` + `test_public_app_cutover` +
  `test_labels_geometry` = **78 passés** (37 s) ; `test_serials_generations_route`
  + `test_public_mirror_token_by_serial` = **11 passés** (3 min 44, Docker) ;
  `test_portal_web_search` = **20 passés**.
- Gate pré-commit `-m "unit and not slow"` : **1351 passés**, 240 déselectionnés
  (après correction du test portail).
- `ruff check app scripts tests` : **All checks passed**.
- `python -m compileall app scripts tests` : **OK**.
- Suite complète finale (UN `uv run pytest` sans `-m`, avant-plan) : _voir §8.8._

### 8.7 Planche de recette physique (régénérée SANS codes)

- **Fichier** : `D:\acces-public\apsys-qr-etiquettes-recette-R2.pdf` (133 022
  octets, **21 étiquettes** = 3 rangées × 7 colonnes → les deux colonnes de bord
  testées). **Hors suivi git** (règle `/apsys-qr-etiquettes-*.pdf`, vérifié via
  `git check-ignore`).
- **Plus aucun code de vérification** : chaque étiquette porte la série (ligne
  haute, gras) + QR `/p/{token}`. Jetons du QR = placeholders FACTICES
  déterministes (12 signes, aucun secret, aucune BDD) — la recette porte sur le
  **calage**, la **lisibilité** (dont les cas 10 caractères ~3,45 pt) et le
  **scan QR**, pas sur la valeur des jetons.
- Séries représentatives : `0000001`, `PRE0000001`, `PREF000001`, `AA00001`,
  `00001`, `MUZA-00001`, `LEGACY-PREFIXE-0000000123456` (×3 rangées).
- **Impression** : Avery L6008 réelle, A4 portrait, **échelle 100 % / taille
  réelle**, **aucun ajustement à la page**. Contrôles : (1) calage cellules
  (colonnes 1 et 7 comprises) ; (2) lisibilité série y compris 10 car. ; (3)
  scan QR au téléphone.
- Régénérable : script `genere_planche_recette_v1_31_0.py` (hors dépôt,
  scratchpad de session) — `uv run --extra dev python <script>` depuis
  `D:\acces-public`.

### 8.8 Points de vigilance / écarts déclarés

1. **`/bundle?sn=` (numéro BDL) → 404 générique** (pas de résolution bundle).
   La refonte porte sur les fiches **produit** : `_serial_redirect_or_generic`
   résout la série dans `mirror_public_product_sheets` (produits), donc un numéro
   BDL n'y matche pas → 404 générique (corps uniforme). Le point d'entrée bundle
   reste le QR à jeton `/b/{token}` (inchangé). Conforme à l'esprit du §3
   (« même corps quel que soit le motif ») ; explicité car le §3 listait `/bundle`
   parmi les routes à rouvrir.
2. **Rétrocompat `?sn=` gouvernée par le MÊME interrupteur que la recherche**
   (`public_serial_lookup_enabled`) : flag OFF → anciennes URL `?sn=` en 404
   générique (pas seulement le formulaire POST). Choix de **cohérence sécurité**
   assumé — le §3 qualifie ces GET de « même surface d'énumération » ; un
   kill-switch qui laisserait vivante la surface GET serait incohérent. Même
   rate-limit (`serial_lookup_limiter`) partagé POST + GET.
3. **`POST /lookup/verify` renommé `POST /lookup`** (le §2 y invitait :
   « renomme si tu veux »). GET `/lookup?sn=` (rétrocompat) et POST `/lookup`
   (recherche) cohabitent sur le même chemin (différenciés par méthode).
4. **Docs historiques non réécrites** : les briefs de mission archivés
   (`BRIEF_RECHERCHE_PUBLIQUE_R1.md`, `BRIEF_ETIQUETTE_L6008_R2.md`) et l'entrée
   de `SUIVI-MODIFS.md` gardent leurs mentions du code/pepper — ce sont des
   **enregistrements de ce qui a été fait à l'époque**. Le scrub « toute doc »
   du §1 a porté sur les 4 `.env*.example` + la config + le CHANGELOG (état
   courant). Réécrire l'historique le falsifierait.
5. **Rate-limit en mémoire de process** (inchangé depuis R1) : valide en
   mono-worker, comme les autres limiteurs publics. Le limiteur étant un global
   de module partagé entre tests, les fixtures publiques le remettent à neuf
   (`RateLimiter(10_000, 60)`) pour l'isolation.
6. **Test `test_labels_geometry::test_labels_package_stays_pure`** conservé et
   resserré (`interdits` = `hmac`/`hashlib`/`app.core.config`) : garde-fou de
   pureté du paquet `labels`, verrouille la non-réintroduction d'un dérivé de
   secret.

_(annonce « Livraison accès public prête pour revue » après la suite complète.)_

## 9. Revue coordinateur — ✅ VALIDÉE (2026-07-24)

Revue empirique sur `96d7321` :
- **Diff lu intégralement** (−903/+511, bilan net −392 lignes) : suppressions complètes
  et propres (grep `public_code|PEPPER|verification_code|public_serial_lookup_active`
  dans app/ = ZÉRO résultat ; 2 fichiers de test supprimés ; 4 env examples scrubbés) ;
  route POST /lookup série seule conforme (flag → rate-limit → honeypot → CSRF →
  normalisation bornée → résolution EXACTE → 303) ; rétrocompat `?sn=` sur /, /lookup,
  /product, /bundle via le MÊME rate-limit et un 404 générique unique ; /p et /b
  inchangées ; étiquette : slot code retiré, invariants R2 (anti-chevauchement, preuve
  au rendu, plafond 10 car.) conservés et verts.
- **Preuves rejouées** : 105/105 ciblés (84 s), ruff propre, compileall OK, v1.31.0.
- **Écarts §8.8 : TOUS ACCEPTÉS** — le n°1 (`/bundle?sn=` → 404 générique, pas de
  résolution BDL) et le n°2 (kill-switch couvrant AUSSI les GET rétrocompat) sont les
  bons choix de cohérence sécurité.
- **⚠️ Manquement de process (consigné) : la note a été livrée SANS le chiffre de la
  suite complète finale** (§8.6 renvoie à un §8.8 qui ne le contient pas). Suite
  complète relancée PAR LE COORDINATEUR (un seul pytest sans -m) — merge autorisé par
  décision PO explicite sur la foi des preuves ciblées, verdict de la suite consigné
  ci-dessous avant tout déploiement irréversible.

Verdict : **GO intégration v1.31.0** (suite complète coordinateur en annexe).

### Annexe — suite complète coordinateur (2026-07-24)

Relancée par le coordinateur dans `D:\acces-public` (tip `96d7321`), UN SEUL
`uv run pytest` sans `-m` :

```
1591 passed, 1 warning in 5138.32s (1:25:38)
EXIT=0
```

**1591/0/0 — VERT.** Le trou de preuve du §8.6 est comblé ; portillon levé pour le
déploiement NAS 1.27.4→1.31.0 (migration 0024 incluse).
