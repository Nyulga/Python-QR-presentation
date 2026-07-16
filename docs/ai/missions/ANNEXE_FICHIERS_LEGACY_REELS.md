# ANNEXE — Structure RÉELLE des fichiers Legacy du PO (inspectés le 2026-07-16)

> Source de vérité pour les Lots 4B/4C (import + consultation Legacy) et leurs
> fixtures de test. Trois fichiers inspectés par le coordinateur avec openpyxl
> (`read_only`, `data_only`) — chemins PO : `F:\numero de serie innled\`.

## Les 3 fichiers

| Fichier | Format | Feuilles | Particularités |
|---|---|---|---|
| `Numéro de séries INNLED Produits actuels V2 240626.xlsm` | **.xlsm** (macros) | ~40 : une par modèle (`TP458B`, `TP470N & TP472N`, …) + utilitaires (`INDEX`, `Listes`, `Ttes ref`) | Entêtes en **ligne 2** (ligne 1 vide) ; 3 feuilles avec ~1 036 700 « lignes » fantômes (plage utilisée Excel gonflée — vraies données ≪ ça) |
| `Numeéro de séries Muza.xlsx` | .xlsx | 7 : une par modèle (`MZ200B`, …) | Entêtes en **ligne 1**, avec **retours à la ligne** dans les noms (`Serial\nNumber`, `N° de\n commande`) ; colonnes variables selon la feuille (versions PCB différentes) |
| `Numéro de séries INNLED EVE.xlsm` | **.xlsm** | 3 : `EVE`, `PLATEAU`, `Liste` | `EVE` porte **plusieurs n° de série par ligne** (`SN/Base` + `SN/Cell1..3`) — le principal est `SN/Base` |

## Entêtes réellement rencontrées (après variation par feuille)

`Serial Number` / `SN/Base` / `SN/Plate` (n° de série principal) ·
`Sauvegarde ordre de tri` · `Référence` · `Désignation` · `Client`
(valeurs : `STOCK`, `KAISER`, `DISTRIXS`, `ENTEDI`, `LE MANS`, …) ·
`Destination` · `N° de commande` · `Date commande` · `Date cmd prête` ·
`Date expédition` · `Couleur / RAL / finition` · `Version PCB …` (variables) ·
`SN/Cell1..3` (EVE) · `Lien` (feuilles index).

## Conséquences NORMATIVES pour le Lot 4B (amendements au brief)

1. **Formats acceptés : `.xlsx` ET `.xlsm`** (openpyxl lit les deux ; macros
   ignorées — `read_only=True, data_only=True`, jamais d'exécution de contenu).
2. **Import multi-feuilles en 2 temps** : upload → écran d'analyse listant chaque
   feuille (entêtes détectées + nb de lignes réelles) avec **case à cocher par
   feuille** (le PO exclut `INDEX`/`Listes`/`Ttes ref`…) → validation. Pré-cocher
   les feuilles où une colonne n° de série est détectée.
3. **Détection de la ligne d'entêtes — RÈGLE CORRIGÉE (test à blanc du
   2026-07-16 sur les fichiers réels)** : « première ligne non vide » NE SUFFIT
   PAS — dans `TP470N & TP472N` et `TP470B & TP472B`, la ligne 1 contient des
   cellules parasites `'T4'` en colonnes 18-22 (invisible à l'écran) → prise pour
   entêtes → **~10 300 produits perdus**. Règle normative : parmi les ~10
   premières lignes non vides, la ligne d'entêtes est **celle qui a le plus de
   cellules non vides** (à égalité : la première). Vérification d'acceptation :
   les 4 feuilles TP470*/TP472* doivent ressortir avec `Serial Number` détecté
   (~10 300 lignes au total).
4. **Normalisation des entêtes** : aplatir retours à la ligne et espaces multiples
   AVANT la normalisation actuelle (`Serial\nNumber` → `serial_number`).
5. **Colonne n° de série principale** : détection par alias sur entête normalisée
   (`serial_number`, `serial`, `sn`, `sn/base`, `sn/plate`, `numero_de_serie`, …) =
   colonne indexée `serial` ; les n° secondaires (`SN/Cell1..3`) restent dans
   `data` JSON. Le mapping détecté est AFFICHÉ à l'écran d'analyse.
6. **Lignes fantômes** : arrêt de lecture d'une feuille après N lignes vides
   consécutives (reco : 100) + plafond dur configurable de lignes par feuille —
   sinon les 3 feuilles à 1M de « lignes » explosent l'import.
7. **`legacy_rows.sheet`** (nom de la feuille d'origine) : colonne extraite et
   **indexée** ; entêtes stockées **par feuille** (`legacy_imports.headers` =
   JSON `{feuille: [entêtes]}`) — les colonnes varient par feuille, la consultation
   (4C) reconstruit ses colonnes dynamiques par feuille.
8. **Limite de taille dédiée** aux uploads Legacy (configurable, reco défaut
   30 Mo) — `csv_max_bytes` est calibré pour de petits CSV, pas pour un classeur
   de 40 feuilles.

## Conséquences pour le Lot 4C

- Filtres de consultation : jeu de données ET feuille (= modèle produit) ;
  colonnes dynamiques par feuille.
- La recherche par n° de série interroge la colonne `serial` indexée (normalisée).

## Résultat du test à blanc (2026-07-16, code 4B en cours sur les 3 fichiers réels)

- ✅ `.xlsm` lus, 50 feuilles énumérées, entêtes ligne 2 trouvées (hors bug TP470*),
  `SN/Base`/`SN/Plate`/`Serial Number` détectés, client/réf/désignation mappés,
  feuilles utilitaires `Listes`/`Ttes ref`/`Liste` non pré-cochées.
- ✅ Lignes fantômes domptées : ` TP458N & TP458NLR` = 6 562 lignes réelles (au lieu
  de 1 036 729) ; `MZ200B` = 83 lignes exactes (2 729 brutes) ; analyse du classeur
  INNLED 7,1 Mo en ~46 s (acceptable pour un import superadmin, à surveiller).
- ❌ Bug entêtes TP470*/TP472* (voir règle corrigée au point 3) — à corriger avant
  livraison du lot.
- ℹ️ Feuilles `MZ200W/201W/202W` réellement vides (0 ligne = correct) — reco UX :
  ne pas pré-cocher une feuille à 0 ligne. Feuille `INDEX` pré-cochée (colonne
  `SN` légitime au sens de l'alias) : à décocher MANUELLEMENT par le PO à l'import
  (52 lignes d'index, pas des produits).
- 📏 Volumétrie réelle totale attendue : **~37 500 lignes** (27 100 détectées
  + ~10 300 TP470*/TP472* après correctif) — calibre les tests de charge C6.

## Garantie « ZÉRO PERTE » (principe directeur PO, 2026-07-16 — NORMATIF)

**Aucune information présente dans le fichier Excel ne doit être perdue à
l'import.** Les deux informations les plus importantes : le **nom de la feuille**
(= catégorie/modèle produit) et le **contenu des cellules**. Traduction en règles :

1. **Colonnes sans entête mais avec des données** : entête synthétique
   (`colonne_18`, …) au lieu d'être ignorées — le code actuel les ignore
   (`_read_headers` : « colonnes sans entête ignorées ») → À CORRIGER.
   État empirique 2026-07-16 : 0 donnée hors colonnes nommées sur les 10 feuilles
   réelles testées (TP470* compris : 62 colonnes nommées en ligne 2) — la règle
   est une assurance pour les fichiers FUTURS, pas un correctif de données.
2. **Toute coupure de lecture est VISIBLE** : si l'arrêt anti-lignes-fantômes
   (`empty_row_run`) ou le plafond (`max_rows`) interrompt une feuille, l'écran
   d'analyse affiche un avertissement explicite (« feuille coupée à la ligne N ») —
   jamais de troncature silencieuse. Le PO compare les comptes par feuille avec
   Excel AVANT de valider.
3. **Nom de feuille conservé par ligne** (`legacy_rows.sheet`, déjà acté) et
   affiché en consultation — c'est la « catégorie ».
4. **`data` JSON = toutes les cellules de la ligne**, y compris les colonnes non
   mappées aux alias (serial/référence/désignation/client ne sont que des INDEX,
   jamais un filtre).
5. **Seule exception documentée** : les lignes AU-DESSUS de la ligne d'entêtes
   (décor, ex. cellules `T4` de TP470*) — visibles à l'analyse via le n° de la
   ligne d'entêtes retenue.
6. **Test d'acceptation « fidélité »** (4B et re-vérifié C6) : sur chaque type de
   feuille réelle, une ligne échantillon reconstruite depuis `data` JSON doit être
   **cellule à cellule identique** au fichier Excel.

## Conséquences pour les tests (4B/4C/C6)

Fixtures reproduisant la réalité : `.xlsm`, entêtes ligne 2, entêtes avec `\n`,
feuille à lignes fantômes (plage gonflée), feuilles hétérogènes, multi-SN par
ligne, feuilles utilitaires sans n° de série.

## Note Mission E (backlog)

La colonne `Client` réelle (noms libres : `KAISER `, avec espace final !) confirme
la reco de rattachement par **table de mappage entreprise ↔ noms de client legacy**
(avec normalisation espaces/casse). `STOCK` = non rattachable (interne).
