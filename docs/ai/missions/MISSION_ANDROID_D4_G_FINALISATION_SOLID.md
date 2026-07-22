# Mission Android D4-G — Finalisation SOLID de `MainActivity`

## 1. Objet et décision de revue

D4-F3 (`5f3d845c901037b8c37cdfa64191b682913cb183`) est **GO pour intégration** :
aucune régression fonctionnelle ou de sécurité n'a été trouvée pendant la revue indépendante.
D4 ne doit toutefois pas être clôturé avant ce lot D4-G, car `MainActivity` conserve encore
des décisions de workflow de lot et `NativeScreenRouter` concentre trop de dépendances.

Ce lot est un refactor Android progressif et iso-fonctionnel. Il ne modifie aucun contrat
backend, Retrofit, DTO/JSON, texte utilisateur, payload, ordre d'effet, route, configuration,
version, signature, certificat ou secret.

## 2. Agent et niveau d'effort

- Tâche : refactor architectural multi-fichiers avec maintien strict du comportement.
- Exécuteur recommandé : Claude Fable 5 pour la continuité de D4-E à D4-F3, ou Codex
  `gpt-5.6-sol` avec effort `xhigh` dans une nouvelle session dédiée.
- Revue obligatoire : une autre session que l'exécuteur, effort `high` au minimum.
- Version exacte de l'agent courant : non exposée si la plateforme ne la fournit pas.
- Compréhension actuelle : 95 %.
- Confiance dans ce cadrage : 90 %.
- Risques principaux : dérive de l'ordre des effets, double source d'état du lot,
  abstraction qui ne ferait que masquer les dépendances, tests statiques pris à tort pour
  des tests comportementaux.
- Question bloquante : aucune.

## 3. Base Git et gouvernance

- Base obligatoire : D4-F3 exact `5f3d845c901037b8c37cdfa64191b682913cb183`.
- Parent attendu : D4-F2 `7798cb81b667cd43998817f40d89014af9105a75`.
- Branche suggérée : `claude/android-d4-g-solid-finalization` ou
  `codex/android-d4-g-solid-finalization` selon l'exécuteur.
- Un seul commit fonctionnel D4-G, aucun push avant revue indépendante GO.
- Ne pas rebaser, réécrire ou force-push la chaîne mobile.
- Ne pas modifier `main`, le backend Python, la mission C4 ni le canal partagé appartenant
  à un autre agent.
- Préserver tous les worktrees et changements non suivis hors du worktree D4-G.

## 4. Pourquoi D4-G est nécessaire

### 4.1 Workflow de lots encore dans l'Activity

Les méthodes suivantes portent encore des décisions qui ne relèvent pas du cycle de vie
Android :

- `handleBatchPrimaryAction` et `handleBatchSecondaryAction` ;
- `verifyLogisticsBatch` et `verifyScannedBatch` ;
- `continueVerifiedBatch` et `startBatchQuality` ;
- calcul de `verifiedBatchSerials` / `assignedBatchSerials` au point d'interface ;
- boucle de construction des cellules dans `renderSerialTable`.

La taille n'est pas le défaut principal. Le problème est que changement de règle de lot,
changement de rendu du tableau et changement de cycle de vie Android ont encore une raison
commune de modifier `MainActivity`.

### 4.2 Routeur à trop fort couplage

`NativeScreenRouter` reçoit actuellement 22 dépendances : Activity, vues, cinq contrôleurs,
session, présentateur de démonstration et nombreux callbacks. Il fonctionne, mais toute
évolution produit, qualité, logistique ou administration peut obliger à modifier le même
constructeur et la même classe.

Il est interdit de « corriger » ce point en plaçant simplement ces 22 valeurs dans une
classe `Dependencies`, `Context`, `Manager` ou `Container`. Cela cacherait le couplage sans
le réduire.

## 5. Architecture cible minimale

### 5.1 Décisions de workflow de lot

Créer un composant Kotlin pur, de préférence :

```text
scan/BatchFlowPlanner.kt
```

Responsabilité unique : à partir d'un instantané explicite du lot, produire une décision
sans Android, vue, contrôleur, repository, coroutine ni effet de bord.

Types attendus, noms adaptables si un nom existant plus précis convient :

```text
BatchFlowSnapshot
BatchPrimaryDecision
BatchSecondaryDecision
```

Les décisions doivent couvrir explicitement :

- délégation du mode démonstration ;
- absence de scan ;
- session/site requis ;
- vérification production ou logistique ;
- ouverture des actions logistiques ;
- absence de série valide ;
- affectation des seules séries qui en ont besoin ;
- passage à l'étape affectée ;
- ouverture du contrôle qualité ;
- aucune action quand le bouton secondaire n'est pas applicable.

Créer ensuite un adaptateur de présentation ciblé, de préférence :

```text
binding/BatchFlowBinder.kt
```

Il consomme les décisions et réalise uniquement les effets Android déjà présents : texte
de statut, activation des boutons, dialogue, appel du contrôleur concerné et navigation.
L'ordre actuel doit rester identique. Le binder ne possède ni règle métier cachée, ni
réseau direct, ni `applicationGraph`, ni persistance.

`ScanBatchViewModel` et `OfflineBatchController` restent les sources de vérité existantes.
Ne créer aucun second état mutable du lot dans le planner ou le binder.

### 5.2 Construction du tableau des séries

Extraire la boucle de `renderSerialTable` dans :

```text
ui/SerialTablePresenter.kt
```

Ce présentateur reçoit l'état brut nécessaire, construit les cellules localisées/couleurs
et appelle `SerialTableRenderer`. Cette logique est une adaptation de présentation, pas
une règle métier. Ne pas introduire un fournisseur de ressources générique ou une
hiérarchie d'interfaces uniquement pour gagner quelques lignes.

### 5.3 Navigation par domaines

Conserver `NativeScreenRouter` comme façade centrale afin de ne pas multiplier les points
d'entrée depuis l'Activity, mais répartir les écrans dans quatre collaborateurs cohérents :

```text
navigation/AtelierScreenNavigator.kt
navigation/ProductScreenNavigator.kt
navigation/OperationsScreenNavigator.kt
navigation/AdministrationScreenNavigator.kt
```

Répartition recommandée :

- Atelier : accueil, démonstration, choix du mode scanner et dispatch des onglets ;
- Produit : dashboard, liste produits et historique ;
- Opérations : fabrication, qualité, affectation de lot et logistique ;
- Administration : génération, gestion des séries, utilisateurs et mot de passe.

Extraire le cadre commun de chargement/navigation native dans un composant cohésif tel que
`NativeScreenFrame`. Ce composant peut connaître les vues communes, le titre, la destination
et les callbacks de rendu/navigation. Il ne connaît aucun contrôleur métier.

Après extraction, `NativeScreenRouter` :

- conserve la façade publique nécessaire aux appelants existants ;
- conserve `currentNativeScreen` et le rechargement, sauf solution plus simple prouvée ;
- délègue aux quatre navigateurs ;
- ne dépend plus directement d'`AppCompatActivity`, des `View` ou des contrôleurs de domaine ;
- possède un constructeur court et lisible, idéalement six dépendances ou moins ;
- ne devient pas une seconde racine de composition.

Ne créer une interface que lorsqu'elle fournit un vrai port de test ou plusieurs
implémentations. Les quatre navigateurs peuvent rester des classes concrètes.

## 6. Ce qui doit rester dans `MainActivity`

- cycle de vie Android et `ActivityResult` ;
- création/composition des dépendances ;
- liaison initiale des vues ;
- caméra, permissions et callbacks strictement liés à l'Activity ;
- collecteurs lifecycle-aware ;
- conteneurs login, menu, scanner et photos si leur déplacement augmenterait le couplage ;
- appels très courts vers les binders, présentateurs et routeurs.

Il ne doit plus rester dans l'Activity :

- `when` de décision sur `BatchStage` pour choisir une opération métier ;
- filtrage des séries à affecter ;
- décision de lancer qualité ou affectation ;
- boucle de construction des cellules du tableau ;
- accès réseau, parsing, repository ou persistance ;
- nouveau wrapper qui ne fait que déplacer artificiellement des dépendances.

Atterrissage attendu : environ 1 100 à 1 220 lignes. Le critère bloquant reste la séparation
des responsabilités, pas un nombre de lignes obtenu en compactant artificiellement le code.

## 7. Tests obligatoires

### 7.1 Tests comportementaux purs

Créer `scan/BatchFlowPlannerTest.kt` avec une matrice couvrant au minimum :

1. production/scanning sans scan ;
2. production/scanning sans session ;
3. production/scanning valide -> vérification production ;
4. production/verified sans série valide ;
5. production/verified avec séries à affecter ;
6. production/verified sans affectation restante -> qualité ;
7. production/assigned -> qualité ;
8. logistique/scanning sans scan ;
9. logistique/scanning sans session ;
10. logistique/scanning valide -> vérification logistique ;
11. logistique/verified et assigned -> actions logistiques ;
12. action secondaire production scanning -> aucune action ;
13. action secondaire production vérifiée -> choix livraison/quitter ;
14. action secondaire logistique -> confirmation de sortie ;
15. mode démonstration -> délégation inchangée ;
16. déduplication des séries avant qualité.

Ces tests doivent vérifier des valeurs et transitions, pas lire les fichiers source.

### 7.2 Gardes architecturales

Créer `D4GArchitectureContractTest.kt` pour vérifier au minimum :

- absence des anciennes méthodes de workflow et de `renderSerialTable` dans l'Activity ;
- absence de `BatchStage` décisionnel et de filtrage d'affectation dans l'Activity ;
- absence de contrôleurs, vues Android et `AppCompatActivity` dans le routeur façade ;
- absence de réseau, graphe et persistance dans les nouveaux composants ;
- composition unique du planner, binder, présentateur et des navigateurs ;
- maintien des routes, textes, appels contrôleurs et garde de génération aux nouveaux
  emplacements, sans suppression d'un invariant existant.

Les gardes statiques complètent les tests comportementaux ; elles ne les remplacent pas.

### 7.3 Validation complète

- tests ciblés D4-G ;
- `:app:testDebugUnitTest --rerun-tasks` ;
- `-p buildSrc test --rerun-tasks` ;
- lint avec résultat attendu `0 errors, 4 warnings` tant que D2 n'est pas rouvert ;
- assemblage debug, ultraDebug, intranetRelease et ciProof ;
- échec attendu de `assembleRelease` sans URL HTTPS et zéro APK release ;
- vérification `aapt` et `apksigner` des quatre APK ;
- vérification R8 ciProof et absence de keep global ;
- `git diff --check`, périmètre et recherche de secrets ;
- métriques finales de `MainActivity` et du routeur.

Les tests instrumentés de rotation, recréation, caméra et navigation restent D6-B. Ne pas
présenter D4-G comme une validation sur appareil si aucun appareil ou émulateur n'a été utilisé.

## 8. Critères de réussite et d'arrêt

D4-G est GO uniquement si :

- les 16 scénarios du planner sont verts ;
- les workflows, textes, payloads et ordres d'effets sont inchangés ;
- `MainActivity` ne contient plus de décision de workflow de lot ni de boucle de cellules ;
- `NativeScreenRouter` est une façade légère déléguant par domaine ;
- aucune dépendance n'est seulement cachée dans un objet générique ;
- aucune nouvelle source d'état mutable n'est introduite ;
- toutes les preuves complètes restent vertes ;
- les commentaires utiles, `STATUS_STABILISATION_MOBILE.md`,
  `docs/ai/PROJECT_MEMORY.md` et le canal inter-agent sont mis à jour ;
- le commit a pour parent exact D4-F3 et le worktree est propre.

Arrêt et retour coordinateur obligatoire si une extraction exige de changer un texte, une
route, un payload, un contrat C4/RBAC, une transition observable, un ordre d'appel ou une
source de vérité.

## 9. Plan de retour arrière

Le lot reste dans un commit unique au-dessus de D4-F3. Avant push, l'abandon consiste à ne
pas intégrer ce commit. Après intégration mais avant publication, un revert du commit D4-G
restaure exactement D4-F3. Aucun schéma, donnée, configuration ou contrat externe n'est
touché.

## 10. Prochaine action exacte

1. Intégrer et pousser D4-F3 après le GO de revue déjà rendu.
2. Créer le worktree D4-G depuis le SHA D4-F3 intégré.
3. Commencer par `BatchFlowPlanner` et ses tests purs.
4. Extraire `BatchFlowBinder` puis `SerialTablePresenter`.
5. Découper le routeur seulement après la suite ciblée verte.
6. Exécuter les preuves complètes et demander une revue indépendante avant tout push D4-G.

