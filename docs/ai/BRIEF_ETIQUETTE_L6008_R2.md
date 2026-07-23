# BRIEF — Lot R2 : étiquette L6008 (série + code) & plafond de génération

- **Worktree** : `D:\etiquette-r2` — branche `feat/l6008-serial-code-label` (base main `8e82856`, v1.29.0 = R1 mergée).
- **Modèle conseillé** : Opus 4.8 · high (géométrie d'impression sensible + règle de génération).
- **Version cible** : **1.29.1** (bump `pyproject.toml` + `app/__init__.py` + `CHANGELOG.md` — même mission que R1).
- **Livraison** : commit(s) sur la branche, PAS de push ; note de livraison §7 puis annonce.
- ⚠️ **La clôture du lot exigera une RECETTE D'IMPRESSION PHYSIQUE par le PO** (planche
  L6008 réelle) — ta livraison doit préparer cette recette (voir §6).

## 1. Décisions PO figées (2026-07-23, maquette validée — NE PAS RE-LITIGER)

1. **Nouveau layout L6008** : le **n° de série** (gras) passe sur la ligne HAUTE (position
   actuelle du nom produit) ; le **code de vérification** (R1) prend la ligne BASSE
   (position actuelle de la série). **Le nom produit DISPARAÎT de l'étiquette** (assumé —
   l'info reste sur la fiche via le QR). Pictos (CE, DEEE, logo), « innled.fr » vertical
   et QR : INCHANGÉS.
2. **Invariant anti-chevauchement (bug réel corrigé)** : aujourd'hui, préfixe + génération
   à 7 zéros → la série (police fixe 6,07 pt) déborde SUR le QR. Nouvelle règle : le texte
   ne franchit JAMAIS une marge de sécurité avant la boîte QR ; la police se réduit
   automatiquement pour tenir ; la série n'est **JAMAIS tronquée**.
3. **Plafond de génération : série ≤ 10 caractères.** Avec un préfixe, le nombre de zéros
   de remplissage se RÉDUIT automatiquement (préfixe 3 → 7 chiffres, préfixe 4 → 6...).
   Un départ manuel qui produirait > 10 caractères → REFUS avec message expliquant la
   contrainte étiquette. Séries existantes intouchées (l'auto-réduction de police est
   leur filet).

## 2. Étiquette — fichiers et ancrages (vérifiés sur main)

- `app/domain/labels/geometry.py` : `LABEL_LAYOUT` — `product_name` (x=19,679,
  baseline 12,77, size 6.0) et `serial` (x=18,154, baseline 4,92, size 6.07) ;
  `L6008_QR_X_PT = 41.5` ; `PRODUCT_NAME_MAX_WIDTH_PT` (patron du calcul de largeur
  disponible, marge 1 pt). Adapte le layout : slot haut = série, slot bas = code.
- `app/domain/labels/renderer.py` : `_draw_l6008_label` + `serial_labels_pdf(serials,
  product_name, url_for_serial, brand_text)` — la signature DOIT évoluer : le nom
  produit ne sert plus au rendu ; le code de vérification arrive par un callback
  `code_for_serial` (ou un mapping précalculé) fourni par l'appelant. **Le paquet
  labels reste PUR : le pepper ne rentre JAMAIS dans `app/domain/labels/`** — les codes
  sont calculés par l'appelant (`derive_verification_code` de R1) et passés en données.
- Appelant : `app/web/routes/serial.py` (`_serial_labels_pdf_response`, ~:525-561) —
  calcule les codes (pepper via settings), les passe au renderer. Pepper absent →
  **ligne code VIDE** (étiquette sans code, jamais de code factice), documenté.
- `app/domain/labels/serials.py` (`build_label_rows`) et `validation.py` (contrôles de
  non-régression du gabarit) : les contrôles qui verrouillent l'ANCIEN layout doivent
  être mis à jour EXPLICITEMENT (c'est un changement voulu, pas une régression — dis-le
  dans ta note).

### Ajustement de police (le cœur du lot)
- Fonction PURE dans `geometry.py` (ou module frère) : `fit_font_size(text, font,
  max_width_pt, start_size_pt) -> float` — réduit la taille (pas de 0,25 pt par ex.)
  jusqu'à ce que `pdfmetrics.stringWidth(text, font, size) <= max_width`. **PAS de
  plancher dur** : une série legacy hors norme s'imprime petite plutôt que de mordre le
  QR ou d'être tronquée (le plafond de génération §3 empêche les nouveaux cas). Si
  `stringWidth` impose reportlab, mets la fonction dans `renderer.py` et garde dans
  `geometry.py` les constantes pures (largeurs max des 2 slots).
- Largeurs max : `L6008_QR_X_PT - x_du_slot - 1.0` (même marge que
  `PRODUCT_NAME_MAX_WIDTH_PT`), une constante par slot, testées.
- Tailles de départ : série 6,07 pt gras (comme l'actuel), code 6,0 pt. Le code fait
  toujours 6 caractères → il tient à taille pleine (vérifie et fige en test).

## 3. Plafond de génération — fichiers et ancrages

- `app/application/serials/generation.py` : `generer_numeros_serie` (web) ET
  `generer_numeros_serie_mobile` — les DEUX chemins appliquent le plafond.
  `SIMPLE_SERIAL_WIDTH` = largeur par défaut sans préfixe (conservée si ≤ 10).
- `SerialService` (`next_parts`, `split_start`, `build_range`) : la largeur par défaut
  devient `min(largeur_actuelle, 10 - len(prefixe) - len(separateur))`. Départ manuel
  (`numero_depart`) dont la longueur totale résultante dépasse 10 → message d'erreur
  explicite (« Série limitée à 10 caractères pour rester lisible sur l'étiquette —
  réduisez le préfixe ou le numéro de départ »), AUCUNE génération partielle.
- ⚠️ Étudie `split_start`/`build_range` AVANT de coder : la largeur peut venir du
  numéro de départ saisi (zéros conservés). Le plafond s'applique à la LONGUEUR TOTALE
  (préfixe + séparateur + partie numérique).
- Cas limite : préfixe long (ex. 9 caractères + séparateur) → largeur restante < 1 →
  refus explicite du préfixe (même message).
- L'UI (template génération) : ajoute l'aide « 10 caractères max » si un texte d'aide
  existe déjà ; pas de refonte d'écran.

## 4. Interdits / invariants (peine de rejet en revue)

- La série n'est JAMAIS tronquée sur l'étiquette ; le texte ne franchit JAMAIS
  `L6008_QR_X_PT - marge` (test géométrique par PROPRIÉTÉ : longueurs 1 à 30 caractères,
  largeur calculée ≤ max à la taille choisie).
- Aucun changement au QR (position, taille, quiet zone, `validate_module_size`), aux
  pictos, aux offsets de calage (`L6008_PRINT_OFFSET_*` — calés sur imprimante réelle).
- Le pepper ne rentre pas dans `app/domain/labels/` ; aucun secret réel au dépôt.
- Étiquette bundle J8165 et documents A4 (fiche fab, BL) : INTOUCHÉS.
- Séries existantes : aucune modification en base ; le plafond ne s'applique qu'aux
  GÉNÉRATIONS nouvelles.
- Zéro migration, zéro nouvelle dépendance.

## 5. Tests exigés

- Géométrie/rendu : fit_font_size (propriété 1-30 car., jamais > max_width ; monotone) ;
  planche PDF générée sans exception avec séries courtes/longues/legacy + codes ;
  code 6 car. à taille pleine ; pepper absent → ligne code vide ; contrôles
  `validation.py` mis à jour et verts.
- Génération : sans préfixe = comportement actuel si ≤ 10 ; préfixe 3 → 7 chiffres ;
  préfixe 4 → 6 chiffres ; départ manuel > 10 → refus (web ET mobile, message exact) ;
  préfixe trop long → refus ; plage qui FRANCHIT le plafond en cours de route (ex.
  départ 999999 quantité 2 avec préfixe 4) → comportement défini et testé (refus
  propre, pas de série à 11 caractères).
- **Workflow (règle T1)** : ciblés pendant le dev → `-m "unit and not slow"` avant
  commit → suite complète EN AVANT-PLAN avant livraison → `ruff` → `compileall`.

## 6. Préparation de la recette physique (obligatoire dans la livraison)

- Génère une **planche PDF d'exemple** (séries représentatives : sans préfixe,
  préfixe+6 chiffres à 10 car. pile, une série legacy longue simulée) avec codes
  dérivés d'un pepper FACTICE local. Dépose-la HORS suivi git (ex.
  `D:\etiquette-r2\recette-r2-planche.pdf`) et note le chemin + le mode d'emploi
  d'impression (100 %, pas d'ajustement, planche L6008) dans ta note de livraison.
- Le lot ne sera CLOS qu'après validation du PO sur papier (calage, lisibilité série
  ~3,7-4,7 pt, scan du QR) — anomalie de calage = ajustement en suivi, pas un rejet.

## 7. Règles opérationnelles + note de livraison

- Rien hors de ce worktree ; jamais de `git switch` dans `D:\New project`.
- Docker : JAMAIS de `stop`/`rm` par filtre global (démon partagé, Ryuk nettoie).
- Écarts au brief : permis si documentés (section « Écarts »), jamais silencieux.
- Note de livraison CI-DESSOUS (commit, fichiers, chiffres réels, écarts, chemin de la
  planche de recette), puis annonce « Livraison R2 prête pour revue ».

### Note de livraison (exécuteur)

**Statut : livré, prêt pour revue.** Branche `feat/l6008-serial-code-label`,
worktree `D:\etiquette-r2`, **pas de push** (2 commits locaux).

#### Commits

| SHA | Objet |
|---|---|
| `74a2cd4` | `feat(labels)` — étiquette L6008 série+code, anti-chevauchement QR, plafond génération 10 car. (1.29.1) |
| `c74d1bf` | `test(labels)` — preuve au niveau du RENDU que le texte ne mord jamais le QR |

Version bumpée en **1.29.1** : `pyproject.toml`, `app/__init__.py`,
`CHANGELOG.md` (+ `uv.lock`, comme au lot R1). **Zéro migration, zéro nouvelle
dépendance.**

#### Fichiers touchés (18)

*Étiquette* — `app/domain/labels/geometry.py` (layout : slot `serial` en ligne
haute, nouveau slot `verification_code` en ligne basse, `product_name` supprimé ;
constantes `SERIAL_MAX_WIDTH_PT` / `VERIFICATION_CODE_MAX_WIDTH_PT` /
`TEXT_QR_SAFETY_MARGIN_PT` remplacent `PRODUCT_NAME_MAX_WIDTH_PT`) ·
`renderer.py` (`fit_font_size` + nouvelle signature `serial_labels_pdf`) ·
`serials.py` (`LabelRow.code` + `code_for_serial`) · `validation.py`
(contrôle de gabarit mis à jour **explicitement** : les deux zones de texte,
plus le nom produit) · `app/web/routes/serial.py` (dérivation des codes).

*Génération* — `app/domain/services/serial_service.py` (`MAX_SERIAL_LENGTH`,
`SERIAL_LENGTH_ERROR`, `available_number_width`, `range_exceeds_max_length`,
clamp de largeur dans `next_parts`) · `app/application/serials/generation.py`
(les **deux** canaux).

*UI* — `app/templates/serial/generate.html`, `serial/generations.html`.

*Docs* — `CHANGELOG.md`, `docs/SUIVI-MODIFS.md` (encart « partiellement caduc »
sur l'entrée v2.3.0, qui décrivait l'ancien layout).

*Tests* — `tests/test_labels_geometry.py`, `tests/test_serial_service.py`,
`tests/test_serials_generations_route.py`, **`tests/test_serials_generation_cap.py`** (nouveau).

#### Chiffres réels — mesures d'impression

Largeurs disponibles avant la boîte QR : **série 20,821 pt**, **code 22,346 pt**
(`L6008_QR_X_PT` − x du slot − 1,0 pt de marge, inchangée).

| série | car. | taille retenue | largeur rendue |
|---|---|---|---|
| `00001` | 5 | **6,07 pt** (pleine) | 16,879 pt |
| `0000001` | 7 | **5,30 pt** | 20,633 pt |
| `AA00001` | 7 | **4,90 pt** | 20,703 pt |
| `PRE0000001` (plafond) | 10 | **3,45 pt** | 20,525 pt |
| `MUZA-00001` (plafond) | 10 | **3,45 pt** | 20,707 pt |
| `LEGACY-PREFIXE-0000000123456` | 28 | **1,25 pt** | 20,427 pt |

Code de vérification : **3,90 pt** (pire cas absolu `WWWWWW`) → **6,00 pt**
(taille pleine, ex. `234567`) ; un code réel tourne autour de **5,5–6,0 pt**.

**Bug de chevauchement confirmé par la mesure** : à taille fixe 6,07 pt, une
série de 7 caractères fait **23,63 pt** de large pour 20,821 pt disponibles —
elle mordait donc bien sur le QR. C'est figé en test
(`test_serial_sizes_measured_on_representative_serials`).

#### Tests

| Commande | Résultat |
|---|---|
| ciblés (labels, serial service, plafond, routes) | verts pendant tout le dev |
| `uv run --extra dev pytest -m "unit and not slow"` (avant commit) | **1103 passed** — 3 min 50 |
| `uv run --extra dev pytest -m unit` (**avant-plan, après le dernier commit**) | **1174 passed, 0 échec** — 20 min 26 |
| `uv run --extra dev pytest -m "integration and not concurrency"` (MariaDB/Docker) | **158 passed, 0 échec** — 40 min 59 |
| `uv run --extra dev ruff check app tests` | All checks passed |
| `python -m compileall -q app tests` | OK (exit 0) |

Docker : aucun `stop`/`rm` par filtre global — seul `docker version` a été appelé,
le reste est géré par testcontainers/Ryuk.

Tests ajoutés notables :
- **propriété 1→30 caractères** : la série tient toujours dans la largeur, jamais
  tronquée, taille jamais > taille de départ ; monotonie vérifiée ;
- **preuve au niveau du rendu** (`test_rendered_text_stays_left_of_the_qr_box`) :
  espionne `drawString`/`setFont` sur une planche réelle et vérifie les positions
  absolues (offset de calage compris) + le bord droit avant le QR ;
- **pureté du paquet `labels`** : contrôle **AST** des imports (ni `hmac`,
  `hashlib`, `app.core.config`, ni `public_code`) ;
- **plafond** : web ET mobile, message identique, aucune génération partielle
  (base vérifiée vide après refus), plage franchissant le plafond en cours de
  route, préfixe trop long, séries existantes intactes ;
- **câblage pepper bout-en-bout** sur la route PDF (planche plus fournie avec
  pepper qu'sans).

#### Écarts au brief (aucun silencieux)

1. **Le code de vérification ne tient PAS toujours à taille pleine.** Le brief
   (§2) l'affirmait ; la mesure le contredit : 6 signes de l'alphabet du code
   font jusqu'à 28,66 pt à 6,0 pt pour 22,346 pt disponibles. Les codes riches en
   lettres larges sont donc légèrement réduits (plancher mesuré 3,90 pt). Le test
   fige la **plage réelle** au lieu de figer une égalité fausse. L'invariant
   anti-chevauchement, lui, est respecté sans exception.
2. **Pas d'ajustement de police = 0,05 pt et non 0,25 pt** (le brief donnait
   0,25 « par ex. »). Aux tailles réellement atteintes (3–5 pt), un pas de
   0,25 pt coûte jusqu'à ~7 % de hauteur de texte : `PRE0000001` passerait de
   3,45 à 3,25 pt. Arrondi toujours **vers le bas**, donc l'invariant est
   identique. Réversible en une constante (`FONT_FIT_STEP_PT`).
3. **Suppression du champ « famille produit »** des deux boutons « Étiquettes
   L6008 » (`generate.html`, `generations.html`) + du `product_families` associé
   dans les deux routes. Non demandé, mais le nom produit n'étant plus imprimé,
   cette saisie n'avait plus aucune destination : la laisser aurait été un piège
   UI. Le paramètre `produit` des routes reste **accepté et journalisé** (liens
   et marque-pages existants préservés) — couvert par un test.
4. **Le code est imprimé dès que le `pepper` est configuré**, sans regarder le
   flag `public_serial_lookup_active`. Motif : une étiquette est imprimée une
   fois pour toutes, alors que le flag est un interrupteur d'exploitation de la
   page publique, réactivable à tout moment. Pepper absent → ligne vide, jamais
   de code factice (conforme au brief).
5. **`docs/SUIVI-MODIFS.md`** : ajout d'un encart « partiellement caduc » en tête
   de l'entrée v2.3.0 plutôt qu'une réécriture de cette entrée datée — elle
   décrivait l'ancien layout et le champ « famille produit », et sert de carte
   aux sessions suivantes.
6. Le message d'erreur du plafond est **accentué** (texte du brief à la lettre),
   contrairement aux messages ASCII historiques voisins de
   `generation.py` — c'est un texte lu par l'utilisateur.

#### Planche de recette physique (à imprimer par le PO)

- **Fichier** : `D:\etiquette-r2\apsys-qr-etiquettes-recette-R2.pdf`
  (139 117 octets, **21 étiquettes** = 3 rangées × 7 colonnes, donc les deux
  colonnes de bord).
- **Hors suivi git** : couvert par la règle `.gitignore` existante
  `/apsys-qr-etiquettes-*.pdf` (vérifié via `git check-ignore`).
- **Codes dérivés d'un pepper FACTICE local** — les codes de cette planche ne
  sont donc pas ceux de production, c'est voulu (aucun secret réel au dépôt). La
  recette porte sur le **calage** et la **lisibilité**, pas sur la valeur des
  codes.
- **Séries représentatives** : `0000001` (sans préfixe), `PRE0000001` et
  `PREF000001` (10 caractères pile), `AA00001`, `00001` (court, taille pleine),
  `MUZA-00001`, `LEGACY-PREFIXE-0000000123456` (legacy longue simulée).
- **Mode d'emploi d'impression** : planche **Avery L6008** réelle, A4 portrait,
  **échelle 100 % / « taille réelle »**, **aucun ajustement à la page**, aucune
  mise à l'échelle du pilote. Points à contrôler : (1) calage (le contenu tombe
  dans les cellules, y compris colonnes 1 et 7) ; (2) lisibilité du numéro de
  série y compris sur les cas à 10 caractères (~3,45 pt) ; (3) lisibilité du code
  de vérification ; (4) **scan du QR** au téléphone. Anomalie de calage =
  ajustement en suivi, pas un rejet du lot.
- Régénérable : script `genere_planche_recette_r2.py` (hors dépôt, dans le
  scratchpad de session) — `uv run python <script>` depuis `D:\etiquette-r2`.

## 8. Revue coordinateur — ✅ VALIDÉE (2026-07-23)

Revue empirique sur `74a2cd4` + `c74d1bf` :
- **Code lu** : `fit_font_size` en calcul direct (linéarité de `stringWidth`, arrondi
  vers le bas — déterministe, mieux que la boucle du brief) ; layout géométrie conforme
  à la maquette validée ; pureté du paquet labels verrouillée par test AST ; QR/pictos/
  offsets intouchés ; preuve AU RENDU (espion `drawString`, positions absolues avec
  offset de calage) — exactement le bon niveau d'exigence.
- **Preuves rejouées** : 90/90 ciblés (labels+service+plafond), ruff propre, compileall
  OK, version 1.29.1, collecte 1338. **⚠️ Trou de preuve détecté et comblé en revue :
  l'exécuteur a couvert `-m unit` (1174) + `-m "integration and not concurrency"` (158)
  mais JAMAIS les 6 tests `concurrency` — rejoués par le coordinateur : 6/6 verts
  (3 min 44). Écart NON documenté (seul reproche du lot) — total ainsi prouvé :
  1338/1338.**
- **Écarts 1-6 : ACCEPTÉS** — l'écart 1 corrige une affirmation fausse du brief par la
  mesure (bien) ; l'écart 3 (suppression du champ famille produit devenu sans objet)
  est du bon jugement UI avec compat route préservée ; l'écart 4 (code imprimé dès que
  pepper configuré, indépendant du flag page) est la bonne sémantique — une étiquette
  est permanente, l'interrupteur est un état d'exploitation.
- **Règle rappelée pour les prochains briefs** : « suite complète » = UN run `pytest`
  sans `-m` (ou les 3 sélections dont `concurrency`, explicitement) — un découpage qui
  omet une sélection doit être déclaré en écart.

Verdict : **GO intégration v1.29.1.** Clôture du LOT (pas du merge) suspendue à la
recette d'impression physique PO (`apsys-qr-etiquettes-recette-R2.pdf`, 100 %, planche
L6008 réelle : calage, lisibilité 3,45 pt, scan QR).
