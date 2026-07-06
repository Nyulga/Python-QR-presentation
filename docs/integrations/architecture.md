# Architecture du futur Hub d'intégrations APSYS QR

> Statut : **préparation dormante** (v2.57.0). La première release de
> production ne contient **aucun connecteur réel** — ce document décrit la
> cible pour les missions futures, et les règles déjà verrouillées aujourd'hui.

## 1. Principe du hub

APSYS QR devra échanger avec des services externes (TopBox, Avery,
transporteurs, ERP/CRM, outils atelier). Plutôt que de disperser des appels
HTTP dans les routes et services métier, **toutes les intégrations passeront
par un hub unique** : le module `app/integrations`, organisé en Ports &
Adapters.

- Le **cœur métier APSYS** (OF, QC, stock, bundles, expéditions, fiches)
  exprime ses besoins via des **ports** (contrats Python purs).
- Chaque fournisseur possède son **adapter** isolé en
  `app/integrations/infrastructure/`, seul endroit qui connaît son API,
  son format et ses bizarreries (avec son **mapper** dédié).
- Le **bootstrap** (`app/integrations/bootstrap.py`) est la racine de
  composition : il choisit l'implémentation selon la configuration
  (`APSYS_INTEGRATIONS_ENABLED`, `APSYS_TOPBOX_*`, `APSYS_AVERY_*`).

## 2. Séparation cœur / worker futur / gateway futur

Trois zones d'exécution distinctes sont prévues (une seule existe aujourd'hui) :

| Zone | Rôle | Statut |
|---|---|---|
| **Cœur APSYS** (conteneurs actuels) | métier, web intranet, API mobile, miroir public | en production |
| **Worker d'intégration** (futur) | exécuter les échanges sortants (poll, push, retries) hors du processus web | n'existe pas — `APSYS_INTEGRATION_WORKER_ENABLED=false` |
| **Gateway webhook** (futur) | recevoir les rappels entrants d'un fournisseur, si un webhook est imposé | n'existe pas — `APSYS_INTEGRATION_GATEWAY_ENABLED=false` |

Le processus web ne fera **jamais** d'appel fournisseur bloquant dans une
requête utilisateur : les échanges passeront par le worker.

## 3. Règles non négociables (déjà en vigueur)

1. **Les fournisseurs externes ne touchent jamais directement MariaDB** —
   ni la base principale, ni le miroir public. Toute donnée entrante passe
   par les cas d'usage APSYS (validation, permissions, audit).
2. **Le cœur métier APSYS ne dépend jamais de TopBox, Avery ni de HTTP** :
   `app/domain` et les services métier ignorent l'existence des fournisseurs ;
   seuls les adapters du hub connaissent les APIs externes. Un test
   d'architecture l'impose pour `app/integrations/domain` et
   `app/integrations/application`.
3. **Tout est désactivé par défaut** : sans variable d'environnement
   explicite, le hub est inerte (aucun DNS, aucun HTTP, aucun secret requis).

## 4. Flux entrant / flux sortant

- **Sortant (APSYS → fournisseur)** : voie privilégiée. Le futur worker lira
  un **Outbox** (file d'événements métier à publier), appellera l'adapter du
  fournisseur, journalisera le résultat et rejouera en cas d'échec.
- **Entrant (fournisseur → APSYS)** : voie exceptionnelle, uniquement si le
  fournisseur impose un webhook. La future gateway déposera les messages dans
  un **Inbox** (validation de signature, anti-rejeu), et un traitement APSYS
  les consommera — jamais d'écriture métier directe depuis la gateway.

## 5. Inbox / Outbox — phase future

Les tables `integration_inbox` / `integration_outbox` **n'existent pas** dans
cette release (aucune migration). Elles seront créées par la mission Hub via
Alembic (source de vérité du schéma), avec : idempotence par clé de message,
horodatage, statut de traitement, nombre de tentatives et trace d'erreur.

## 6. Ce que la première release contient exactement

- les drapeaux de configuration (tous à `false`/`disabled`) documentés dans
  `.env.example` ;
- le module dormant `app/integrations` (enums, exceptions, port de statut,
  `DisabledProviderAdapter`, bootstrap) — branché sur aucun flux ;
- cette documentation ;
- les tests qui verrouillent l'absence totale d'activité réseau.

Rien d'autre. Tout ajout (connecteur, worker, gateway, Inbox/Outbox,
migration) exige une mission dédiée.
