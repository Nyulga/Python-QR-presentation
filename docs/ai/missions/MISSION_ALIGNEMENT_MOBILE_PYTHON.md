# MISSION — Alignement complet de l'app mobile sur l'app Python (Kotlin ⇄ FastAPI)

> **Fiche autonome.** Tu es l'instance « alignement mobile ». Tout ce dont tu as besoin
> est ici + dans le dépôt (`SKILL.md` racine = référence de développement, à lire en entier).
> Tu es MAÎTRE des choix internes (noms de classes, ordre des lots fins) tant que les
> **invariants** et les **principes SOLID** ci-dessous sont respectés.

---

## 1. Contexte & problème constaté (2026-07-10)

Monorepo `D:\New project` (GitHub `origin`) : app Python FastAPI « APSYS QR intranet »
(`app/`) + app mobile Android Kotlin (`mobile-android/`). Release courante **1.0.0**
(mobile `versionName 1.0.0` / `versionCode 100`, branche `release-1.0.0` = `main`).

**Symptôme rapporté par le PO** (écran mobile « Affecte les numéros non définis avant de
lancer le contrôle qualité ») :
- pas de sélecteur de **référence**, pas de **Réf + désignation** en clair pour le
  sous-ensemble choisi ;
- la **famille produit** est encore un champ manuel, alors que le **web** la **dérive
  du sous-ensemble** (choisir « Tête T4 » ⇒ famille auto) ;
- en QC, on peut valider des étapes **génériques qui ne correspondent pas à la référence**,
  car le produit affecté en lot n'a **jamais de référence**.

**Diagnostic (vérifié dans le code buildé de la release 1.0.0) :** la campagne « références »
(M20) n'a été portée qu'à **l'éditeur d'UN produit** (`ui/ProductEditorRenderer.kt`), **pas**
au **flux de lot avant QC**. Preuves :

| Preuve | Fichier / constat |
|---|---|
| L'écran de lot n'a **aucun** sélecteur de référence | `ui/BatchAssignmentScreenRenderer.kt` : champs « Produit »(famille) + « Sous-ensemble » seulement ; le mot `reference` n'y apparaît pas |
| Le payload de lot n'a **pas** de référence | `ApsysApi.kt` → `data class SaveScanItem` : `serial, produit, sous_ensemble_id, statut, date_fab, ordre_fabrication, custom_fields` — **pas de `reference_id`** |
| Le save de lot ne transmet rien | `MainActivity.saveBatchAssignments` construit des `SaveScanItem` sans référence |
| Le back du save de lot ignore la référence | `app/domain/services/product_import_service.py::save_scan_item` lit `sous_ensemble_id`/`produit` mais **pas `reference_id`** (alors que `/mobile/product/save` le lit déjà) |

**Le serveur, lui, est prêt** : `MobileDashboardResponse` renvoie déjà `references` +
`reference_tree` ; `/mobile/product/save` sait persister une `reference_id`. Donc rien
n'est « codé en dur » côté serveur : **c'est le mobile (et une petite partie du back du
save de lot) qui ne branchent pas la référence sur ce flux.**

**Audit d'endpoints déjà réalisé (2026-07-10)** : **32 routes `/api/mobile/*` sur 33
parfaitement alignées** (méthode + chemin), **aucun décalage de verbe HTTP**. Deux
reliquats bénins : `POST /mobile/bundle/create` = **méthode cliente morte** (`createBundle`
+ DTOs jamais appelés depuis v2.53.0, aucune route back) ; `POST /mobile/csv/import` =
route back **non câblée** côté mobile.

---

## 2. Principe directeur (le cœur de la mission)

> **L'app mobile est un CLIENT du serveur.** Elle **consomme** le référentiel, les règles
> QC, les champs, les libellés et la config renvoyés par l'API. Elle ne code **aucune
> logique métier en dur** : tout ce que le web **affiche ou décide à partir des données
> serveur**, le mobile doit le **refléter à l'identique**. Là où le web est en **lecture
> seule** (référence, procédure QC), le mobile reste en lecture seule.

Corollaire de test : si le serveur ajoute/retire une référence, une règle QC, un libellé,
un champ — le mobile doit suivre **sans recompilation**.

---

## 3. Mission en une phrase

Aligner **intégralement** les flux de l'app mobile sur la logique de l'app Python — en
consommant les données du serveur (jamais de dur) — dans le respect **strict de SOLID**.

---

## 4. Zone & interdits

- **Zone principale : `mobile-android/**`.** Toute évolution back nécessaire =
  **demande d'intégration séparée** (`docs/ai/DEMANDE_INTEGRATION_ALIGNEMENT_*.md`) que
  l'instance back/Alembic vérifie et committe — **tu ne committes pas le back toi-même**.
- **Sécurité (impératif)** : ne créer **aucun** fichier contenant IP/chemin NAS, domaine
  réel, mot de passe, token, keystore, `local.properties`, APK ou artefacts `build/`.
  L'URL serveur vient d'une propriété Gradle `-P…` au build, jamais versionnée.
- **iso-fonctionnel** là où c'est de l'alignement de contrat ; ailleurs, le comportement
  **cible = celui du web**.
- Checkout partagé entre sessions IA → **jamais de `git switch`** dans un tronc partagé ;
  travaille dans un **worktree dédié** (`git worktree add`).

---

## 5. Contraintes SOLID (exigées par le PO — à respecter et à justifier dans le STATUS)

Poursuivre **le pattern existant post-M1**, pas en inventer un autre :

- **SRP (responsabilité unique)** : un écran = **un renderer de présentation pur**
  (`NativeUiHost` + callbacks, aucun réseau/état) ; la logique de payload = **un builder
  pur** sans dépendance Android, **testé en JVM** ; le réseau = `ApsysApi` (contrat) ;
  l'orchestration (réseau + état de session + navigation) = `MainActivity`/contrôleur mince.
- **OCP (ouvert/fermé)** : étendre par **nouveaux collaborateurs et champs à valeur par
  défaut** (DTO en `nullable = null` → rétrocompatible avec un serveur plus ancien),
  pas par réécriture invasive des flux existants.
- **LSP** : les renderers ne dépendent que de l'abstraction `NativeUiHost`, jamais de
  l'implémentation concrète `MainActivity`.
- **ISP (ségrégation d'interface)** : chaque renderer/collaborateur ne reçoit **que** ce
  qu'il lui faut (callbacks fins), pas un accès large à l'`Activity`.
- **DIP (inversion de dépendance)** : la présentation dépend de l'abstraction ; les builders
  et la logique de mise en forme n'ont **aucune** dépendance Android (donc testables JVM).
- **Filet de tests JVM purs** pour toute nouvelle logique (modèle `PackagingPhotoScalingTest`).
- **DRY** : factoriser le **sélecteur de référence** (aujourd'hui dans l'éditeur unitaire)
  en un composant réutilisé par l'écran de lot — cf. Lot 1.

---

## 6. Lots

### Lot 0 — Audit d'alignement complet (livrable : matrice des écarts)
- Reprendre l'audit d'endpoints (fait : 32/33) et le **compléter au niveau des DTO/champs**
  et de la **logique d'affichage**, **flux par flux** : login/session, `scan/check`,
  affectation (lot **et** unitaire), fin de fabrication, logistique/expédition, QC,
  photos, séries, users, champs spécifiques, libellés/personnalisation.
- Pour chaque flux : *le mobile consomme-t-il les mêmes données et applique-t-il la même
  logique que le web ?* Colonnes : **Aligné / Écart / Action / (mobile seul | + back)**.
- Produire `docs/ai/missions/STATUS_ALIGNEMENT_MOBILE.md` avec cette matrice.

### Lot 1 — Affectation par référence dans le flux de lot (écart bloquant)
**Mobile :**
- `ui/BatchAssignmentScreenRenderer.kt` : après le sous-ensemble, ajouter un sélecteur
  **« Référence »** alimenté par `reference_tree[sous_ensemble_id]`, avec **code +
  désignation en clair** (lecture seule, l'opérateur ne crée jamais de référence). Se
  rabattre proprement (liste vide) si le serveur n'en renvoie pas.
- **Dériver la famille du sous-ensemble** (aligner sur le web : plus de champ famille
  exigé manuellement ; l'auto-dérivation existe déjà dans « Appliquer à toute la liste »,
  la généraliser à chaque carte).
- `ApsysApi.SaveScanItem` : `+ @SerializedName("reference_id") val referenceId: Int? = null`
  (défaut null → rétrocompat, OCP).
- `MainActivity.saveBatchAssignments` : collecter la référence par carte **et** par lot,
  transmettre `reference_id`.
- **Factoriser** la cascade référence (commune à l'éditeur unitaire et au lot) en un
  composant réutilisable (SRP/DRY).

**Back (demande d'intégration) :**
- `save_scan_item` (`app/domain/services/product_import_service.py`) +
  `enregistrer_scans_mobiles` : **lire et persister `reference_id` par item**, exactement
  comme `/mobile/product/save`.
- Confirmer que le contexte d'affectation (`/mobile/dashboard`) renvoie bien `reference_tree`.

### Lot 2 — QC pleinement aligné (info-bulles + PDF + règles par référence)
- **Info-bulles `help_text`** à côté de chaque contrôle : **DÉJÀ livré** (v0.9.63,
  `ui/QualityScreenRenderer.kt`). Action = **vérifier l'affichage réel** ; il n'apparaît
  que si le serveur fournit `help_text` (sinon rien) → **c'est une config serveur**, à
  documenter, pas un manque de l'app.
- **PDF de procédure** (bouton « Procedure ») : **DÉJÀ livré** (v0.9.63,
  `MainActivity.openQualityProcedure` + endpoint streaming). Action = **vérifier
  l'ouverture** et le message clair si non configuré / pas de viewer.
- **Règles QC par RÉFÉRENCE** : une fois le Lot 1 en place (le produit porte une réf),
  **vérifier que `/mobile/quality` renvoie les règles résolues de la référence** (pas des
  étapes génériques). Si le serveur ne résout pas par réf pour le canal mobile → demande
  d'intégration. **Garde-fou : ne jamais présenter d'étape QC qui ne s'applique pas à la
  référence du produit.**

### Lot 3 — Photos d'emballage / logistique (déjà #9 v0.9.64 → vérifier + compléter)
- Écran « Photos d'emballage » après création du bon de livraison (capture + galerie +
  upload multipart + compteur) : **DÉJÀ livré**. Action = **vérifier en conditions réelles**.
- **Complément d'alignement** : si le web permet de consulter/ajouter des photos sur la
  **fiche d'un BL existant** (pas seulement juste après l'expédition), offrir le même accès
  côté mobile. À trancher au Lot 0 selon la fiche BL web.

### Lot 4 — Balayage des autres flux (« etc »)
- **Champs spécifiques** (global / sous-ensemble / référence / lot) : parité d'affichage
  **et** d'enregistrement à chaque étape (fin de fab, logistique, QC).
- **Libellés & personnalisation globaux** : le mobile doit utiliser **les libellés du
  serveur**, aucun texte métier en dur.
- **Statuts** (cycle de vie), **facturation** (n° commande), **SAV distributeur**,
  **plaque CE** : vérifier ce qui concerne le canal mobile.
- **Nettoyage code mort** : retirer `createBundle` + `BundleCreateRequest`/
  `BundleCreateResponse` ; **décider** du sort de `/mobile/csv/import` (câbler ou acter
  qu'il est hors mobile).

---

## 7. Invariants (non négociables)

- **Un build APK vert par lot** : `:app:compileIntranetReleaseKotlin` +
  `:app:assembleUltraDebug` + `:app:testUltraDebugUnitTest`
  (`-Pkotlin.compiler.execution.strategy=in-process`). **Le PO builds et colle la sortie**
  (Gradle ne s'exécute pas dans la session IA — blocage loopback).
- **KDoc français** partout ; **tests JVM purs** pour toute nouvelle logique.
- Contrats `/api/mobile/*` **inchangés** sauf **demande d'intégration** explicite (le back
  reste MAÎTRE de son schéma / Alembic).
- Aucune régression des flux existants (scan, fin de fab, expédition, QC, séries, users).

---

## 8. Démarrage & livrables

1. Worktree dédié : `git worktree add D:/missions/alignement-mobile -b feat/alignement-mobile-python origin/main`.
2. Copier `local.properties` (SDK) depuis un worktree qui build (fichier gitignoré, jamais committé).
3. **Lot 0** : committer cette fiche (si absente) + créer `STATUS_ALIGNEMENT_MOBILE.md`, pousser.
4. Un lot = un commit (zone `mobile-android/**` + CHANGELOG) + build PO + mise à jour du STATUS.
5. Évolutions back = `docs/ai/DEMANDE_INTEGRATION_ALIGNEMENT_*.md` remis à l'instance back.
6. Bumps mobile `versionName`/`versionCode` par lot ; entrée CHANGELOG « Mobile x.y.z ».
7. PR finale (ou par lot, au choix du PO) vers `main`, CI verte + build APK vert.

---

## 9. Rappel des points déjà livrés (à VÉRIFIER, pas à refaire)

- **QC info-bulles + PDF** : v0.9.63 (PR #22). Présents dans le build 1.0.0.
- **Photos d'emballage #9** : v0.9.64 (PR #35). Présents dans le build 1.0.0.
- **Cascade référence dans l'éditeur unitaire** : M20 (`ui/ProductEditorRenderer.kt`).

> Ces trois éléments **existent dans l'APK 1.0.0** installé par le PO. S'ils ne sont pas
> visibles, la cause est **config/données serveur** (aucune référence créée, aucun
> `help_text`/PDF configuré) **ou** le **flux non couvert** (référence absente du flux de
> lot = Lot 1). Le Lot 0 doit trancher chaque cas au lieu de présumer un manque de l'app.

---

## 10. Modèle & effort recommandés par lot

Barème calé sur la nature du travail : **raisonnement/architecture** → Opus 4.8 ;
**exécution scopée** → Sonnet 5 ; **mécanique pure** → Haiku 4.5. L'« effort » est le
niveau de raisonnement (low / medium / high / xhigh / max).

| Lot | Modèle | Effort | Pourquoi |
|---|---|---|---|
| **0 — Audit d'alignement** | **Opus 4.8** | **high** | Raisonnement transverse sur 2 bases de code (Kotlin ⇄ Python), repérer des divergences **subtiles** de contrat/logique. Se tromper ici propage l'erreur dans tous les lots → on paie la capacité en amont. |
| **1 — Référence dans le flux de lot (+ back)** | **Opus 4.8** | **high** | Lot le plus **sensible architecturalement** : factorisation SOLID du sélecteur de référence (DRY éditeur/lot), changement de contrat (`SaveScanItem`), coordination mobile ↔ demande d'intégration back, rétrocompat. |
| **2 — QC (bulle/PDF + par référence)** | **Sonnet 5** | **medium** | Surtout **vérification** de features déjà livrées + une investigation scopée (« /mobile/quality résout-il par réf ? »). ⤴︎ **Escalade Opus/high** uniquement si la résolution QC-par-réf manque côté serveur et demande un vrai design. |
| **3 — Photos logistique** | **Sonnet 5** | **medium** | Vérification du #9 déjà livré + éventuel ajout **additif** (accès photos depuis une fiche BL existante). Pattern déjà en place, peu de risque. Si pure vérif sans ajout → **low** suffit. |
| **4 — Balayage autres flux** | **Sonnet 5** | **medium** | Sweep de parité (champs spécifiques, libellés serveur, statuts) : large mais peu profond. |
| **4-bis — Nettoyage code mort** (`createBundle` + DTOs) | **Haiku 4.5** | **low** | Suppression mécanique, iso-fonctionnelle, à risque nul. Inutile de payer un gros modèle. |

**Règle d'escalade transverse** : si un lot Sonnet fait apparaître une **décision
d'architecture** ou une **ambiguïté de contrat**, remonter à **Opus 4.8 / high** pour ce
point précis plutôt que forcer. Inversement, un lot Opus peut déléguer ses **sous-tâches
mécaniques** (renommages, boilerplate de DTO) à **Haiku**.

**Note fast mode** : les lots Opus (0 et 1) sont éligibles au *fast mode* (Opus 4.8 à débit
accéléré, sans bascule vers un modèle plus petit) si tu veux garder le rythme sans perdre
en capacité.
