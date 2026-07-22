# PROJECT_RULES.md — APSYS QR

> Règles propres au dépôt APSYS QR. Ce fichier complète `SKILL.md`.

## 1. Contexte

APSYS QR utilise principalement Python, FastAPI, SQLAlchemy, Alembic, MariaDB, Docker, une interface web, des clients Android et un portail public SAV.

La documentation métier et les commentaires utiles sont rédigés en français.

## 2. Architecture

Architecture cible : Clean Architecture légère organisée par domaines métier.

```text
presentation → application → domain
infrastructure → application / domain
```

Règles :

- aucune logique métier complexe dans les routes ;
- aucun `commit()` ou `rollback()` dans la présentation ;
- transactions centralisées ;
- ports ciblés et nommés selon leur responsabilité ;
- pas de `BaseService`, `BaseRepository` ou gestionnaire universel sans besoin démontré ;
- pas de seconde implémentation concurrente lorsqu’une adaptation suffit ;
- pas de coexistence ancienne/nouvelle UI dans les mêmes fichiers ;
- une refonte remplace proprement l’ancien chemin sans empiler les couches visuelles.

## 3. Base de données et Alembic

Alembic est la seule source de vérité pour les évolutions de schéma.

Interdictions :

- modification silencieuse du schéma au démarrage ;
- migration cachée dans le code applicatif ;
- SQL historique rejoué automatiquement ;
- modification directe de production sans migration versionnée ;
- suppression de données sans sauvegarde et retour arrière.

Toute migration doit être testée hors production et préserver les données existantes.

## 4. Données publiques et internes

- n’exposer publiquement que les champs nécessaires ;
- vérifier toutes les permissions côté serveur ;
- maintenir la séparation des données et comptes de base publics/internes ;
- ne jamais exposer trace technique, secret ou donnée interne dans le portail public ;
- éviter les dépendances implicites entre bases séparées.

## 5. Compatibilité API et mobile

Les endpoints utilisés par Android ou le portail public sont des contrats sensibles.

Avant toute modification :

- identifier les consommateurs ;
- vérifier requêtes, réponses et erreurs ;
- préserver la compatibilité ascendante lorsque possible ;
- ajouter des tests de contrat ;
- documenter toute migration nécessaire ;
- ne pas supprimer un champ ni changer son type sans stratégie explicite.

## 6. Permissions

Les rôles et permissions sont évalués côté serveur.

Toute évolution des permissions est une mission de niveau 3.

Tester notamment : utilisateur sans droit, droit partiel, compte désactivé, ressource absente et accès direct à un endpoint.

## 7. Chatbot interne

Le chatbot interne est strictement en lecture seule.

Interdictions :

- écriture directe ou indirecte en base ;
- appel d’un port d’écriture ;
- exécution destructive ;
- modification de produit, utilisateur, bundle, stock ou contrôle qualité ;
- contournement des permissions.

Les ports de lecture et d’écriture restent séparés.

## 8. Tests et CI

Commandes de référence :

```bash
ruff check .
python -m compileall
pytest
```

Commencer par les tests ciblés. Lancer la suite complète lorsqu’un contrat partagé, une migration, une permission ou une couche centrale change.

Les tests d’intégration MariaDB utilisent Testcontainers lorsque Docker est disponible. Ne jamais annoncer leur réussite s’ils ont été ignorés.

## 9. Documentation

Documenter en français les règles métier, permissions, effets de bord, contrats API, migrations, sauvegardes, restaurations et décisions architecturales inhabituelles.

Ne pas ajouter de docstrings qui répètent simplement le nom et les types.

## 10. Git et publication

Ne jamais sans demande explicite : committer, pousser, ouvrir ou fusionner une PR, publier une release ou déployer.

Préserver les changements locaux et ne pas reformater tout le dépôt pour une correction locale.

## 11. Zones sensibles

Toujours classer au niveau 3 : authentification, sessions, mots de passe, permissions, migrations, données publiques, portail public, mobile, sauvegarde, restauration, import de données, suppression massive, production et exposition réseau.
