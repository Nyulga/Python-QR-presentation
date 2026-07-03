# Specs visuelles APK — Lot C18 (suite du Lot D)

Mission `MISSION_PROD_APK_SOLID_CODEX_CLAUDE.md` §9 Lot C18.
Responsable : Claude (specs + priorités). Application : Codex (`mobile-android/`).

**Référence** : `docs/design/mobile-app/Scanner - maquette cliquable (standalone).html`
(prototype 375×812), recoupée avec le code source Android (`res/drawable/*.xml`,
`res/values/colors.xml`, UI programmatique dans `MainActivity.kt`).

**Méthode et limite (identiques au Lot D)** : je mesure les **valeurs de conception**
de la maquette (couleurs, rayons, rôles) et je les confronte au code Android. Je **n'ai
pas** d'appareil/émulateur : ce n'est **pas** un diff pixel réel sur téléphone. Une
vérification sur device reste recommandée après application. Le viseur caméra
(overlay QR) n'est pas spécifiable ici (pas de rendu caméra hors device) — **non couvert**.

**Écrans/éléments couverts par cette passe** : chrome de navigation (tabbar 5 onglets),
tokens de design consolidés, et patrons applicables aux écrans Logistique / Bundle /
Stock. (Accueil + Picker = déjà traités au Lot D et appliqués en APK 0.9.46.)

---

## 1. Design tokens consolidés (mesurés sur la maquette)

Table de référence unique à réutiliser sur **tous** les écrans restants, pour arrêter la
coexistence de deux patrons de carte relevée au Lot D (§P2).

### Couleurs (par fréquence et rôle mesurés)

| Hex | Rôle probable | Correspondance `colors.xml` |
|---|---|---|
| `#C59A4A` | Or de marque / accent / **onglet actif** | `apsys_orange` (✅ déjà aligné, Lot D) |
| `#061B34` | Navy profond / en-têtes | `apsys_blue` (✅) |
| `#071B3B` | Texte principal | `apsys_text` (✅) |
| `#E0D6C4` | Lignes / bordures / séparateurs | `apsys_line` (✅) |
| `#6B7787` | Texte secondaire / **onglet inactif** | à vérifier (gris-bleu sourd) |
| `#19A05F` | Vert « conforme / succès » | à vérifier |
| `#DBEFE2` | Pastille **succès** (mint) | `atelier_mode_icon_logistics` (mint) |
| `#F2E8CF` | Pastille **neutre** (tan) | `atelier_mode_icon_production` (tan) |
| `#F6E1DB` | Pastille **alerte** (rouge doux) | drawable à créer |
| `#DCE6F0` | Pastille **info** (bleu clair) | drawable à créer |
| `#E1BE70` | Or clair (dégradés/accents secondaires) | — |

> Les 4 teintes pastel (mint / tan / rouge doux / bleu) forment le **code sémantique de
> statut** de l'app : succès / neutre / alerte / info. C'est le même système que les
> badges KPI d'accueil (Lot D) — à réemployer partout où un statut est affiché
> (logistique, bundle, stock), au lieu de recolorer le texte.

### Rayons

Échelle mesurée : dominante **`18px`** (cartes principales) et **`11px`** (badges/pastilles
38×38), avec `16px`/`10px` en secondaire. **Cible : carte = `18dp`, badge = `11dp`** — c'est
le patron `atelier_mode_card_background.xml` déjà validé au Lot D. Converger tout dessus.

---

## 2. P1 — Tabbar 5 onglets (chrome global, non spécifié à ce jour)

La maquette porte une **barre d'onglets basse à 5 entrées** (marqueur `<!-- TABBAR 5 onglets -->`)
visible sur tous les écrans. Libellés relevés dans la maquette : **Accueil · Scanner ·
Produits · Stock · (5ᵉ onglet)**.

### Écart de nommage à arbitrer (PO)
Le code APK (`MainActivity.kt`) référence un jeu d'onglets **différent** : on y trouve
`Scanner`, `Produits`, `Stock`, **`Logistique`**. La maquette a `Accueil` (pas vu côté
onglets APK) et ne montre pas explicitement `Logistique` comme onglet.
- **P1 — à trancher par le PO** : quel est le jeu d'onglets **canonique** ? (Accueil /
  Scanner / Produits / Stock / Logistique = 5 ? ou autre ordre ?). Tant que ce n'est pas
  figé, ne pas renommer les onglets APK.

### Valeurs cibles (mesurées / inférées, à confirmer device)
- **Onglet actif** : icône + libellé en **or `#C59A4A`** (`apsys_orange`).
- **Onglet inactif** : **gris-bleu `#6B7787`**.
- **Fond de barre** : blanc/crème (`#FFFFFF` ou `#F6F3EC`), **bordure haute `1px #E0D6C4`**
  (`apsys_line`).
- **Rayon** : barre à angles droits (pas de rayon) ; pastille d'onglet actif éventuelle en `11dp`.
- **Hauteur** : standard `56–64dp` (à confirmer sur device).

> ⚠️ Purement visuel : **ne pas** modifier la navigation/les destinations, seulement
> l'apparence (couleur actif/inactif, bordure, fond). Le nommage attend l'arbitrage PO.

---

## 3. Écrans Logistique / Bundle / Stock — patrons applicables

La maquette détaille surtout le flux **scan → logistique → bundle → stock**. Faute de
device, je ne fige pas la structure pixel de chaque écran, mais les **patrons cibles**
(mesurés) à appliquer pour l'homogénéité :

- **Cartes de produit/lot** : rayon `18dp` + bordure `1px apsys_line` (patron mode picker
  validé Lot D). Pas de deuxième patron `14dp` sans bordure.
- **Statuts affichés** (ex. « en Stock », « Expédié », champ manquant sur un produit du
  lot) : utiliser les **pastilles pastel sémantiques** (§1) — mint = OK/expédié, tan =
  neutre, rouge doux = champ manquant/bloquant, bleu = info — plutôt que de recolorer le
  texte. Cohérent avec les KPI d'accueil.
- **Boutons d'action** (Créer le bundle, Expédier, Mettre en stock) : or plein
  `#C59A4A`, rayon `18dp`, flat (pas de dégradé — cf Lot D P1 sur le CTA d'accueil).
- **Messages d'erreur** (ex. piège Lot A : `bundle/create`/`ship` renvoient HTTP 200 +
  `status:error`, ou champ logistique obligatoire manquant) : bandeau **rouge doux
  `#F6E1DB`** avec texte lisible, jamais masqué — l'erreur métier doit rester visible
  (règle Lot D : aucun visuel ne masque une erreur métier).

---

## 4. Priorités

| Prio | Item | Nature |
|---|---|---|
| **P1** | Tabbar : couleur actif/inactif + bordure haute + fond | visuel, global (vu partout) |
| **P1** | Tabbar : **nommage des 5 onglets** | à arbitrer PO avant tout renommage |
| **P2** | Convergence cartes logistique/bundle/stock vers `18dp` + bordure | cohérence interne |
| **P2** | Pastilles pastel sémantiques sur les statuts logistique/bundle/stock | cohérence avec KPI accueil |
| **P3** | Boutons d'action en or plein flat `18dp` | cohérence avec CTA accueil (Lot D) |

Aucun de ces items n'est bloquant pour la RC (cohérents avec Lot D : purement cosmétique,
zéro impact workflow/contrat). Application et calendrier laissés à Codex.

---

## 5. Non couvert / à faire plus tard
- **Viseur caméra (overlay QR)** : nécessite un rendu device — hors de portée en session IA.
- **Écrans Contrôle qualité / Fin de fabrication** : **peu/pas maquettés** dans le
  prototype fourni (le HTML se concentre sur scan/logistique/bundle/stock). Si le PO veut
  des specs QC/fab, il faut d'abord une maquette de ces écrans. À défaut, appliquer les
  tokens du §1 par cohérence.
- **Vérification pixel sur device** : recommandée après application (comme Lot D).
