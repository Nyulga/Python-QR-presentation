# BRIEF — Mission SAV/RMA, lot S4 : étiquette du dossier + lien public révocable

> Branche `feat/sav-rma-s4`, worktree `D:\sav-s4`, base `60404ba` = `main` = v1.37.0.
> **Cible de version : 1.38.0.** Aucun autre lot backend en vol — le numéro est libre.
> Cadrage de référence : `docs/ai/CADRAGE_SAV_RMA.md` (décision **D6** = gabarit J8165,
> **D3** = consultation client par jeton, point §7.5 = « révocation/régénération :
> nouvelle valeur + audit ; l'ancienne 404 »).

## 0. But du lot

Donner au dossier SAV son **support physique** et son **adresse publique maîtrisée** :

1. une **étiquette PDF** (gabarit Avery J8165, grande étiquette colis) à coller sur le
   carton de retour, portant le numéro `RMA-AAAA-XXXXXX` et un **QR** ;
2. la **maîtrise du lien public** : régénérer le jeton (l'ancienne URL cesse de
   fonctionner) ou le révoquer (plus aucune URL valide), avec trace dans l'historique.

**Ce lot ne crée AUCUNE page publique.** Le QR pointe vers `/r/{jeton}`, qui n'existera
qu'en **S5**. Voir §2.4 : c'est assumé et documenté, pas un oubli.

**AUCUNE migration Alembic.** Tout le schéma nécessaire existe depuis `0024` — voir §2.1.
Si vous croyez avoir besoin d'une colonne, relisez §2.1 puis déclarez-le en §10 comme
écart AVANT d'écrire quoi que ce soit.

## 1. Modèle / effort

**Claude Opus 4.8, effort HAUT.** Le lot touche un **jeton d'accès public** : c'est la clé
qui ouvrira la consultation client. Une régénération qui laisse l'ancienne URL vivante, ou
une étiquette imprimée avec un QR mort, sont des défauts qu'aucun test fonctionnel naïf ne
révèle. Surface de niveau 3 (PROJECT_RULES §114).

## 2. État des lieux — VÉRIFIÉ fichier par fichier, ne pas redécouvrir

### 2.1 Le schéma est déjà prêt (raison pour laquelle il n'y a pas de migration)

- `rma_cases.public_token` : `String(32)`, **NULLABLE**, **UNIQUE** — posée par la
  migration `0024` (`alembic/versions/0024_rma_module.py:171` et `:188`).
- Le modèle documente explicitement l'intention (`app/domain/models.py:1034`) :
  « `public_token` est NULLABLE bien qu'il soit posé dès la création : la révocation /
  régénération (S4) doit pouvoir laisser un dossier temporairement sans lien public
  valide ». **La révocation = mettre la colonne à `NULL`. La régénération = y écrire une
  nouvelle valeur.** Rien d'autre à stocker.
- `rma_events.event_type` est un `sa.String(length=50)` libre
  (`0024_rma_module.py:300`) : **ajouter des types d'événement ne demande aucune
  migration** (pas d'ENUM, pas de CHECK).
- La permission **`rma.print_label`** (« Imprimer l'étiquette d'un dossier SAV ») existe
  déjà au registre (`app/domain/permissions.py:118`) et est accordée à `admin` au seed.

### 2.2 Le jeton est DÉJÀ attribué à la création — piège n°1

`RmaRepository.create` appelle `generate_public_token()`
(`app/domain/repositories/rma.py:108`). Donc **tout dossier existant en production a déjà
un jeton**, et `find_by_public_token` existe déjà (`:403`).

⇒ **Ne réattribuez PAS de jeton à l'impression.** Et n'écrivez aucun code qui suppose
`public_token` non nul : après une révocation il est `NULL`. Voir §4.2.

### 2.3 Briques à réutiliser telles quelles

| Besoin | Brique existante | Emplacement |
|---|---|---|
| Jeton opaque (~80 bits, base64url) | `generate_public_token()` | `app/domain/services/public_token.py:40` |
| Validation de format | `is_valid_public_token()` | idem `:49` |
| Planche J8165 (8 étiquettes/page) | `bundle_label_pdf()` — **patron à calquer** | `app/domain/labels/documents.py:342` |
| Constantes de géométrie J8165 | `J8165_COLS` / `J8165_ROWS` + gabarit | `app/domain/labels/geometry.py` |
| Dessin du QR dans le PDF | `draw_qr` | `app/domain/labels/qr.py` |
| Route PDF (permission → charge → génère → trace → `Response`) | `logistique_bundle_label` — **patron à calquer** | `app/web/routes/logistique.py:564-590` |
| URL publique à jeton | `_bundle_public_url` — **patron à calquer** | `app/web/routes/logistique.py:53-63` |
| Domaine public configuré | `AppSettingRepository.public_base_url(settings.mirror_base_url)` | cf. `_bundle_public_url:59` |

### 2.4 Le QR pointera vers une page qui n'existe pas encore — ASSUMÉ

D3 fixe l'adresse de consultation client à **`/r/{jeton}`** sur l'app publique, et cette
page est le périmètre de **S5**. L'étiquette doit néanmoins porter **l'URL définitive** :
une étiquette est collée sur un carton, elle ne se re-imprime pas quand la page arrive.

⇒ Jusqu'à S5, scanner le QR donne un **404**. C'est à écrire dans la note de livraison
§10 et dans la recette : ce n'est pas une anomalie. Recommandation à relayer au PO :
**ne pas imprimer d'étiquettes de production avant S5.**

## 3. Travail attendu

### 3.1 Vocabulaire — `app/domain/rma/constants.py`

Deux types d'événement additifs, à ajouter **aux trois endroits** (constante,
`EVENT_TYPES`, `EVENT_LABELS` — ils doivent rester synchronisés) :

- `EVENT_TOKEN_REGENERATED = "token.regenerated"` → « Lien public régénéré »
- `EVENT_TOKEN_REVOKED = "token.revoked"` → « Lien public révoqué »

`EVENT_LABEL_PRINTED = "label.printed"` **existe déjà** (`:217`) : réutilisez-le, n'en
créez pas un second.

### 3.2 Couche application — nouveau `app/application/rma/public_token.py`

Deux cas d'usage, dans le style des modules S2 (transaction portée par le cas d'usage,
aucun `commit` ailleurs, événement d'historique dans la MÊME transaction) :

```
regenerate_public_token(db, user, case) -> str    # renvoie le NOUVEAU jeton
revoke_public_token(db, user, case) -> None
```

Règles :

- **Régénérer** : nouvelle valeur via `generate_public_token()`, l'ancienne devient
  inutilisable **de fait** (colonne écrasée). Événement `token.regenerated`.
  Métadonnées de l'événement : **JAMAIS le jeton** (ni l'ancien ni le nouveau) — un
  historique lisible par un opérateur ne doit pas contenir la clé d'accès. Consignez
  seulement le geste et l'auteur.
- **Révoquer** : `public_token = NULL`. Événement `token.revoked`. **Idempotent** :
  révoquer un dossier déjà révoqué ne lève pas d'erreur et n'écrit pas un second
  événement.
- **Régénérer après révocation est permis** (c'est le chemin de retour : on redonne un
  lien au client).
- **Aucune garde d'état terminal.** Révoquer est justement le geste utile *après* la
  clôture ; réimprimer une étiquette d'un dossier clos est légitime.
- Exportez les deux dans `app/application/rma/__init__.py`.

### 3.3 Générateur d'étiquette — `app/domain/labels/documents.py`

```
rma_label_pdf(rma_number, client_name, serials, qr_url, copies=1) -> bytes
```

Calqué sur `bundle_label_pdf` (même planche, même logique de pagination, même
`draw_qr`). Contenu de l'étiquette :

- le **numéro `RMA-AAAA-XXXXXX`** en évidence (c'est ce qu'un humain lit sur le carton) ;
- le **nom du client** ;
- les **numéros de série** du dossier, tronqués proprement s'ils ne tiennent pas
  (indiquez « +N » plutôt que de déborder du gabarit) ;
- le **QR** de `qr_url`.

**Interdit absolu** : aucun numéro de série dans l'URL du QR. Le QR encode le **jeton
opaque**, jamais une donnée métier — c'est l'acquis du LOT 4 (jetons opaques), ne le
défaites pas.

### 3.4 Routes web — compléter `app/web/routes/rma.py`

| Méthode + chemin | Permission | Effet |
|---|---|---|
| `GET /sav/dossiers/{case_id}/label.pdf` | `rma.print_label` | PDF J8165, `copies` borné à [1, 8] (patron bundle), événement `label.printed` |
| `POST /sav/dossiers/{case_id}/token/regenerate` | `rma.edit` | nouveau jeton + flash |
| `POST /sav/dossiers/{case_id}/token/revoke` | `rma.edit` | jeton à `NULL` + flash |

**Choix de permissions à respecter, et pourquoi** : `rma.print_label` pour **imprimer**
(geste d'atelier, l'opérateur peut l'avoir), `rma.edit` pour **toucher au lien public**
(couper ou déplacer l'accès client est une décision sur le dossier ; l'opérateur ne l'a
pas au seed). Une permission dédiée aurait imposé une migration de seed : **délibérément
évité**. Si vous jugez ce découpage mauvais, ne le changez pas — déclarez-le en §10.

Patron obligatoire, sans exception (identique à S3a/S3b) : pour les POST,
`_load_for_action(request, db, "<permission>")` — donc CSRF **avant** la permission — puis
le cas d'usage dans un `try/except RmaDomainError` → `redirect_to(..., msg=str(exc))`.
Une erreur métier ne produit **jamais** un 500. Aucune transaction dans la route.

Ajoutez aussi un helper local `_rma_public_url(db, case) -> str` calqué sur
`_bundle_public_url` : `{base}/r/{jeton}`, et **chaîne vide si le jeton est `NULL`**.

### 3.5 UI — `app/templates/rma/detail.html`

Un bloc `.ds-panel` « Lien public & étiquette », après les pièces jointes :

- l'**URL publique** en clair et copiable si elle existe ; sinon la mention explicite
  « Lien public révoqué — aucune URL valide » ;
- bouton **« Étiquette PDF (J8165) »** avec un choix de nombre de copies, visible sous
  `user_can("rma.print_label")` — **désactivé (ou masqué) si le jeton est `NULL`**, voir
  §4.2 ;
- boutons **Régénérer** / **Révoquer** sous `user_can("rma.edit")`, avec
  `data-confirm="…"` (patron des suppressions de S3b) car ces gestes cassent les
  étiquettes déjà imprimées ;
- charte `.ds-*` / `.pg-*`, jeton CSRF dans chaque formulaire, aucun `|safe`.

## 4. Points de sécurité OBLIGATOIRES

### 4.1 La régénération doit VRAIMENT tuer l'ancienne URL

Test explicite exigé : capturer l'ancien jeton, régénérer, puis vérifier que
`find_by_public_token(ancien)` rend `None` **et** que le nouveau est différent. C'est
l'invariant du lot ; un test qui ne vérifie que « le jeton a changé » ne suffit pas.

### 4.2 Jamais d'étiquette avec un QR mort — piège n°2

Si `public_token` est `NULL` (dossier révoqué), la route d'impression **refuse** :
`redirect_to(..., msg="Lien public révoqué — régénérez-le avant d'imprimer.")`. Elle ne
doit **ni** régénérer silencieusement (le PO aurait révoqué pour rien), **ni** produire
un PDF avec un QR vide ou pointant sur `/r/` (URL cassée collée sur un carton).

### 4.3 Le jeton ne fuit pas dans l'historique ni dans les journaux

Ni les métadonnées d'événement, ni un `logger`, ni un message de flash ne doivent
contenir la valeur du jeton. Le lien complet s'affiche dans la page du dossier (derrière
`rma.view`) et nulle part ailleurs.

### 4.4 Zéro contact avec le miroir

`app/domain/mirror_sync.py` **n'est pas touché par ce lot**. La projection d'un dossier
vers le public est le périmètre de S5. Un dossier peut avoir un jeton sans rien publier —
c'est l'état normal après S4.

## 5. Tests (obligatoires, dans ce lot)

Nouveau fichier `tests/test_rma_public_token_s4.py` (et, si c'est plus lisible, un second
pour le PDF) :

- **Cas d'usage** : régénération (ancien jeton mort — §4.1), révocation (colonne à `NULL`),
  révocation idempotente, régénération après révocation, événements écrits avec le bon
  type, **absence du jeton dans les métadonnées d'événement**.
- **Routes** : matrice CSRF absent / CSRF invalide / sans permission (les trois pour
  chacun des deux POST), non connecté sur le `GET` PDF, `rma.print_label` sans `rma.edit`
  ne peut pas révoquer, `rma.edit` sans `rma.print_label` ne peut pas imprimer.
- **PDF** : les octets commencent par `%PDF`, `copies` hors bornes est ramené dans
  [1, 8], en-tête `Content-Disposition` avec un nom de fichier propre, et **le contenu du
  PDF ne contient aucun numéro de série dans l'URL** (vérifiable en construisant l'URL
  attendue et en contrôlant qu'elle est bien celle passée au générateur).
- **Refus d'impression sur jeton révoqué** (§4.2).
- **Non-régression** : `tests/test_rma_web_routes.py`, `tests/test_rma_web_routes_s3b.py`,
  `tests/test_architecture_garde_fous.py` (allowlist ∅ intacte : aucune transaction dans
  les nouvelles routes).

**Grille d'exécution (règle de tous les briefs)** : ciblé pendant le développement →
`-m "unit and not slow"` avant chaque commit → **suite complète = UN SEUL
`uv run pytest` SANS `-m`, au premier plan, avant livraison**. Tout découpage est un écart
à déclarer en §10, et impose de couvrir explicitement `-m concurrency`.

> Note de contexte : la suite complète prend ~1 h 30 (~1780 tests). C'est connu et
> attendu ; ne la découpez pas pour aller plus vite.

## 6. Versioning

Bump **1.38.0** dans les **4 fichiers** : `pyproject.toml`, `app/__init__.py`,
`CHANGELOG.md` (entrée en tête, ordre décroissant) et **`uv.lock`** — ne pas oublier
`uv.lock`, c'est l'incident du lot C4bis. Vérifiez avec `uv lock --check`.

## 7. Interdits / garde-fous

- **Aucune migration Alembic** (cf. §2.1). Aucune nouvelle permission.
- **Aucun `commit` / `rollback` en couche présentation** — le garde-fou
  `tests/test_architecture_garde_fous.py` a une allowlist **vide**, elle doit le rester.
- **Aucune logique métier dans les routes** : elles appellent les cas d'usage.
- **Aucun secret, aucune IP, aucune URL de production** dans le dépôt. Le domaine public
  se lit dans les réglages / la configuration, jamais en dur.
- Ne touchez ni à `mirror_sync.py`, ni au module public, ni au portail.
- Ne modifiez pas le jeton public **des produits** ni celui **des bundles** : ce lot ne
  concerne que les dossiers RMA.
- Pas de `docker stop` / `rm` par filtre global : le démon Docker est partagé entre
  sessions, Ryuk nettoie les conteneurs de test. Ne touchez que vos propres conteneurs,
  par identifiant exact.

## 8. Livraison attendue

Commits atomiques par surface (vocabulaire → cas d'usage → générateur PDF → routes →
templates → tests → bump), **rien poussé**, puis **remplissez la §9 ci-dessous** et
arrêtez-vous sur « Revue S4 ».

## 9. Note de livraison (à remplir par l'exécuteur)

À documenter obligatoirement : les fichiers touchés commit par commit ; comment §4.1 à
§4.4 sont tenus (avec les numéros de ligne) ; **tous** les écarts et décisions, y compris
ceux qui vous semblent évidents ; les preuves (suite complète en un seul run, ciblés,
`ruff`, `uv lock --check`) ; et la recette navigateur attendue après déploiement — en
rappelant que **le QR renvoie un 404 jusqu'à S5** (§2.4).
