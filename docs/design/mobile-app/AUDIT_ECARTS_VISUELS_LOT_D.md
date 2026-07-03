# Audit des écarts visuels APK vs maquette — Lot D

Mission `MISSION_PROD_APK_SOLID_CODEX_CLAUDE.md` §6 Lot D.
Responsable : Claude (audit + priorités). Application : Codex (`mobile-android/`).

**Référence maquette** : `docs/design/mobile-app/Scanner - maquette cliquable (standalone).html`
(prototype interactif rendu à 375×812, viewport mobile), recoupé avec les captures
`reference-scan-atelier-home.png` et `reference-scan-atelier-picker.png` fournies.

**Méthode et limite** : je n'ai pas d'accès à un appareil/émulateur Android pour capturer
l'APK réellement installée. L'audit compare donc :
1. la maquette **rendue en direct** dans un navigateur (styles calculés mesurés :
   couleurs, rayons, tailles, espacements réels — pas une lecture approximative) ;
2. le **code source Android** (`res/drawable/*.xml`, `res/values/colors.xml`, et la
   construction programmatique de l'UI dans `MainActivity.kt`, qui ne passe pas par
   des layouts XML classiques mais construit les vues en Kotlin).

C'est un diff de valeurs de conception (couleurs, rayons, dégradés, dimensions), fiable
et actionnable, mais **pas** un diff pixel-à-pixel de rendu réel sur téléphone. Une
vérification visuelle sur device reste recommandée après application des correctifs.

**Écrans couverts** : Accueil atelier, Sélection du mode de scan. L'écran « Scanner
lot » (viseur QR) a été ouvert mais son overlay caméra n'a pas pu être comparé finement
(pas de rendu caméra dans le navigateur) — non audité dans cette passe.

---

## ✅ Ce qui est déjà bien aligné (rien à faire)

- **Palette globale** (`colors.xml`) : correspondance exacte confirmée par mesure —
  `#061B34` (navy), `#C59A4A` (or), `#FFFFFF`, `#E0D6C4` (ligne), `#071B3B` (texte).
  Le commentaire du fichier (« alignée sur les tokens canoniques du web ») est vérifié vrai.
- **Écran « Choisir le mode »** (Scan production / Scan logistique) : cartes à
  `18dp` de rayon + bordure `1dp apsys_line` (`atelier_mode_card_background.xml`),
  badges pastel `#F0E1BA` (tan) / `#DFF3E8` (mint) proches des teintes mesurées sur
  la maquette (`#F2E8CF` / `#DBEFE2`). **Ce patron est la référence à répliquer**
  pour harmoniser le reste de l'app (cf §2 ci-dessous).

---

## ⚠️ Écarts identifiés, par priorité

### P0 — Bandeau d'en-tête Accueil : dégradé au lieu d'un bleu uni

- **Maquette** : bloc plein `#061B34` (navy unique, flat).
- **Android** (`atelier_home_header_background.xml`) : dégradé 3 tons
  `#08213D → #0E3D70 → #0B4C84`, sensiblement plus clair et plus saturé que le navy
  de marque.
- **Impact** : dilue l'identité visuelle « navy profond INNLED » sur l'écran le plus
  vu de l'app (accueil). Écart visible même en capture rapide, pas un détail.
- **Fichier** : `mobile-android/app/src/main/res/drawable/atelier_home_header_background.xml`
- **Correctif suggéré** : `<solid android:color="@color/apsys_blue" />` (supprimer le `<gradient>`).

### P0 — Cartes KPI d'accueil : pas de badge icône coloré par statut

- **Maquette** : chaque carte (Non affectés / En stock / Contrôles OK / QC à traiter)
  a un badge icône `38×38`, rayon `11px`, teinté par statut (`#F2E8CF` tan,
  `#DBEFE2` mint ×2, `#F6E1DB` rouge doux) au-dessus du chiffre. Le **chiffre**
  reste en texte navy uniforme (`#071B3B`) quel que soit le statut — c'est le badge
  qui porte la couleur sémantique, pas le chiffre.
- **Android** (`homeStatCell()`, `MainActivity.kt:2462-2481`) : **aucun badge/icône**,
  et c'est le **chiffre lui-même** qui est coloré par statut
  (`item.colorRes` : orange / vert / vert / rouge). Deux logiques de codage couleur
  différentes pour la même information.
- **Écart secondaire sur la même carte** (`atelier_home_stat_card.xml`) : rayon
  `14dp` (maquette `18px`) et **aucune bordure** (maquette : `1px solid #E0D6C4`,
  déjà présente sur `atelier_mode_card_background.xml` — cf le patron de référence ✅).
- **Fichiers** : `MainActivity.kt` (fonction `homeStatCell`, lignes ~2462-2481) +
  `drawable/atelier_home_stat_card.xml`.
- **Correctif suggéré** : aligner `atelier_home_stat_card.xml` sur
  `atelier_card_background.xml` (rayon 18dp + stroke `apsys_line`, patron déjà
  utilisé et validé sur l'écran du mode picker) ; ajouter un badge icône 38×38 par
  carte avec un `drawable` de fond pastel par statut (4 nouveaux petits drawables,
  sur le modèle de `atelier_mode_icon_production.xml` / `atelier_mode_icon_logistics.xml`
  qui existent déjà et suivent déjà ce patron) ; garder le chiffre en `apsys_text`
  uniforme et déplacer la couleur sémantique sur le badge.

### P1 — CTA « Scanner un QR » : dégradé au lieu d'un or uni

- **Maquette** : bloc plein `#C59A4A` (or de marque, flat), rayon `18px`.
- **Android** (`atelier_home_scan_background.xml`) : dégradé
  `#F1D471 → #D4A941`, rayon `16dp`.
- **Impact** : moindre que le bandeau d'en-tête (le dégradé reste dans la même
  famille de teintes), mais crée un effet « brillant » absent de la maquette.
- **Fichier** : `mobile-android/app/src/main/res/drawable/atelier_home_scan_background.xml`
- **Correctif suggéré** : `<solid android:color="@color/apsys_orange" />`, rayon
  `18dp`. À confirmer avec le PO si l'effet dégradé est en fait un choix assumé
  (auquel cas ne rien changer) — sinon aligner sur le flat de la maquette.

### P2 — Incohérence de rayon entre écrans (mineur, cohérence interne)

- `atelier_card_background.xml` (cartes génériques) et `atelier_home_stat_card.xml`
  utilisent `14dp`, alors que `atelier_mode_card_background.xml` utilise déjà
  `18dp` + bordure. La maquette utilise `18px` partout. Deux patrons de carte
  coexistent dans la même app selon l'écran/l'ancienneté du code.
- **Correctif suggéré** : uniformiser progressivement vers le patron `18dp` +
  bordure `apsys_line` (déjà en place sur le mode picker) à chaque écran retouché,
  sans lot de refactor dédié — pas bloquant pour la RC.

---

## Aucun risque fonctionnel

Ces écarts sont **purement visuels** (couleurs de fond, rayons, présence d'un
badge). Aucun ne masque une erreur métier, ne modifie un texte d'avertissement, ni
ne touche un contrat API — conforme à la règle Lot D (« aucun changement visuel ne
doit casser les workflows ou masquer une erreur métier »). Application laissée à
l'appréciation de Codex, y compris sur le calendrier (peut attendre après la RC si
jugé non prioritaire face aux Lots B/E).
