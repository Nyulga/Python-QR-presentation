# Mission — Sync SQL, source unique de la publication publique

> **Décision coordination backend (2026-07-23, ancrages contre-vérifiés sur main)** :
> mission ACCEPTÉE dans la file à priorité SAV, exécutée AVANT SAV S1 (elle touche
> `mirror_sync.py` que le lot SAV S5 retouchera — l'ordre évite les conflits, et le
> principe « Sync SQL = seule autorité du public » doit précéder la page publique RMA).
> **File backend : P0-1 → T1 → SYNC-SQL (cette mission) → SAV S1-S7 → E1-E6.**
> Exécution : **UNE seule livraison exécuteur** couvrant les lots 1-3 (mission petite —
> une branche, un worktree, une revue ; les « lots » ci-dessous = phases de travail).
> **Version : 1.28.0** (fonctionnalité → mineure ; l'ancienne réservation 1.28.0 d'E1
> est caduque, la mission E est décalée après le SAV). SAV S1 prendra 1.29.0.

## Objectif
Faire de l'écran de configuration « Sync SQL / fiche publique » le **reflet fidèle et
la seule autorité** de ce qui est copié dans la base miroir et affiché sur la fiche
publique. Aujourd'hui trois données partent **sans être cochables** : la Référence +
Désignation, le contact SAV du client (email d'un tiers), et les champs produit
réaffichés par la plaque signalétique via son propre sélecteur. On les rend explicites
et on contraint la plaque à la sélection de la sync.

## Niveau de mission
**Niveau 3 — critique** : impact sur des données publiées, exposition d'un email tiers,
modification transversale (miroir + plaque + réglages + aperçu), compatibilité portail
public.

## Périmètre inclus
1. Deux nouveaux réglages cochables dans la config fiche publique, **par défaut activés** :
   - `publish_reference` — publie Référence + Désignation.
   - `publish_sav_contact` — publie l'email/nom du distributeur SAV du client.
2. Plaque signalétique **contrainte à la sync** : une ligne de type `field` (client,
   date fab, statut, réf, désignation…) n'est publiée au miroir que si le champ
   correspondant est coché dans la Sync SQL. Les lignes `text` (mentions fabricant
   libres) et `specs` (contenu de conformité personnalisable) restent libres.
3. Aperçu « voici ce qui sera réellement publié » enrichi pour inclure réf/désignation,
   plaque résolue (contrainte) et mention SAV — afin que l'écran soit vraiment
   représentatif de la sortie.

## Périmètre exclu
- La **fiche produit interne** (`app/web/routes/product.py`) : la plaque y reste
  complète, sans contrainte. La contrainte ne s'applique qu'au **chemin miroir**.
- Le champ `commentaire` (déjà bloqué serveur, flag `sensitive`) : inchangé.
- Les bundles et bons de livraison : hors sujet (leurs listes blanches existent déjà).
- Aucune correction du bug de doublon `reference_nameplate_specs` (sujet séparé).

## État actuel confirmé (lecture du code, main)
- Réglages exposés uniquement : `fields`, `custom_field_ids`, `bundle_fields`,
  `bundle_show_order_number`, `delivery_note_fields`, `delivery_note_custom_field_ids`
  — `app/domain/repositories/app_setting_public_sheet.py`.
- Réf + Désignation **forcées** dans le payload — `app/domain/mirror_sync.py:837-854`
  (bloc `ref_code` / `ref_designation`).
- SAV client **forcé** en méta `_sav_email` / `_sav_title` si le client a un distributeur
  — `app/domain/mirror_sync.py:859-862`. Consommé par `public_mirror.py:538`
  (`_client_sav_base`) pour le bouton SAV ; l'email atterrit dans la base miroir.
- Plaque : gabarit global (`app_settings`) + specs par référence
  (`reference_nameplate_specs`) résolus **par produit** à la synchro —
  `app/domain/mirror_sync.py:865-890`, via
  `NameplateRepository.resolve_sections` (`app/domain/repositories/nameplate.py:178-216`).
  Le gabarit a **son propre sélecteur de champs** `PRODUCT_FIELD_LABELS`
  (`nameplate.py:33-42`, inclut `client`), indépendant de la sync.
- Aperçu actuel `_public_sheet_preview_rows` ne prend que `selected_fields` +
  champs perso — `app/web/routes/public_sheet_preview.py:31` : non représentatif.
- Ancrage synchro : `_sync_public_product_sheets` lit `public_settings`,
  `selected_fields`, `selected_custom_ids` — `mirror_sync.py:716-719`.

## Fichiers, domaines et contrats concernés
- `app/domain/repositories/app_setting_public_sheet.py` — 2 réglages (défauts, getter,
  setter).
- `app/domain/mirror_sync.py` — conditionner réf + SAV ; calculer la liste blanche des
  champs autorisés pour la plaque et la passer à `resolve_sections`.
- `app/domain/repositories/nameplate.py` — `resolve_sections` accepte un paramètre
  `allowed_fields: set[str] | None = None` ; filtre les lignes `field`. **Défaut `None`
  = aucune contrainte** (ne casse pas la fiche interne).
- `app/web/routes/settings.py` — lecture/écriture des 2 cases (GET contexte + POST save).
- `app/templates/settings/public_product_sheet.html` — 2 cases à cocher + aperçu enrichi.
- `app/web/routes/public_sheet_preview.py` — aperçu représentatif (signature + logique).
- Versioning : `pyproject.toml` + `app/__init__.py` + `CHANGELOG.md`.

## Données et environnements concernés
- Base miroir `apsys_qr_mirror` (publication). Base intranet principale (lecture source,
  réglages dans `app_settings`).
- Après déploiement : **aucune re-synchro obligatoire** (défauts ON = sortie identique).
  Une re-synchro n'est nécessaire qu'après que le PO ait **décoché** un item.

## Risques
- **R1 — régression de publication** si un défaut passait à OFF par erreur : des fiches
  publiques perdraient réf/désignation/SAV au prochain sync. Mitigation : défauts ON +
  test de caractérisation « comportement inchangé quand rien n'est décoché ».
- **R2 — clé absente dans le JSON existant** : les installs actuels n'ont pas les
  nouvelles clés. Le getter DOIT retomber sur `True` (défaut) quand la clé manque.
- **R3 — sur-contrainte de la plaque interne** : ne jamais passer `allowed_fields` depuis
  la fiche interne. Vérifier tous les appelants de `resolve_sections`.
- **R4 — email SAV** : donnée d'un tiers. Le décochage doit réellement retirer
  `_sav_email` du payload (pas seulement le masquer à l'affichage).

## Hypothèses
- Un décochage prend effet à la **prochaine synchro** (le miroir est reconstruit en
  DELETE+INSERT complet — pas d'effet rétroactif sans sync). À documenter dans l'UI.
- Aucune migration Alembic nécessaire (réglages en JSON dans `app_settings`, fusionnés
  sur les défauts). À confirmer par l'exécuteur.

## Sauvegarde et restauration
- Pas de changement de schéma. Les réglages vivent dans `app_settings` (couverts par le
  backup de la base principale). Retour arrière : recocher l'item + re-synchroniser.

## Lots

### Lot 1 — Réglages + contrainte serveur (cœur)
- Objectif : rendre réf/SAV cochables et contraindre la plaque, côté domaine.
- Modifications :
  - `app_setting_public_sheet.py` : ajouter `publish_reference` et `publish_sav_contact`
    aux défauts (True), les normaliser en `bool` dans le getter (défaut True si absent),
    les accepter/écrire dans le setter.
  - `mirror_sync.py` : lire les 2 flags depuis `public_settings` ; envelopper le bloc
    réf (`:837-854`) dans `if publish_reference` ; le bloc SAV (`:859-862`) dans
    `if publish_sav_contact` ; construire
    `allowed = set(selected_fields) | ({"reference_code","reference_designation"} if publish_reference else set())`
    et le passer à `resolve_sections`.
  - `nameplate.py` : `resolve_sections(..., allowed_fields=None)` ; pour `kind == "field"`,
    ignorer la ligne si `allowed_fields is not None and key not in allowed_fields`.
- Tests :
  - `publish_reference=False` → payload sans `reference_code` / `reference_designation`.
  - `publish_sav_contact=False` → payload sans `_sav_email` / `_sav_title`.
  - plaque : ligne `field=client` non émise au miroir si `client` non coché ; émise si coché.
  - caractérisation : défauts ON → payload identique à l'existant.
  - fiche interne : `resolve_sections` sans `allowed_fields` inchangée.
- Critère de réussite : suite ciblée miroir + plaque verte ; comportement par défaut identique.
- Retour arrière : revert du lot ; aucune donnée migrée.

### Lot 2 — UI réglages + aperçu représentatif
- Objectif : exposer les 2 cases et rendre l'aperçu fidèle.
- Modifications :
  - `settings.py` : lire les cases au POST, les passer au setter ; injecter les valeurs
    courantes au GET.
  - `public_product_sheet.html` : 2 cases (« Publier Référence + Désignation », « Publier
    le contact SAV du client ») avec libellé d'avertissement « prend effet à la prochaine
    synchronisation » ; note près de la plaque « limitée aux champs cochés ci-dessus ».
  - `public_sheet_preview.py` : étendre `_public_sheet_preview_rows` pour inclure
    réf/désignation (si `publish_reference`), les lignes de plaque résolues (contrainte),
    et une mention SAV (si `publish_sav_contact`).
- Tests : rendu de la page (routes settings) ; aperçu contient/masque les items selon les
  cases.
- Critère de réussite : l'aperçu affiche exactement ce que le Lot 1 publierait.
- Retour arrière : revert du lot.

### Lot 3 — Versioning + doc
- Bump `pyproject.toml` + `app/__init__.py` + entrée `CHANGELOG.md` (mineure ;
  coordonner le numéro avec le PO — E1 vise 1.28.0).
- Note d'exploitation : « décocher un item ne masque la donnée qu'après la prochaine
  synchro miroir ».

## Compatibilité
- **Données existantes** : inchangées — défauts ON, clés absentes → True.
- **API mobile** : aucun impact (le miroir sert le web public ; le mobile passe par l'API
  interne). La contrainte plaque ne touche que le chemin miroir.
- **Mobile** : nil.
- **Portail public** : fiches inchangées tant que le PO ne décoche rien.

## Critère de fin global
- Les 3 données (réf/désignation, SAV, champs de plaque) sont pilotées depuis l'écran
  Sync SQL ; l'aperçu reflète la sortie réelle ; défauts ON = zéro changement visible au
  déploiement ; suite de tests ciblée + caractérisation vertes ; version bumpée.
