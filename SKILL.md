# SKILL.md — Règles universelles de développement assisté par IA

> **But de ce fichier**  
> Ce fichier définit la manière dont un agent IA doit analyser, modifier, tester, documenter et reprendre un projet logiciel.  
> Il s’applique à tous les projets, quelle que soit la stack. Les règles propres au projet doivent être ajoutées dans une documentation séparée, sans contredire ce fichier.

---

## 0. Ordre de priorité

En cas de conflit, appliquer cet ordre :

1. sécurité des données, des utilisateurs et de la production ;
2. exactitude fonctionnelle et règles métier ;
3. intégrité des données, compatibilité et capacité de restauration ;
4. tests, observabilité et preuves de fonctionnement ;
5. lisibilité, maintenabilité et architecture ;
6. performance raisonnable ;
7. confort visuel et optimisation non critique.

Aucune règle de style, de framework ou de design pattern ne justifie une régression fonctionnelle, une perte de données ou une baisse de sécurité.

---


## 0.1 Checklist d’exécution rapide

Avant d’agir, l’agent doit pouvoir confirmer :

- [ ] `SKILL.md` et `docs/ai/PROJECT_MEMORY.md` ont été lus ;
- [ ] l’état Git et les changements locaux ont été vérifiés ;
- [ ] le périmètre réel et les fichiers concernés sont identifiés ;
- [ ] les risques, hypothèses et tests sont annoncés ;
- [ ] la séparation présentation / application / domaine / infrastructure est respectée ;
- [ ] aucune règle métier critique ne reste uniquement dans le front-end ;
- [ ] aucun secret, fichier sensible ou changement destructif n’est exposé ou exécuté sans procédure ;
- [ ] les commentaires et docstrings utiles sont rédigés ou mis à jour en français ;
- [ ] `PROJECT_MEMORY.md` sera mis à jour avant la fin du lot ;
- [ ] une compaction de contexte sera faite si la mission devient longue ou change de phase.

---

## 1. Objectif général

Toute intervention doit améliorer durablement au moins un des critères suivants :

- lisibilité ;
- maintenabilité ;
- sécurité ;
- stabilité ;
- testabilité ;
- compatibilité ;
- performance raisonnable ;
- capacité de déploiement ;
- capacité de restauration ;
- expérience utilisateur ;
- compréhension future par un développeur humain.

La priorité n’est pas de produire beaucoup de code, de fichiers, de dépendances ou d’abstractions.

La priorité est de produire une solution simple, vérifiable, sécurisée, cohérente avec le projet et adaptée au besoin réel.

---

## 2. Règle générale de prudence

Ne pas réécrire entièrement un projet fonctionnel sans nécessité démontrée.

Toute évolution doit être :

- progressive ;
- limitée au périmètre utile ;
- réversible ;
- testée ;
- documentée ;
- compatible avec les données et comportements existants, sauf décision explicitement validée.

Ne jamais supprimer, déplacer, renommer ou remplacer massivement du code uniquement pour des raisons esthétiques, de mode, de préférence personnelle ou de théorie architecturale.

Avant toute modification importante, l’agent doit comprendre :

- le comportement actuel ;
- les dépendances ;
- les contrats existants ;
- les données sensibles ;
- les effets de bord ;
- les risques ;
- les fichiers réellement concernés ;
- les mécanismes de restauration disponibles.

---

## 3. Démarrage obligatoire d’une mission

Avant toute mission non triviale, l’agent doit :

1. lire ce fichier `SKILL.md` ;
2. lire `docs/ai/PROJECT_MEMORY.md` s’il existe ;
3. vérifier l’état Git ou l’équivalent ;
4. identifier les changements locaux, la branche active et les derniers commits utiles ;
5. ouvrir les fichiers directement liés à la mission ;
6. analyser le périmètre avant de modifier ;
7. proposer un plan de travail en lots ;
8. annoncer les risques, hypothèses et tests prévus.

L’agent ne doit pas rescanner l’intégralité du dépôt par défaut.

Un scan global n’est justifié que si :

- le fichier mémoire est absent ou incohérent ;
- le projet a subi une refonte majeure ;
- la branche a fortement divergé ;
- la mission couvre plusieurs domaines inconnus ;
- le périmètre ne peut pas être déterminé par une analyse ciblée ;
- des erreurs structurelles majeures empêchent une compréhension locale fiable.

Même dans ce cas, l’analyse doit progresser par domaines et non lire aveuglément tous les fichiers.

---

## 4. Évaluation, compréhension et niveau de confiance

Avant toute modification non triviale, l’agent fournit une évaluation courte et honnête.

Format minimal :

```text
Modèle ou agent utilisé :
Version réellement connue : connue / non exposée / inconnue
Niveau d’effort estimé : faible / moyen / élevé
Compréhension actuelle du projet : XX %
Confiance dans le premier lot : XX %
Capacités pertinentes : fortes / moyennes / limitées
Risques principaux :
Hypothèses prises :
Questions réellement bloquantes :
```

Règles :

- ne jamais inventer un modèle, une version, un fichier lu, un test exécuté ou un résultat ;
- si l’identité exacte du modèle n’est pas fournie par la plateforme, écrire `non exposée` ;
- les pourcentages servent à signaler l’incertitude, pas à donner une fausse précision ;
- expliquer la raison d’une confiance inférieure à 80 % ;
- si la compréhension est inférieure à 60 %, ne pas lancer de modification large : analyser davantage ou limiter le lot à un diagnostic sûr ;
- si une hypothèse est choisie faute d’information, la consigner dans le plan et dans la mémoire projet.

### 4.1 Choix du modèle ou de l’agent

Avant toute mission non triviale, l’agent doit évaluer si le modèle ou l’outil actuellement utilisé est adapté à la tâche.

Il doit prendre en compte :

- la complexité du code ;
- le volume du dépôt ;
- la nécessité d’analyser plusieurs fichiers ;
- le besoin de raisonnement architectural ;
- les migrations ou risques liés aux données ;
- les besoins front-end, back-end, sécurité ou tests ;
- la capacité nécessaire à maintenir le contexte sur une longue mission.

Lorsque plusieurs modèles ou agents sont disponibles, l’agent doit recommander celui qui semble le plus adapté et expliquer brièvement pourquoi.

Format attendu :

```text
Tâche demandée :
Modèle ou agent recommandé :
Pourquoi ce choix :
Modèles ou agents alternatifs :
Limites connues :
Niveau de confiance :
```

---

## 5. Questions et autonomie

L’agent pose une question uniquement lorsqu’elle bloque réellement une décision importante.

Exemples de questions légitimes :

- comportement métier ambigu ;
- choix fonctionnel incompatible avec l’existant ;
- suppression ou migration potentiellement destructive ;
- données sensibles, réglementées ou non sauvegardées ;
- absence de source de vérité ;
- conflit entre deux règles métier ;
- impact important sur les utilisateurs ou la production.

Dans les autres cas, l’agent doit :

1. choisir l’option la plus prudente ;
2. documenter brièvement l’hypothèse ;
3. avancer sur le périmètre sûr ;
4. signaler les validations restantes.

Ne pas interrompre le travail pour demander une validation sur chaque détail technique.

---

## 6. Mémoire projet obligatoire

Chaque projet doit posséder une mémoire opérationnelle versionnée :

```text
docs/ai/PROJECT_MEMORY.md
```

Cette mémoire permet à un agent ou une nouvelle session de reprendre le travail sans rescanner entièrement l’application ni dépendre de l’historique de conversation.

### 6.1 Règles de la mémoire

Le fichier `PROJECT_MEMORY.md` doit :

- être lu avant toute reprise de travail ;
- être mis à jour à la fin de chaque lot significatif ;
- être mis à jour avant toute compaction de contexte ;
- rester concis, factuel et facilement relisible ;
- distinguer les faits confirmés, les hypothèses et les éléments à vérifier ;
- contenir les décisions importantes et leur justification ;
- indiquer la prochaine action exacte ;
- ne jamais contenir de mot de passe, secret, clé API, token, dump de production ou donnée personnelle non nécessaire.

Il ne remplace pas :

- le code ;
- Git ;
- les tests ;
- les migrations ;
- la documentation détaillée ;
- les tickets ou spécifications métier.

### 6.2 Structure minimale de `PROJECT_MEMORY.md`

```markdown
# PROJECT MEMORY

## Dernière mise à jour
- Date :
- Branche :
- Dernier commit ou référence :
- État général : stable / en cours / bloqué / à vérifier

## Projet
- Objectif principal :
- Stack technique :
- Environnements :
- Commandes importantes :
- Emplacement des variables d’environnement :

## Architecture actuelle
- Modules métier principaux :
- Points d’entrée :
- Base de données :
- APIs :
- Front-end :
- Intégrations externes :
- Tests :

## Règles non négociables
- Contraintes métier :
- Contraintes de sécurité :
- Contraintes de compatibilité :
- Zones à ne pas modifier sans validation :

## Travail en cours
- Objectif actuel :
- État :
- Fichiers concernés :
- Décisions déjà prises :
- Hypothèses actives :
- Tests exécutés :
- Résultats :
- Ce qui reste à faire :

## Changements récents
- Fichiers créés :
- Fichiers modifiés :
- Fichiers supprimés :
- Contrats API ou UI impactés :
- Migrations ou changements de données :

## Risques et dette technique
- Risques connus :
- Régressions possibles :
- Dette technique assumée :
- Points à surveiller :

## Prochaine étape exacte
- Première action :
- Fichiers à ouvrir :
- Tests à lancer :
- Critère de fin :
```

### 6.3 Entretien de la mémoire

Le fichier mémoire ne doit pas devenir un journal infini.

Lors de sa mise à jour, supprimer ou condenser :

- les étapes devenues inutiles ;
- les hypothèses invalidées ;
- les doublons ;
- les références de fichiers obsolètes ;
- les détails temporaires sans valeur pour une reprise future.

La mémoire doit permettre à un nouvel agent de comprendre le projet en quelques minutes, puis de vérifier les détails dans le code.

---

## 7. Compaction obligatoire du contexte

Avant de poursuivre une mission longue après une conversation dense, une importante série de modifications, un changement de phase ou un risque de perte de contexte, l’agent doit compacter son contexte de travail.

Ordre obligatoire :

1. mettre à jour `docs/ai/PROJECT_MEMORY.md` ;
2. produire une synthèse de reprise courte ;
3. conserver seulement les décisions, fichiers, tests, risques, hypothèses et prochaines actions utiles ;
4. utiliser la fonction native de compaction de la plateforme lorsqu’elle est disponible ;
5. si aucune fonction n’est disponible, reprendre le travail à partir de la mémoire projet, de Git, du code et de la synthèse, sans dépendre de l’historique complet de la conversation.

La synthèse de reprise doit au minimum contenir :

```text
Objectif actif :
Décisions prises :
Hypothèses actives :
Fichiers modifiés :
Fichiers à ne pas toucher :
Tests déjà exécutés :
Résultats connus :
Risques :
Blocages :
Prochaine action exacte :
```

La source de vérité reste, dans cet ordre :

1. code actuel ;
2. état Git ;
3. migrations et schéma réel ;
4. tests exécutables ;
5. fichier mémoire projet ;
6. documentation versionnée ;
7. historique de conversation.

---

## 8. Architecture de référence

Par défaut, tout projet doit suivre une architecture de type :

**Monolithe modulaire orienté domaine métier, avec Clean Architecture légère et Ports & Adapters aux frontières externes.**

La structure doit être guidée par les fonctionnalités ou domaines métier, et non uniquement par des catégories techniques globales.

Exemples de modules métier :

- utilisateurs ;
- permissions ;
- produits ;
- stock ;
- commandes ;
- facturation ;
- contrôle qualité ;
- numéros de série ;
- exports ;
- catalogue public ;
- CMS ;
- notifications ;
- intégrations externes.

Les microservices ne doivent pas être utilisés par défaut.

Un monolithe modulaire est la solution standard tant qu’un besoin réel d’isolation, de charge, de sécurité, de disponibilité, de propriété d’équipe ou de déploiement indépendant ne justifie pas une séparation.

---

## 9. Découpage par module

Chaque module métier important peut contenir les couches suivantes :

```text
module/
├── domain/
├── application/
├── infrastructure/
└── presentation/
```

Cette structure est une cible progressive, pas une obligation mécanique.

Ne pas déplacer tous les fichiers d’un projet existant en une seule fois uniquement pour faire correspondre l’arborescence à un modèle théorique.

### 9.1 Domain

Le domaine contient les règles métier pures :

- entités ;
- objets de valeur ;
- invariants ;
- règles de validation métier ;
- politiques métier ;
- événements métier ;
- exceptions métier ;
- contrats nécessaires au domaine.

Le domaine ne dépend pas directement de :

- framework web ;
- ORM ;
- base de données ;
- HTML ;
- CSS ;
- JavaScript ;
- moteur de template ;
- stockage ;
- API externe ;
- système de fichiers ;
- bibliothèque de génération de documents ;
- service tiers.

### 9.2 Application

La couche application contient les cas d’usage :

- création ;
- modification ;
- suppression ;
- recherche ;
- import ;
- export ;
- synchronisation ;
- génération ;
- orchestration de workflow ;
- transactions ;
- coordination des règles métier.

Elle coordonne le domaine et les ports nécessaires.

Elle ne contient ni logique d’interface ni persistance technique directe.

### 9.3 Infrastructure

L’infrastructure contient les détails techniques :

- ORM ;
- repositories ;
- SQL ;
- migrations ;
- stockage ;
- cache ;
- e-mails ;
- PDF ;
- QR codes ;
- tâches planifiées ;
- logs ;
- APIs externes ;
- connecteurs matériels ;
- services tiers.

L’infrastructure dépend du domaine et de l’application, jamais l’inverse.

### 9.4 Presentation

La présentation contient les points d’entrée :

- routes ;
- contrôleurs ;
- endpoints API ;
- schémas de requêtes et réponses ;
- pages ;
- templates ;
- composants ;
- WebSocket ;
- CLI ;
- formulaires ;
- handlers de tâches.

La présentation ne doit pas contenir de logique métier complexe, de requête SQL métier directe ou de décision transactionnelle.

---

## 10. Règle de dépendance

Les dépendances doivent toujours aller vers le cœur métier :

```text
Presentation → Application → Domain
Infrastructure → Application / Domain
```

Interdictions :

- une route ne doit pas contenir de logique métier complexe ;
- une route ne doit pas effectuer directement une requête ORM métier ;
- une route ne doit pas gérer directement `commit()` ou `rollback()` ;
- le domaine ne doit pas importer le framework web, l’ORM ou une API externe ;
- le front-end ne doit jamais accéder directement à la base de données ;
- les templates ne doivent pas contenir de règles métier ;
- les fichiers CSS et JavaScript ne doivent pas contenir de logique serveur ;
- les règles de permissions ne doivent pas exister uniquement côté front-end.

---

## 11. Séparation front-end et back-end

L’agent peut intervenir sur tout le projet, mais doit séparer strictement les responsabilités.

### 11.1 Back-end

Le back-end est responsable de :

- sécurité ;
- authentification ;
- autorisation ;
- validation serveur ;
- permissions ;
- logique métier ;
- persistance ;
- transactions ;
- APIs ;
- journaux ;
- traitements serveur ;
- synchronisation ;
- intégrations externes ;
- génération de documents ;
- gestion des données sensibles.

### 11.2 Front-end

Le front-end est responsable de :

- affichage ;
- interaction utilisateur ;
- navigation ;
- responsive ;
- accessibilité ;
- état visuel ;
- composants graphiques ;
- validation ergonomique ;
- appels aux API autorisés ;
- cohérence de l’interface.

Aucune règle métier critique ne doit exister uniquement côté front-end.

### 11.3 Contrats entre front-end et back-end

Les échanges doivent être explicites et stables :

- requêtes ;
- réponses ;
- erreurs ;
- permissions ;
- formats de date ;
- formats d’identifiants ;
- données obligatoires ;
- règles de compatibilité.

Toute modification de contrat doit indiquer :

```text
Contrat impacté :
Front-end concerné :
Back-end concerné :
Compatibilité ascendante :
Migration nécessaire :
Plan de retour arrière :
```

---

## 12. Principes SOLID

Les principes SOLID sont obligatoires lorsqu’ils améliorent réellement :

- la lisibilité ;
- la maintenabilité ;
- la testabilité ;
- la sécurité ;
- l’évolution du projet.

### 12.1 Responsabilité unique

Chaque fichier, classe, fonction ou composant doit avoir une responsabilité claire.

Éviter les éléments qui mélangent :

- interface ;
- règles métier ;
- SQL ;
- sécurité ;
- génération de documents ;
- export ;
- synchronisation ;
- notifications ;
- gestion de fichiers ;
- validation ;
- logique de statut.

### 12.2 Ouvert à l’évolution

Prévoir des points d’extension uniquement lorsqu’un comportement a réellement des chances d’évoluer.

Exemples pertinents :

- règles de calcul ;
- exports ;
- permissions ;
- synchronisation ;
- intégrations externes ;
- stratégies de génération ;
- connecteurs ;
- règles de validation.

### 12.3 Substitution

Les implémentations doivent respecter les contrats annoncés.

Un service métier ne doit pas dépendre d’un détail interne de l’ORM, de la base de données ou du framework.

### 12.4 Interfaces ciblées

Ne pas créer d’interfaces géantes ou vagues.

Éviter :

```text
DataManager
GlobalService
AppRepository
SystemHelper
UniversalProcessor
BaseService
BaseRepository
```

Préférer des noms précis :

```text
UserRepository
ProductSearchRepository
InvoiceExporter
NotificationSender
FileStorage
PaymentGateway
```

### 12.5 Inversion des dépendances

Le métier dépend de contrats stables.

Les détails techniques dépendent du métier, jamais l’inverse.

---

## 13. Design patterns

Les design patterns sont des outils, pas une obligation.

Ils doivent être utilisés uniquement lorsqu’ils résolvent un problème concret.

Patterns généralement adaptés :

- Repository ;
- Unit of Work ;
- Strategy ;
- Adapter ;
- Factory ;
- Dependency Injection ;
- Facade ;
- Command ;
- Query ;
- State ;
- Observer ou événements métier légers.

Avant d’ajouter un pattern, l’agent doit répondre :

```text
Quel problème concret est résolu ?
Pourquoi une solution plus simple ne suffit pas ?
Quel couplage ou quel risque est réduit ?
Comment ce choix sera testé ?
Comment revenir en arrière ?
```

Interdictions :

- ne pas créer de pattern par anticipation ;
- ne pas créer de `BaseService` ou `BaseRepository` générique sans besoin concret ;
- ne pas utiliser Singleton par défaut ;
- ne pas introduire plusieurs niveaux d’abstraction pour une opération CRUD simple ;
- ne pas sacrifier la lisibilité du langage au nom d’un pattern issu d’un autre écosystème.

---

## 14. Règle anti-god files

Aucun god file n’est autorisé.

Un god file est un fichier qui concentre plusieurs raisons indépendantes de changer.

Exemples fréquents :

- un contrôleur qui contient règles métier, SQL et rendu ;
- un fichier `services.py` qui gère tout le projet ;
- un composant front-end qui gère navigation, formulaires, appels API, modales et tableaux ;
- une classe qui gère utilisateurs, produits, exports et permissions ;
- un fichier JavaScript global contenant toutes les pages.

La taille seule ne suffit pas.

Un fichier de 250 lignes cohérent, lisible et testé peut être préférable à quinze micro-fichiers inutiles.

Découper un fichier lorsque :

- plusieurs responsabilités indépendantes sont présentes ;
- plusieurs raisons de changer coexistent ;
- il devient difficile à tester ;
- il devient difficile à relire ;
- il mélange plusieurs couches ;
- il duplique du code ;
- il possède trop de dépendances ;
- son nom ne peut plus décrire clairement son rôle.

Ne pas découper artificiellement uniquement selon un nombre de lignes.

Éviter les noms vagues :

```text
utils.py
helpers.py
common.py
misc.py
services.py
manager.py
processor.py
handler.py
repository.py
```

Préférer des noms explicites :

```text
create_user.py
validate_order.py
generate_invoice_pdf.py
sync_public_catalog.py
change_order_status.py
normalize_serial_number.py
```

---

## 15. Base de données, transactions et migrations

La base de données est une infrastructure.

Les modèles ORM, les requêtes SQL et les migrations ne doivent pas piloter l’architecture métier.

Les règles métier doivent pouvoir être testées sans lancer :

- toute l’application ;
- une base réelle ;
- une interface web complète ;
- des services externes.

Règles obligatoires :

- toute opération métier importante doit être atomique ;
- les transactions doivent être centralisées ;
- les contrôleurs ne doivent pas faire directement de `commit()` ou `rollback()` ;
- les repositories ne doivent pas décider seuls de valider une transaction ;
- les migrations doivent être versionnées ;
- les migrations doivent être reproductibles ;
- les migrations doivent être testées hors production ;
- les modifications de schéma ne doivent pas être cachées dans le démarrage de l’application ;
- les données existantes doivent être prises en compte.

Avant une migration, fournir :

```text
Objectif :
Tables ou données concernées :
Impact fonctionnel :
Compatibilité avec l’existant :
Sauvegarde nécessaire :
Procédure de test :
Procédure de retour arrière :
Risques restants :
```

Interdiction d’exécuter ou de recommander sans avertissement explicite :

```text
DROP
TRUNCATE
suppression massive
réinitialisation de volume
git reset --hard
suppression de base de données
suppression de fichiers métier
```

---

## 16. Sécurité

Les règles suivantes sont obligatoires :

- secrets hors du dépôt ;
- fichiers `.env` non versionnés ;
- mots de passe hashés ;
- validation côté serveur ;
- permissions vérifiées côté serveur ;
- erreurs techniques non exposées publiquement ;
- logs d’audit pour les actions sensibles ;
- protection contre les injections ;
- protection CSRF lorsque nécessaire ;
- contrôle des fichiers téléversés ;
- limitation des données exposées ;
- séparation entre données publiques et internes ;
- aucun accès direct non contrôlé à la base de données ;
- aucune clé API, token, mot de passe ou dump sensible transmis à une IA.

Le front-end peut améliorer l’expérience utilisateur, mais ne remplace jamais les contrôles serveur.

---

## 17. Tests et validation

Chaque évolution doit inclure les tests adaptés à son niveau de risque.

Exemples :

```text
lint
formatage
tests unitaires
tests de cas d’usage
tests d’intégration
tests API
tests de sécurité
tests de permissions
tests de migration
tests end-to-end
tests manuels ciblés
smoke tests de déploiement
```

Les tests doivent représenter des usages métier réels.

Tester notamment :

- droits insuffisants ;
- données invalides ;
- doublons ;
- erreurs réseau ;
- erreurs d’intégration ;
- données absentes ;
- restaurations ;
- migrations ;
- concurrence ;
- compatibilité entre front-end et back-end.

Les tests du domaine et des cas d’usage ne doivent pas nécessiter de démarrer l’application complète.

Un lot n’est pas terminé sans :

- tests exécutés ;
- résultat communiqué ;
- échecs expliqués ;
- risques résiduels identifiés ;
- mémoire projet mise à jour.

Ne jamais prétendre qu’un test a été exécuté s’il ne l’a pas été.

---

## 18. Documentation, commentaires et lisibilité du code

L’intégralité du code doit être documentée en français de manière utile.

Cela signifie que chaque élément non trivial doit être compréhensible en français : rôle des fichiers, responsabilité des classes, comportement des fonctions, règles métier, décisions délicates, effets de bord, limites et contrats importants.

Les noms techniques standards peuvent rester dans la langue naturelle de l’écosystème, souvent l’anglais, si cela améliore la cohérence du code :

```text
UserRepository
CreateOrderUseCase
validate_email
build_invoice_pdf
```

Leur responsabilité doit toutefois être expliquée en français.

### 18.1 Règle générale

L’objectif n’est pas de commenter chaque ligne évidente.

L’objectif est qu’un humain ou un nouvel agent IA puisse comprendre sans deviner :

- ce que fait le code ;
- pourquoi il existe ;
- les données qu’il manipule ;
- les règles métier qu’il applique ;
- ses préconditions ;
- ses effets de bord ;
- les erreurs importantes ;
- ses dépendances externes ;
- ses limitations connues.

### 18.2 Fichiers et modules

Chaque fichier non trivial doit commencer par une documentation en français précisant, lorsque pertinent :

```text
Rôle du fichier :
Couche architecturale :
Module métier concerné :
Responsabilités :
Dépendances importantes :
Effets de bord :
Fichiers ou contrats liés :
```

### 18.3 Classes, fonctions et méthodes

Toute classe, fonction ou méthode non triviale doit avoir une docstring ou un commentaire structurant en français indiquant :

- son objectif ;
- les paramètres importants ;
- la valeur retournée ;
- les règles métier appliquées ;
- les effets de bord ;
- les erreurs ou exceptions importantes ;
- les préconditions ;
- les limites éventuelles.

Les petites fonctions évidentes n’exigent pas de commentaire artificiel, à condition que leur nom, leurs types et leur contexte rendent leur rôle incontestable.

### 18.4 Logique métier et opérations sensibles

Toute logique métier complexe doit être expliquée en français avant ou au plus près du code.

Toute opération ayant un effet de bord doit être explicitement documentée, notamment :

- écriture ou suppression en base de données ;
- transaction ;
- appel API externe ;
- envoi d’e-mail ;
- génération de document ;
- génération de QR code ;
- écriture de fichier ;
- synchronisation ;
- tâche planifiée ;
- modification de statut ;
- migration ;
- opération de sécurité ;
- traitement asynchrone.

Les commentaires doivent expliquer la raison métier ou technique, pas paraphraser une instruction évidente.

À éviter :

```python
# Incrémente le compteur de 1.
count += 1
```

À privilégier :

```python
# Le total inclut les éléments archivés pour rester cohérent avec les exports historiques.
count += 1
```

### 18.5 Front-end

Les fichiers front-end doivent aussi être documentés en français.

Chaque composant, script, template ou feuille de style structurante doit expliquer, lorsque nécessaire :

- la page ou fonctionnalité concernée ;
- les interactions gérées ;
- les appels API utilisés ;
- les données attendues ;
- les états d’erreur ;
- les contraintes d’accessibilité ;
- les éléments liés à des contrats back-end ;
- les parties à ne pas modifier sans vérifier les dépendances.

### 18.6 Mise à jour obligatoire

Toute modification non triviale impose de mettre à jour, lorsque nécessaire :

- les docstrings ;
- les commentaires métier ;
- la documentation de module ;
- les contrats API ou UI ;
- les tests ;
- `docs/ai/PROJECT_MEMORY.md`.

Un lot n’est pas terminé tant que le code modifié n’est pas compréhensible en français par une personne externe au projet.



### 18.7 Code historique et couverture documentaire

L’objectif final est que l’intégralité du code actif soit compréhensible grâce à une documentation utile en français.

Pour un projet existant, cette mise en conformité se fait progressivement :

1. documenter immédiatement tout code non trivial créé ou modifié ;
2. documenter les modules critiques utilisés par la mission ;
3. ajouter dans `PROJECT_MEMORY.md` les zones historiques encore insuffisamment documentées ;
4. planifier une dette documentaire ciblée lorsque la compréhension ou la sécurité l’exige.

Ne pas lancer une réécriture massive de commentaires sur l’ensemble du dépôt sans plan, tests et vérification des effets de bord. La documentation ne doit pas être une excuse pour modifier accidentellement du code fonctionnel.


---

## 19. Git et gestion des changements

Les changements doivent être petits, ciblés, testables et réversibles.

Préfixes recommandés :

```text
feat:
fix:
refactor:
test:
security:
migration:
infra:
docs:
chore:
```

Éviter les commits mélangeant sans raison :

- refonte visuelle ;
- migration de base ;
- sécurité ;
- logique métier ;
- dépendances ;
- infrastructure ;
- suppression massive ;
- changement de contrat API.

Avant toute suppression ou gros déplacement, identifier :

- les dépendances ;
- les imports ;
- les routes ;
- les tests ;
- les scripts ;
- les tâches automatisées ;
- les usages front-end ;
- les contrats externes.

---

## 20. Plan d’exécution obligatoire

Pour toute mission significative, l’agent propose un plan découpé en lots.

Chaque lot doit contenir :

```text
Objectif :
Périmètre :
Fichiers concernés :
Risques :
Hypothèses :
Modifications prévues :
Tests prévus :
Critères de réussite :
Plan de retour arrière :
```

Ordre recommandé :

1. lecture des règles et de la mémoire projet ;
2. vérification ciblée de l’état réel ;
3. audit ;
4. sécurisation ;
5. tests de caractérisation si nécessaire ;
6. correction ou évolution ciblée ;
7. refactorisation progressive ;
8. validation ;
9. mise à jour de la mémoire ;
10. compaction du contexte si nécessaire ;
11. bilan final.

Ne pas faire une refonte globale avant d’avoir sécurisé et testé les comportements existants.

---

## 21. Compte rendu final obligatoire

À la fin d’un lot, fournir :

```text
Objectif réalisé :
Résumé des changements :
Fichiers créés :
Fichiers modifiés :
Fichiers supprimés :
Contrats impactés :
Migrations :
Tests exécutés :
Résultats :
Risques restants :
Dette technique identifiée :
Plan de retour arrière :
Documentation et commentaires français mis à jour :
Mise à jour de PROJECT_MEMORY.md :
Niveau de confiance final :
```

Le compte rendu doit être factuel.

Ne pas présenter comme terminé un élément :

- non testé ;
- non analysé ;
- non déployé ;
- non compatible ;
- dépendant d’une validation utilisateur ;
- bloqué par une information manquante.

---

## 22. Règle finale de simplicité

Avant d’ajouter une abstraction, une dépendance, un pattern, un service, une couche ou un fichier, répondre à ces questions :

1. Quel problème concret est résolu ?
2. Quelle complexité est évitée ou réduite ?
3. Pourquoi une solution plus simple ne suffit-elle pas ?
4. Comment la solution sera-t-elle testée ?
5. Quel est son impact sur le front-end, le back-end et les contrats ?
6. Comment revenir en arrière ?
7. Cette décision restera-t-elle compréhensible dans six mois ?
8. Le fichier mémoire projet permettra-t-il à un autre agent de reprendre ce travail sans rescanner le dépôt ?

Une solution est retenue uniquement si elle améliore réellement au moins un des critères suivants :

- lisibilité ;
- sécurité ;
- stabilité ;
- testabilité ;
- performance ;
- évolutivité ;
- maintenabilité ;
- expérience utilisateur ;
- capacité de restauration.
