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

---

**Exécuté par** Claude Opus 5, effort haut. Branche `feat/sav-rma-s4`, worktree
`D:\sav-s4`, base `1795a73` (brief) sur `60404ba` = `main` = v1.37.0.
**Rien poussé.** Version livrée : **1.38.0**. **Zéro migration Alembic**, **zéro
permission nouvelle**, conformément à §2.1 et §7.

### 9.1 Fichiers touchés, commit par commit

| Commit | Portée | Fichiers |
|---|---|---|
| `0f424fa` | Vocabulaire | `app/domain/rma/constants.py` (+10), `tests/test_rma_domain.py` (16 → 18 types) |
| `a5325aa` | Cas d'usage | `app/application/rma/public_token.py` (nouveau, 131 L), `app/application/rma/__init__.py` (+11) |
| `a12d2e4` | Générateur PDF | `app/domain/labels/documents.py` (+99), `app/domain/labels/__init__.py` (+12) |
| `cdee37b` | Routes | `app/web/routes/rma.py` (+139) |
| `8328429` | UI | `app/templates/rma/detail.html` (+64) |
| `39ae213` | Tests | `tests/test_rma_public_token_s4.py` (nouveau, 29 tests), `tests/test_rma_label_pdf_s4.py` (nouveau, 14 tests) |
| `17650e0` | Bump | `pyproject.toml`, `app/__init__.py`, `CHANGELOG.md`, `uv.lock` |

### 9.2 Comment §4.1 à §4.4 sont tenus

**§4.1 — la régénération tue VRAIMENT l'ancienne URL.**
`regenerate_public_token` écrase la colonne (`app/application/rma/public_token.py:68`).
Comme `rma_cases.public_token` est UNIQUE et que la lecture publique passe
exclusivement par `RmaRepository.find_by_public_token`
(`app/domain/repositories/rma.py:403`, `WHERE public_token = :valeur`), l'ancienne
valeur ne résout plus rien : il n'existe aucune seconde colonne, aucun cache, aucune
table d'historique où elle survivrait. Le test exigé est
`tests/test_rma_public_token_s4.py::test_regeneration_tue_vraiment_l_ancienne_url` :
il capture l'ancien jeton, régénère, puis assert `find_by_public_token(ancien) is None`
**et** `find_by_public_token(nouveau).id == case_id` — pas seulement « le jeton a
changé ».

**§4.2 — jamais d'étiquette avec un QR mort.** Deux barrages, à deux couches.
1. Route : `_rma_public_url` rend la **chaîne vide** si le jeton est `NULL`
   (`app/web/routes/rma.py:956-957`), et `rma_label` refuse alors avec
   `redirect_to(..., msg="Lien public révoqué — régénérez-le avant d'imprimer.")`
   (`:987-991`). Elle ne régénère pas, elle ne produit pas de PDF.
2. Domaine : `rma_label_pdf` lève `ValueError` sur une URL vide
   (`app/domain/labels/documents.py:423`) — un futur appelant qui oublierait le
   contrôle de la route casse bruyamment au lieu de coller un QR mort sur un carton.
   Le message ne fabrique jamais un `/r/` tronqué : l'URL est vide ou complète.
Tests : `test_impression_refusee_sur_jeton_revoque` (vérifie AUSSI que le générateur
n'est **pas appelé** et que le jeton reste `NULL` après la tentative) et
`test_url_vide_refusee`.

**§4.3 — le jeton ne fuit ni dans l'historique ni dans les journaux.**
Les deux `record_event` du module (`public_token.py:70-78` et `:99-105`) ne passent
**ni `old_values`, ni `new_values`, ni `event_metadata`** — seulement le type et une
description fixe. `record_label_printed` (`:121-127`) ne consigne que
`{"format": "Avery J8165", "copies": N}`. Aucun `logger` n'est introduit. Les deux
messages de flash des POST (`app/web/routes/rma.py:1026-1029` et `:1044`) sont des
constantes sans interpolation du jeton, et `regenerate_public_token` retourne bien la
nouvelle valeur mais la route **l'ignore volontairement** (`:1023`). Le seul point
d'affichage est le contexte `public_url` du détail (`:317`), derrière `rma.view`.
Tests : `test_le_jeton_n_apparait_nulle_part_dans_le_journal` (balaie description,
`old_values`, `new_values`, `event_metadata` de TOUS les événements, pour les deux
jetons successifs) et `test_parcours_complet_regenerer_puis_revoquer` (vérifie que ni
l'ancien ni le nouveau jeton n'apparaissent dans l'en-tête `Location` du PRG).

**§4.4 — zéro contact avec le miroir.** `app/domain/mirror_sync.py` n'apparaît dans
aucun diff du lot (cf. tableau §9.1 : 9 fichiers applicatifs, aucun n'est le miroir,
le module public ou le portail). Rien n'est projeté : après S4 un dossier a un jeton
et ne publie rien, ce qui est l'état normal jusqu'à S5.

### 9.3 Écarts et décisions — TOUS, y compris les évidents

1. **Une troisième fonction dans `public_token.py` : `record_label_printed`.** Le §3.2
   n'en prescrivait que deux. Le §3.4 exige pourtant l'événement `label.printed` sur
   la route PDF, et le §7 interdit toute transaction en présentation : la trace devait
   donc vivre dans un cas d'usage. Elle est placée dans le même module (elle relève du
   même sujet : le support public du dossier) plutôt que dans un fichier de plus.
   Précédent exact côté logistique : `tracer_export_etiquette_bundle`
   (`app/application/logistique/bundles.py:47`), qui ne porte lui aussi que la trace.
2. **Mise en page de l'étiquette différente du gabarit bundle.** `bundle_label_pdf`
   place le QR à gauche et tout le texte dans une colonne de ~45 mm. `RMA-2026-000123`
   en Helvetica-Bold 20 pt mesure ~63 mm : il aurait débordé ou fallu le rétrécir au
   point de le rendre illisible sur un carton. L'étiquette SAV met donc le numéro dans
   une **bande haute pleine largeur** (~87 mm utiles) et partage la bande basse entre
   le QR (34 mm) et client/séries. Même planche, même pagination, même `draw_qr` — la
   géométrie J8165 (`documents.py:26-33`) n'est pas touchée.
3. **Séries tronquées à 5, pas davantage.** Le brief demandait « +N plutôt que de
   déborder » sans fixer le seuil. À 5 séries, la ligne « +N » retombe à 9,5 mm du bas
   de cellule, donc **au-dessus** de la marge de 6 mm ; à 6 elle tombait à 5,3 mm, sous
   la marge. Le calcul est écrit en commentaire (`documents.py:395-398`).
4. **`rma_label_pdf` lève `ValueError` sur une URL vide.** Ajout par rapport à la
   signature du §3.3, qui ne prescrivait pas de comportement d'erreur. Justification
   en §4.2 ci-dessus : c'est le second barrage du seul défaut du lot qu'aucun test
   fonctionnel naïf ne révèle. Un appel légitime ne peut pas déclencher ce chemin (la
   route contrôle avant), donc aucun risque de 500 en production.
5. **`_rma_public_url` prend le `RmaCase`, pas un numéro de dossier.** `_bundle_public_url`
   prend un `bundle_serial` et va chercher le jeton en base ; ici le dossier est déjà
   chargé par la route, une seconde requête n'aurait rien apporté.
6. **Le contexte du détail reçoit `public_url` (`app/web/routes/rma.py:317`).** Non
   demandé explicitement, mais le §3.5 exige d'afficher l'URL : elle est calculée côté
   route (le template ne sait pas lire les réglages) et la chaîne vide fait office de
   « révoqué », sans exposer le jeton brut au gabarit.
7. **`rma_label_pdf` exporté depuis `app/domain/labels/__init__.py`** (import paresseux,
   comme ses trois voisines) — cohérence de la façade du paquet ; la route importe
   toutefois depuis `documents` directement, comme le fait `logistique.py`.
8. **`tests/test_rma_domain.py` modifié** : `len(EVENT_TYPES) == 16` devenait faux.
   Passé à 18 avec l'appartenance des deux nouvelles clés vérifiée explicitement.
   C'est le seul test existant touché par le lot.
9. **Bouton d'impression `disabled` plutôt que masqué** quand le lien est révoqué
   (`detail.html:349-357`), avec la mention « Régénérez le lien public avant
   d'imprimer ». Le §3.5 laissait le choix : le bouton grisé explique la situation, un
   bouton disparu laisserait croire à un problème de droits. Le refus **serveur**
   (§4.2) reste la garde réelle ; le `disabled` n'est qu'un confort.
10. **Découpage des permissions conservé tel quel** (`rma.print_label` pour imprimer,
    `rma.edit` pour toucher au lien) : aucune objection, appliqué à la lettre. Il est
    testé **dans les deux sens** — un rôle `rma.view + rma.print_label` ne peut ni
    régénérer ni révoquer (403), un rôle `rma.view + rma.edit` ne peut pas imprimer
    (403). ⚠️ Conséquence à connaître du PO : **l'opérateur n'a `rma.print_label` ni
    `rma.edit` au seed** — il ne peut donc ni imprimer ni toucher au lien tant que le
    PO ne coche pas la permission dans `/admin/roles`. Aucune migration de seed n'a
    été faite (interdite par §7) : c'est un réglage, pas un correctif.
11. **`copies` borné dans la route ET dans le générateur.** La route ramène dans
    [1, 8] (`rma.py:993`) ; `rma_label_pdf` reborne de son côté (patron bundle
    conservé). Redondance assumée : le générateur est public dans le domaine.
12. **Aucun nettoyage de portée hors lot.** `mirror_sync.py`, le module public, le
    portail, les jetons produits et bundles : pas une ligne touchée.

### 9.4 Preuves

- **Ciblés** — `tests/test_rma_public_token_s4.py` : **29 passed** en 3 min 52.
  `tests/test_rma_label_pdf_s4.py` + `tests/test_rma_domain.py` +
  `tests/test_architecture_garde_fous.py` : **240 passed** en 2,97 s (allowlist du
  garde-fou toujours **vide** : aucune transaction dans les nouvelles routes).
  `tests/test_labels_geometry.py` : **53 passed**.
- **Suite complète** — `uv run pytest`, **UN SEUL run, SANS `-m`**, aucun découpage,
  aucun écart à déclarer sur ce point :
  **`1821 passed, 1 warning in 5834.61s (1:37:14)`** — **0 échec, 0 skip**.
  Docker était disponible : les tests `integration` et `concurrency` ont donc bien
  été joués dans ce run (aucun skip), il n'y a pas eu à couvrir `-m concurrency`
  séparément. Le compte confirme l'absence de régression : **1778** (baseline S3b,
  cf. note de livraison S3b) **+ 43 nouveaux** (29 `test_rma_public_token_s4` + 14
  `test_rma_label_pdf_s4`) **= 1821**. L'unique avertissement est celui,
  préexistant, de `conftest_mariadb` (« Module already imported so cannot be
  rewritten »), sans rapport avec ce lot.
- **`ruff`** — `uv run --extra dev python -m ruff check app/ tests/` → *All checks
  passed!* (⚠️ `ruff` n'est pas installé dans le venv par défaut de ce worktree, il
  faut l'extra `dev` : `uv run --extra dev python -m ruff check …`).
- **`uv lock --check`** — *Resolved 75 packages*, sans écart ; `uv.lock` porte bien
  `version = "1.38.0"` (ligne 56).
- **Rendu PDF vérifié à la main** : planche à 8 étiquettes générée avec un nom client
  de 38 caractères et 8 numéros de série (débordement « +N ») — 7 556 octets,
  signature `%PDF-`. Contrôle de géométrie fait au calcul (toutes les lignes de texte
  et le QR restent dans la cellule 99,1 × 67,7 mm), pas à l'œil : **aucune impression
  physique n'a été faite**, cf. recette ci-dessous.

### 9.5 Recette navigateur attendue après déploiement

Prérequis : `APSYS_MIRROR_PUBLIC_BASE_URL` renseigné sur le NAS (déjà le cas), un
dossier SAV existant. Déploiement **code-only, zéro migration**.

1. **Affichage** — ouvrir un dossier : le panneau « Lien public & étiquette » montre
   l'URL `https://<domaine public>/r/<jeton>`. Le jeton n'apparaît nulle part ailleurs
   (ni dans le journal du dossier, ni dans un bandeau de message).
2. **Étiquette** — demander 3 copies : un PDF `sav-RMA-AAAA-XXXXXX-J8165.pdf` se
   télécharge, 3 étiquettes sur la planche, numéro RMA lisible en gras, client et
   séries présents. Le journal du dossier gagne une ligne « Étiquette générée ».
3. **Régénération** — noter l'URL, cliquer **Régénérer** (confirmation attendue) :
   l'URL affichée change, le journal gagne « Lien public régénéré », et l'ancienne URL
   saisie à la main donne un **404** (elle en donnera un pour deux raisons jusqu'à S5 —
   cf. point 5).
4. **Révocation** — cliquer **Révoquer** : la mention « Lien public révoqué — aucune
   URL valide » remplace l'URL, le bouton d'impression est grisé. Forcer l'appel
   `/sav/dossiers/{id}/label.pdf` à la main doit **rediriger avec « Lien public
   révoqué — régénérez-le avant d'imprimer »**, et surtout **ne pas** produire de PDF
   ni ré-attribuer un jeton. **Régénérer** ensuite redonne une URL.
5. ⚠️ **Scanner le QR d'une étiquette imprimée renvoie un 404 jusqu'à S5.** La page
   `/r/{jeton}` est le périmètre du lot suivant ; l'étiquette porte volontairement
   l'URL **définitive**, parce qu'un carton ne se ré-étiquette pas quand la page
   arrive. **Ce n'est pas une anomalie de recette. Recommandation au PO : ne pas
   imprimer d'étiquettes de PRODUCTION avant la livraison de S5.**
6. **Réglage à cocher** (cf. écart 10) : si l'opérateur doit imprimer les étiquettes
   d'atelier, cocher `rma.print_label` pour le rôle `operateur` dans `/admin/roles`.
   À ne PAS cocher : `rma.edit`, qui donnerait aussi le droit de couper l'accès client.
7. **Impression physique** — non recettée ici (planche J8165 jamais sortie sur
   imprimante). À faire par le PO sur une planche Avery J8165 réelle avant tout usage
   terrain, comme cela avait été fait pour la L6008.
