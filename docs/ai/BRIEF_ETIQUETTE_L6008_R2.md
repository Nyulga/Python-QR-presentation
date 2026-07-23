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

_(à remplir)_
