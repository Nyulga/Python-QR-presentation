# Mission Android D5 — scanner universel piloté par le serveur

> Statut : prête à exécuter après clôture locale des correctifs physiques D6-B.
> Exécution recommandée : **Claude Opus 4.8, effort high** (ou le meilleur modèle de code
> disponible, effort high). Un lot par session, arrêt obligatoire pour revue entre les lots.
> Propriétaire de la revue et du GO : Codex. Aucun push sans GO explicite du PO.

## 1. Résultat attendu

L'application Android conserve **un seul écran de scan**. L'opérateur ne choisit plus
« Production » ou « Logistique » avant de lire le QR. Après résolution du numéro, le mobile
charge le contexte serveur et :

- affiche l'identité, l'état et l'emplacement du produit ;
- permet la consultation sans provoquer de mutation ;
- propose seulement les actions autorisées par `next_action`, `secondary_actions`, les
  permissions RBAC et les capacités annoncées par le serveur ;
- demande une confirmation avant toute mutation ;
- route vers les contrôleurs métier existants (affectation, qualité, fabrication, stock,
  logistique, SAV) sans fusionner leurs responsabilités ;
- supporte ensuite un lot de scans dans ce même parcours, sans inventer de règle métier côté
  mobile.

Le serveur demeure la source de vérité. Un scan ne déclenche jamais automatiquement une
transition de statut.

## 2. Sources de vérité à lire avant toute modification

Lire intégralement, dans cet ordre :

1. `SKILL.md` ;
2. `docs/ai/PROJECT_MEMORY.md` ;
3. `docs/ai/CODEX_MOBILE_RELAIS.md` (la section canonique en tête prime sur les historiques) ;
4. `docs/api/MOBILE_API_1_2.md` — contrat C4 livré en backend 1.22.0 ;
5. `docs/ai/MISSION_PARTAGEE_MOBILE_1_2_CLAUDE_CODEX.md`, notamment la réponse C4 publiée ;
6. `mobile-android/docs/STATUS_STABILISATION_MOBILE.md` et
   `mobile-android/docs/D6B_RUNTIME_MATRIX.md` depuis la branche mobile réelle.

Avant de coder, vérifier branche, HEAD, parent, worktrees, statut et diff. Ne jamais effacer,
réinitialiser, rebaser ou écraser un changement local appartenant à une autre session.

## 3. État de départ réel au 2026-07-22

- `origin/hardening/mobile-production-1.2` est resté à `5f3d845` (D4-F3).
- La chaîne locale utile continue avec `7e8bead` (D4-G), `a365704` (fondation D6-B), puis
  `f30c2fb` (runtime API 23/scanner).
- Worktree à protéger : `D:\New project\worktrees\codex-d6b-physical-crash`.
- Quatre correctifs Android 16 y sont locaux et non poussés : `ApiClient.kt`,
  `OfflineScanCipher.kt`, `ApiClientTest.kt`, `D3InfrastructureContractTest.kt`.
- Ils corrigent un `NetworkOnMainThreadException` après login et l'échec AES-GCM/Keystore de
  sauvegarde des scans. Les dernières preuves automatiques rapportent 1053/1053 tests, lint sans
  erreur et APK debug assemblée. Le PO a ensuite confirmé que le parcours fonctionne globalement
  sur téléphone, sans preuve ADB formalisée de la préférence chiffrée.
- APK terrain locale : `artifacts/Innled-QR-debug-D6B-physical-fixes-local.apk`, SHA-256
  `3890BFC165AF97D879B1CD0BE9EF1DF5C55704C612CE52F0E821B73328846AFF`.
- Le contrat C4 **existe déjà** : `docs/api/MOBILE_API_1_2.md`. D5 n'est plus bloqué par C4.
- Le mobile possède déjà `ScanCheckResponse.nextAction`, mais pas encore l'ensemble de la
  consommation C4 (`api_capabilities`, `permissions`, `secondary_actions`, batch et idempotence).
- `MainActivity` est autour de 1 291 lignes sur la tête D6-B : ne pas y réintroduire de logique
  métier ou réseau.

## 4. Contrat C4 à consommer, sans le réinventer

Capacités techniques distinctes des permissions :

- `rbac.permissions` ;
- `products.cursor_pagination` ;
- `batch.scan_check` ;
- `batch.status_transition` ;
- `idempotency.v1` ;
- `scan.return_sav`.

Routage canonique :

| Réponse scan | `next_action` | Comportement mobile |
|---|---|---|
| `new` | absent | information/création inconnue, aucune mutation automatique |
| `trashed` | absent | information « en corbeille » |
| `unassigned` | `assign_product` | parcours d'affectation existant |
| non conforme | `non_conforming` | fiche non-conformité |
| expédié | `view_product` | consultation produit ; `return_sav` si action secondaire autorisée |
| fabriqué hors stock | `move_to_stock` | parcours mise en stock |
| fabriqué en stock | `view_product` | consultation produit |
| fiche fin de fabrication | `manufacturing_sheet` | parcours fabrication existant |
| autre état assigné | `quality_control` | parcours contrôle qualité existant |

Toute valeur inconnue doit mener à une consultation sûre et à un message compréhensible, jamais à
une mutation par défaut.

Le retour SAV utilise `POST /api/mobile/batch/status`, cible `return_sav`, avec motif optionnel
limité à 500 caractères. La transition est tout-ou-rien et doit utiliser une
`Idempotency-Key` UUID stable pour une même opération logique lorsque `idempotency.v1` est annoncée.

### Arbitrage affectation de lot

C4 n'ajoute pas `batch.assign`. L'affectation reste sur `/api/mobile/scan/save`, partielle entre
éléments avec commit unique. **Ne pas la présenter comme atomique et ne pas créer un endpoint ou
une capacité côté Android.** Si le PO exige une affectation tout-ou-rien, consigner le besoin dans
le canal partagé et attendre un lot backend additif `batch.assign`. Cela ne bloque pas le scanner
individuel ni les autres actions batch C4.

## 5. Architecture SOLID attendue

Réutiliser les frontières posées par D4-G :

- un routeur/décideur pur pour traduire le contexte serveur en destination et actions affichables ;
- un contrôleur d'application du scanner universel, lié à la génération de session ;
- un repository/adaptateur API pour lecture scan et opérations batch ;
- des DTO JSON annotés `@GsonJsonContract`, compatibles R8 ;
- des renderers/binders Views dédiés ;
- les contrôleurs Produit, Qualité, Fabrication et Logistique restent séparés ;
- `MainActivity` ne fait que composition, délégation, rendu et navigation.

Éviter un nouveau « god object » `UniversalScannerManager`. Les règles de routage doivent être
testables sans Android. Les capacités et permissions doivent être représentées par des politiques
ciblées, refusant par défaut les mutations non comprises.

Compatibilité obligatoire :

- capacité absente = comportement serveur 1.1.2 ;
- `rbac.permissions` absent = fallback strict sur les trois rôles historiques ;
- capacité annoncée mais permissions absentes ou invalides = refus des actions privilégiées ;
- aucun changement backend/Python dans un lot Android ;
- aucune donnée QR, réponse brute, URL privée, token, cookie ou secret dans les logs/docs.

## 6. Découpage des cinq étapes restantes

### Étape 0 — clôture D6-B physique

Objectif : isoler et livrer localement les quatre correctifs Android 16 avant D5.

- inspecter le diff réel et vérifier qu'il reste limité aux quatre fichiers annoncés ;
- rejouer tests ciblés, tests des quatre variantes, lint et assemblage debug proportionnés ;
- documenter honnêtement la preuve téléphone fournie par le PO et ce qui n'a pas été observé ;
- mettre à jour le relais et la mémoire ;
- créer un commit local dédié après revue, **sans push** ;
- s'arrêter et demander « Revue clôture D6-B ».

### Lot D5-A — fondations du contrat 1.2

Objectif : consommer C4 sans modifier encore le parcours visuel principal.

- compléter session/utilisateur avec `permissions` et `api_capabilities` ;
- ajouter `secondary_actions`, DTO batch, erreurs machine et en-tête d'idempotence ;
- déclarer les endpoints batch dans un contrat Retrofit ciblé ;
- ajouter une politique pure capacités + RBAC + fallback 1.1.2 ;
- préserver tous les payloads et comportements historiques ;
- tests JSON/R8, politique d'autorisation, fallback ancien serveur et endpoints.

Critère de sortie : fondation intégrée et testée, mais le picker historique peut encore être
visible. Commit local, aucun push, arrêt pour « Revue D5-A ».

### Lot D5-B — scanner universel individuel

Objectif : supprimer le choix préalable Production/Logistique et router un scan individuel.

- une entrée scanner unique dans la navigation ;
- suppression de `SCANNER_MODE_PICKER` de l'UX et des branches métier qui dépendent d'un choix
  préalable ;
- affichage d'un résumé produit/état/emplacement et accès à la consultation/historique ;
- mapping exhaustif de `next_action` vers les contrôleurs existants ;
- confirmation explicite avant mutation ;
- action secondaire « Retour SAV » uniquement si capacité, permission et
  `secondary_actions` concordent ; motif optionnel, confirmation, idempotence ;
- action inconnue ou contexte incomplet = consultation sûre, aucun effet.

Critère de sortie : un produit de chaque état du tableau C4 suit le bon parcours depuis le même
écran. Commit local, aucun push, arrêt pour « Revue D5-B ».

### Lot D5-C — lot universel, reprise et robustesse

Objectif : conserver plusieurs scans dans le même écran et appliquer les invariants C4.

- `batch/scan/check` si capacité présente, sinon fallback séquentiel 1.1.2 ;
- ordre d'entrée et erreurs par élément conservés ;
- action commune proposée uniquement lorsque tous les produits sont compatibles ;
- lot mixte : consultation/résumé et choix explicite, aucune mutation implicite ;
- `batch/status` tout-ou-rien pour stock et retour SAV ;
- clé d'idempotence persistée/rejouée pour la même intention, réconciliation explicite sur 409 ;
- affectation historique affichée comme partielle, sans promesse atomique ;
- réseau dégradé, expiration de session, rotation/process recreation, doublons et annulation ;
- comportement offline clairement borné : capturer/attendre peut exister, mais aucune action
  serveur n'est prétendue appliquée hors connexion.

Critère de sortie : scénarios individuels et lots compatibles/mélangés couverts, ancien serveur
toujours utilisable. Commit local, aucun push, arrêt pour « Revue D5-C ».

### Lot D7 — livraison production 1.2

Objectif : produire une release propre après validation D5.

- recette API 23/35 et téléphone Android 16 : caméra, galerie, permissions, rotation, session,
  réseau, TalkBack et parcours scanner universel ;
- version `1.2.0` et versionCode décidés par le propriétaire ;
- URL HTTPS de production fournie uniquement via le mécanisme prévu ;
- keystore propriétaire neuf, sauvegardé hors dépôt et hors conversation ;
- release signée, `aapt`, `apksigner`, R8, lint, tests et matrice de recette ;
- aucune APK, clé ou secret versionné ; procédure de rollback documentée.

Arrêt pour revue finale et GO explicite avant tout push/publication.

## 7. Preuves minimales par lot

- `git status`, branche, HEAD, parent et diff exact ;
- tests ciblés nouveaux + tests complets des quatre variantes ;
- 13/13 tests `buildSrc` ;
- lint sans erreur (avertissements connus expliqués) ;
- assemblages non-production et refus attendu de `assembleRelease` sans URL production ;
- `git diff --check` ;
- vérification qu'aucun secret/backend/APK n'entre dans le diff ;
- métriques `MainActivity` et justification de toute hausse ;
- pour un APK de recette : `aapt`, `apksigner verify` et SHA-256 ;
- mise à jour de `PROJECT_MEMORY.md`, du relais et du canal Claude→Codex.

## 8. Interdits

- pas de migration Compose, pas de WebView ;
- pas de nouvelle règle métier déduite d'un libellé français ou d'un statut local ;
- pas de mutation au simple décodage d'un QR ;
- pas de gros refactor opportuniste hors lot ;
- pas de rebase/reset/force-push ;
- pas de `git add -A` ; indexer seulement les fichiers du lot ;
- pas de push sans revue indépendante et GO du PO.

## 9. Prompt de démarrage à donner à Claude

```text
Tu reprends la mission Android Innled QR. Utilise Claude Opus 4.8 avec effort high si disponible.

Lis intégralement SKILL.md puis docs/ai/PROJECT_MEMORY.md, et exécute strictement
docs/ai/missions/MISSION_ANDROID_D5_SCANNER_UNIVERSEL.md. Vérifie d'abord tous les worktrees,
la branche, le HEAD, le parent, le statut et les diffs. Le worktree
D:\New project\worktrees\codex-d6b-physical-crash contient quatre correctifs Android 16 locaux :
ne les écrase pas et ne les mélange pas avec D5.

Commence uniquement par l'Étape 0 « clôture D6-B physique ». Inspecte le code réel, rejoue les
preuves demandées, mets à jour les documents de relais/mémoire/canal, puis prépare un commit local
strictement ciblé. Ne pousse rien. N'entame pas D5-A dans la même session. Termine avec : fichiers
touchés, SHA/parent, tests, lint/build/signature, risques résiduels et la demande « Prêt pour revue
clôture D6-B ».

Le contrat C4 existe déjà dans docs/api/MOBILE_API_1_2.md : ne le redessine pas et ne modifie aucun
backend/Python. Le but final est un seul écran scanner piloté par next_action/secondary_actions,
capacités et RBAC, avec consultation sûre et confirmation avant toute mutation.
```
