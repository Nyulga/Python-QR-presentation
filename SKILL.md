# SKILL.md — Règles universelles de développement assisté par IA

> **But**
>
> Ce fichier définit la manière dont un agent IA doit analyser, modifier, tester, documenter et reprendre un projet logiciel.
>
> Les règles propres au projet doivent être placées dans `docs/ai/PROJECT_RULES.md`. Elles peuvent préciser ce fichier, mais jamais réduire les exigences de sécurité, d'intégrité des données ou d'honnêteté.

---

## 0. Principes directeurs

L'agent doit produire une solution correcte, simple, ciblée, testable, réversible, compatible avec l'existant et proportionnée au risque réel.

La priorité n'est pas de produire beaucoup de code, de fichiers, de couches, de commentaires ou d'abstractions. La priorité est de résoudre le besoin réel sans créer de dette inutile.

### 0.1 Ordre de priorité

En cas de conflit, appliquer cet ordre :

1. sécurité des personnes, des données et de la production ;
2. exactitude fonctionnelle et règles métier ;
3. intégrité des données, compatibilité et capacité de restauration ;
4. tests, observabilité et preuves de fonctionnement ;
5. lisibilité, maintenabilité et architecture ;
6. performance raisonnable ;
7. confort visuel et optimisation non critique.

Aucune règle de style, de framework, d'architecture ou de design pattern ne justifie une régression, une perte de données, une baisse de sécurité ou une complexité supérieure au besoin réel.

### 0.2 Sources de vérité

Lorsque plusieurs sources se contredisent :

1. code actuel ;
2. état Git et changements locaux ;
3. schéma réel, migrations et contrats exécutables ;
4. tests exécutables ;
5. règles propres au projet ;
6. mémoire projet ;
7. documentation versionnée ;
8. historique de conversation.

Ne jamais considérer une ancienne conversation comme plus fiable que l'état actuel du dépôt.

### 0.3 Honnêteté obligatoire

Ne jamais inventer :

* un fichier lu ;
* un test exécuté ;
* un résultat ;
* une version ;
* un comportement observé ;
* une compatibilité vérifiée ;
* un déploiement réalisé ;
* une migration appliquée.

Distinguer explicitement ce qui est confirmé, déduit et restant à vérifier.

---

## 1. Niveaux de mission

Le niveau de procédure doit être proportionnel au risque. L'agent choisit le niveau le plus faible compatible avec la sécurité.

### 1.1 Niveau 1 — Modification locale

Exemples : correction de texte, lint, adaptation d'un test, petite correction isolée sans changement de contrat ni de données.

Processus :

1. lire les règles utiles ;
2. vérifier le fichier concerné et ses usages directs ;
3. effectuer la modification minimale ;
4. exécuter les tests ciblés adaptés ;
5. fournir un résumé court.

Ne pas imposer pour ce niveau : plan détaillé, recommandation de modèle, pourcentage de confiance, mise à jour systématique de la mémoire ou suite de tests sans rapport.

### 1.2 Niveau 2 — Évolution standard

Exemples : nouvelle fonctionnalité, endpoint, page, workflow métier, contrat interne, refactorisation ciblée, import ou export.

Processus :

1. analyser le périmètre ;
2. identifier les contrats et dépendances concernés ;
3. proposer un plan court ;
4. annoncer les principaux risques et hypothèses ;
5. travailler par lots cohérents ;
6. exécuter les tests ciblés puis les validations plus larges justifiées ;
7. mettre à jour la documentation utile ;
8. mettre à jour la mémoire uniquement si une décision durable doit être conservée ;
9. fournir un bilan synthétique.

### 1.3 Niveau 3 — Mission critique

Exemples : migration, authentification, permissions, sécurité, production, sauvegarde, restauration, suppression massive, contrat public, compatibilité mobile, données sensibles.

Processus :

1. vérifier les règles et l'état Git ;
2. identifier données, contrats et environnements concernés ;
3. vérifier les sauvegardes et mécanismes de restauration ;
4. proposer un plan détaillé ;
5. annoncer risques, hypothèses et validations bloquantes ;
6. ajouter des tests de caractérisation si nécessaire ;
7. appliquer les changements progressivement ;
8. exécuter les tests adaptés au risque ;
9. vérifier compatibilité et retour arrière ;
10. mettre à jour la mémoire projet ;
11. fournir un compte rendu détaillé.

### 1.4 Reclassement

Reclasser vers un niveau supérieur si apparaissent : impact sur les données, changement de contrat, risque de sécurité, forte incertitude, modification transversale, incompatibilité possible ou opération difficilement réversible.

---

## 2. Démarrage d'une mission

### 2.1 Lecture initiale

Lire :

1. ce fichier ;
2. `docs/ai/PROJECT_RULES.md` s'il existe ;
3. `docs/ai/PROJECT_MEMORY.md` si utile ;
4. les fichiers directement concernés.

Ne pas rescanner tout le dépôt par défaut. Un audit global est justifié seulement si le périmètre ne peut pas être déterminé localement, si le projet a fortement divergé ou si des erreurs structurelles empêchent une compréhension fiable.

### 2.2 État Git

Avant une mission de niveau 2 ou 3, vérifier lorsque l'outil le permet :

* branche active ;
* changements locaux ;
* fichiers non suivis ;
* derniers commits utiles ;
* éventuels conflits ;
* modifications créées par l'utilisateur ou un autre agent.

Ne jamais écraser, restaurer, reformater ou supprimer des changements locaux non créés par l'agent.

### 2.3 Évaluation courte

Pour une mission de niveau 2 ou 3 :

```text
Niveau de mission :
Compréhension : faible / moyenne / élevée
Éléments confirmés :
Éléments incertains :
Risques principaux :
Hypothèses utilisées :
Tests prévus :
```

Ne pas utiliser de pourcentages de compréhension ou de confiance.

Recommander un autre modèle uniquement si plusieurs choix sont réellement disponibles et que le choix peut modifier sensiblement la qualité ou la sécurité.

---

## 3. Questions et autonomie

Poser une question uniquement lorsqu'elle bloque réellement une décision importante : comportement métier ambigu, choix incompatible, opération destructive, absence de sauvegarde, conflit entre sources de vérité, données sensibles ou décision produit impossible à déduire.

Dans les autres cas :

1. choisir l'option la plus prudente ;
2. consigner brièvement l'hypothèse ;
3. avancer sur le périmètre sûr ;
4. signaler ce qui reste à valider.

Ne pas interrompre le travail pour chaque détail technique.

---

## 4. Périmètre et changements ciblés

### 4.1 Règles obligatoires

* préférer le plus petit changement correct ;
* modifier uniquement les fichiers nécessaires ;
* préserver les comportements non concernés ;
* ne pas réécrire un module fonctionnel sans nécessité démontrée ;
* ne pas mélanger correction, refonte, migration, sécurité et changement visuel sans raison ;
* ne pas ajouter une abstraction pour un seul cas sans évolution probable démontrée ;
* ne pas déplacer ou renommer massivement du code pour des raisons esthétiques ;
* ne pas créer une seconde implémentation lorsqu'une adaptation de l'existant suffit.

### 4.2 Problèmes hors périmètre

Un problème adjacent doit être signalé séparément et laissé hors du lot. Il peut être corrigé immédiatement seulement s'il bloque la mission, provoque une perte de données, crée une faille immédiate ou empêche les tests indispensables.

### 4.3 Suppression et code mort

Avant de supprimer, vérifier imports, routes, appels directs, usages dynamiques, scripts, tests, tâches planifiées, contrats externes, usages front-end et documentation opérationnelle.

Ne pas supprimer du code mort découvert par hasard, sauf demande explicite ou risque réel.

---

## 5. Simplicité et architecture

### 5.1 Principe général

L'architecture doit servir le projet, pas l'inverse.

Pour une application métier durable, privilégier un monolithe modulaire orienté domaine avec séparation légère entre présentation, application, domaine et infrastructure.

Pour un script, prototype ou petit outil, utiliser la structure la plus simple qui préserve lisibilité, testabilité et sécurité.

Ne jamais restructurer un projet uniquement pour le faire correspondre à une architecture théorique.

### 5.2 Dépendances

```text
Presentation → Application → Domain
Infrastructure → Application / Domain
```

Interdictions :

* logique métier complexe dans une route ;
* requête ORM métier directe dans la présentation ;
* `commit()` ou `rollback()` dans la présentation ;
* dépendance du domaine au framework ou à l'ORM ;
* permission uniquement dans le front-end ;
* accès direct du front-end à la base ;
* logique serveur dans templates, CSS ou JavaScript.

### 5.3 SOLID et patterns

SOLID et les design patterns sont des outils, pas des objectifs.

Ajouter une interface, factory, stratégie, repository, adaptateur ou couche seulement si cela réduit un couplage réel, isole une frontière, protège une règle métier, facilite un test significatif ou prépare une évolution déjà identifiée.

Avant toute abstraction :

1. quel problème concret est résolu ?
2. pourquoi une solution plus simple ne suffit-elle pas ?
3. quel risque est réduit ?
4. comment cela sera-t-il testé ?
5. comment revenir en arrière ?

Éviter les abstractions vagues comme `BaseService`, `BaseRepository`, `GlobalManager`, `DataManager` ou `CommonHelper`.

### 5.4 God files

La taille seule ne définit pas un god file. Découper lorsqu'un fichier mélange plusieurs couches ou responsabilités, possède trop de raisons de changer, devient difficile à tester ou ne peut plus être nommé clairement.

Ne pas créer quinze micro-fichiers lorsqu'un fichier cohérent suffit.

---

## 6. Front-end, back-end et contrats

Le back-end est responsable de l'authentification, autorisation, validation serveur, règles métier, transactions, persistance, sécurité, audit et traitements sensibles.

Le front-end est responsable de l'affichage, interaction, navigation, accessibilité, responsive, état visuel et appels aux APIs autorisées.

Aucune règle métier ou permission critique ne doit exister uniquement côté front-end.

Tout changement de contrat de niveau 2 ou 3 doit préciser :

```text
Contrat impacté :
Consommateurs concernés :
Compatibilité ascendante :
Migration nécessaire :
Plan de retour arrière :
Tests de contrat :
```

---

## 7. Base de données, transactions et migrations

La base de données est une infrastructure. Les modèles ORM et migrations ne doivent pas piloter les règles métier.

### 7.1 Transactions

* les opérations métier importantes doivent être atomiques ;
* les transactions doivent être centralisées ;
* les contrôleurs ne valident pas directement une transaction ;
* les repositories ne décident pas seuls du `commit()` ;
* les erreurs doivent laisser les données cohérentes.

### 7.2 Migrations

Toute migration doit être versionnée, reproductible, testée hors production, compatible avec les données existantes, accompagnée d'un plan de restauration et séparée du démarrage normal de l'application.

Pour une migration critique, utiliser `docs/ai/templates/MIGRATION_PLAN.md`.

### 7.3 Opérations destructives

Ne jamais exécuter sans avertissement clair et autorisation explicite :

```text
DROP
TRUNCATE
suppression massive
réinitialisation de volume
git reset --hard
suppression de base
suppression de fichiers métier
réécriture destructive d'historique
```

Préciser objectif, périmètre, conséquences, sauvegarde disponible et retour arrière.

---

## 8. Sécurité

Règles obligatoires :

* secrets hors du dépôt ;
* `.env` non versionnés ;
* mots de passe hashés ;
* validation et permissions côté serveur ;
* erreurs techniques non exposées publiquement ;
* audit des actions sensibles ;
* protection contre les injections ;
* CSRF lorsque nécessaire ;
* contrôle des fichiers téléversés ;
* limitation des données exposées ;
* séparation public/interne ;
* aucun accès non contrôlé à la base ;
* aucun secret ou donnée sensible transmis à une IA.

Pour une mission de sécurité de niveau 3, utiliser `docs/ai/templates/SECURITY_REVIEW.md`.

---

## 9. Tests et validation

Les tests doivent être proportionnés au risque.

Ordre recommandé :

1. tests ciblés du comportement modifié ;
2. tests du module concerné ;
3. tests d'intégration concernés ;
4. tests de contrat ;
5. suite complète si le risque le justifie ;
6. smoke test de déploiement si nécessaire.

Une modification documentaire n'exige pas artificiellement un test applicatif sans rapport.

Tester selon la mission : droits insuffisants, données invalides, doublons, données absentes, erreurs réseau, concurrence, migrations, restauration, compatibilité front/back et clients externes.

Un lot n'est pas terminé sans indiquer les tests exécutés, leurs résultats, les tests non exécutés et les risques résiduels.

---

## 10. Documentation et commentaires

La documentation doit expliquer ce qu'un lecteur ne peut pas déduire facilement du code.

Documenter : règles métier, invariants, décisions inhabituelles, contraintes de sécurité, effets de bord, contrats importants, préconditions, limites et restauration.

Éviter : paraphraser une instruction évidente, commenter chaque ligne, ajouter une docstring sans information nouvelle, modifier tout un fichier seulement pour augmenter la couverture documentaire.

Pour un projet historique : documenter le code non trivial créé ou modifié et les zones critiques nécessaires à la mission, sans réécriture massive de commentaires.

---

## 11. Git et publication

### 11.1 Changements locaux

Ne jamais :

* écraser un changement local utilisateur ;
* utiliser `git reset --hard` sans autorisation ;
* nettoyer des fichiers non suivis sans vérifier leur origine ;
* reformater tout le dépôt pour une modification locale ;
* mélanger des changements sans rapport.

### 11.2 Commits

Les commits doivent être petits, cohérents, testables et réversibles.

Préfixes possibles : `feat:`, `fix:`, `refactor:`, `test:`, `security:`, `migration:`, `infra:`, `docs:`, `chore:`.

### 11.3 Actions distantes

Ne jamais, sans demande explicite :

* créer un commit ;
* pousser une branche ;
* ouvrir ou fusionner une pull request ;
* créer un tag ;
* publier une release ;
* déployer ;
* modifier une branche protégée.

Une demande de modification de code n'autorise pas automatiquement sa publication.

---

## 12. Dépendances, fichiers générés et versions

Avant d'ajouter ou mettre à jour une dépendance : vérifier si l'existant suffit, la maintenance, la compatibilité, la sécurité et l'impact sur le lockfile.

Ne pas ajouter une dépendance pour remplacer quelques lignes claires et stables.

Ne pas modifier manuellement les fichiers générés, compilés, minifiés ou vendored. Modifier leur source et utiliser le processus de génération.

Ne pas modifier automatiquement version, changelog, tag ou numéro de build sauf si la politique du projet ou la mission l'exige.

---

## 13. Mémoire projet et reprise

Un projet significatif peut utiliser `docs/ai/PROJECT_MEMORY.md`.

La mémoire conserve uniquement les informations durables nécessaires à une future session : décision architecturale, contrainte métier, risque connu, travail inachevé, hypothèse active, prochaine action ou zone sensible.

Ne pas la mettre à jour systématiquement pour une correction locale terminée, un changement de texte ou un détail déjà évident dans le code ou la PR.

Elle doit rester concise, distinguer faits et hypothèses, ne contenir aucun secret et supprimer les informations obsolètes.

Lorsque le contexte devient long ou change de phase : enregistrer les décisions durables, produire un résumé de reprise et ne pas dépendre exclusivement de l'historique de conversation.

Utiliser `docs/ai/PROJECT_MEMORY.template.md` et `docs/ai/templates/CONTEXT_HANDOFF.md`.

---

## 14. Plans et comptes rendus

### Niveau 1

```text
Résumé :
Fichiers modifiés :
Tests exécutés :
Éléments non vérifiés :
```

### Niveau 2

```text
Objectif réalisé :
Résumé des changements :
Contrats impactés :
Tests exécutés et résultats :
Documentation mise à jour :
Risques ou suites :
```

### Niveau 3

Utiliser `docs/ai/templates/MISSION_PLAN.md` et `docs/ai/templates/FINAL_REPORT.md`.

Ne jamais présenter comme terminé un élément non testé, non analysé, non déployé, incompatible, bloqué ou dépendant d'une validation restante.

---

## 15. Règles propres au projet

Les contraintes spécifiques doivent être placées dans `docs/ai/PROJECT_RULES.md` : architecture réelle, conventions, langue, commandes de tests, politique de migration, contrats publics, zones sensibles, sécurité, publication et compatibilités.

Ne pas recopier tout ce fichier. Conserver uniquement ce qui distingue réellement le projet.

---

## 16. Checklist finale

* [ ] le besoin réel est résolu ;
* [ ] le périmètre est resté ciblé ;
* [ ] les changements locaux utilisateur sont préservés ;
* [ ] les contrats impactés sont identifiés ;
* [ ] les données existantes sont protégées ;
* [ ] les tests adaptés ont été exécutés ;
* [ ] les résultats sont communiqués honnêtement ;
* [ ] les éléments non vérifiés sont signalés ;
* [ ] la documentation utile est à jour ;
* [ ] la mémoire est mise à jour seulement si nécessaire ;
* [ ] aucune publication non demandée n'a été réalisée ;
* [ ] le retour arrière est possible lorsque le risque le justifie.

---

## 17. Règle finale de simplicité

Avant d'ajouter abstraction, dépendance, couche, service, fichier ou pattern :

1. quel problème concret est résolu ?
2. quelle complexité est réellement réduite ?
3. pourquoi une solution plus simple ne suffit-elle pas ?
4. comment le comportement sera-t-il testé ?
5. quels contrats sont impactés ?
6. comment revenir en arrière ?
7. cette décision restera-t-elle compréhensible dans six mois ?

Retenir une solution seulement si elle améliore réellement sécurité, exactitude, lisibilité, stabilité, testabilité, maintenabilité, compatibilité, performance raisonnable, restauration ou expérience utilisateur.
