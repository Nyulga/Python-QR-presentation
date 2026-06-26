# Déploiement du CMS interne Directus (module isolé)

> Module **séparé et réversible**. L'application QR / Innled QR (FastAPI) n'est pas
> modifiée dans son fonctionnement et **ne dépend pas** de Directus au runtime.
> `docker compose -f docker-compose.directus.yml down` retire tout le module sans
> impacter l'app QR.

---

## 1. Objectif de l'intégration

Ajouter **Directus** comme CMS interne lourd, à côté de l'application QR existante,
pour préparer (plus tard) une gestion de contenus : widgets dashboard, textes UI,
modèles de fiches publiques, étapes qualité, pages internes…

Principe directeur : **sécurité, séparation, réversibilité**. Au démarrage, le but
est seulement de :

1. Lancer Directus à côté de l'app QR.
2. Accéder à son interface admin en LAN.
3. Préparer des collections CMS internes (voir `DIRECTUS_CMS_COLLECTIONS.md`).
4. (Option) Afficher un lien « CMS interne » dans le menu superadmin de l'app QR.
5. **Aucune synchronisation automatique** avec la base métier au début.

### Règles absolues respectées

- ❌ Jamais de modification des tables métier existantes.
- ❌ Jamais de connexion de Directus à la base principale de production.
- ❌ Jamais d'utilisateur SQL Directus ayant accès aux bases métier (QR / QC / SAV / miroir).
- ❌ Jamais de migration destructive, ni suppression/renommage de colonne.
- ❌ Jamais de remplacement de l'authentification actuelle.
- ✅ Seule modification applicative : un **lien de menu optionnel** superadmin
  (désactivé par défaut, voir §4 et §9).

---

## 2. Architecture séparée

| Élément              | Application QR (existant)        | Module Directus (nouveau)                     |
|----------------------|----------------------------------|-----------------------------------------------|
| Compose              | `docker-compose.yml`             | `docker-compose.directus.yml`                 |
| Variables d'env      | `.env`                           | `.env.directus` (non versionné)               |
| Conteneur app        | `apsys-qr-app`                   | `apsys-directus`                              |
| Conteneur base       | `apsys-qr-db`                    | `apsys-directus-db`                           |
| Base de données      | base métier QR                   | `apsys_directus_cms` (dédiée)                  |
| Utilisateur SQL      | utilisateur métier               | `apsys_directus_user` (dédié, isolé)          |
| Données persistantes | volumes `db-data`, `app-backups` | binds `./directus/{db,uploads,extensions}`    |
| Réseau Docker        | réseau de l'app QR               | `apsys_directus_net` (séparé)                 |
| Port exposé          | 8000 (intranet), 8081 (public)   | 8055 (LAN uniquement)                          |

Les deux mondes ne partagent **ni base, ni utilisateur SQL, ni volume, ni réseau**.

---

## 3. Schéma des conteneurs

```
┌─────────────────────────── NAS Synology ───────────────────────────┐
│                                                                     │
│  App QR (inchangée)                Module Directus (isolé)          │
│  ┌───────────────┐                 ┌───────────────────────────┐    │
│  │ apsys-qr-app  │  :8000 LAN      │ apsys-directus   :8055 LAN │    │
│  │ apsys-qr-db   │                 │ apsys-directus-db (privé)  │    │
│  └───────┬───────┘                 └─────────────┬─────────────┘    │
│          │ réseau app QR                         │ apsys_directus_net│
│     base métier QR/QC/SAV               base apsys_directus_cms      │
│     (AUCUN accès depuis Directus)        (AUCUN accès vers la base   │
│                                           métier)                    │
└─────────────────────────────────────────────────────────────────────┘

Si apsys-directus est arrêté, l'app QR continue de fonctionner normalement.
```

---

## 4. Variables d'environnement

### Module Directus — `.env.directus`

Copier le modèle puis renseigner des secrets forts :

```bash
cp .env.directus.example .env.directus
# éditer .env.directus et remplacer toutes les valeurs CHANGE_ME
```

| Variable                     | Rôle                                              |
|------------------------------|---------------------------------------------------|
| `DIRECTUS_ADMIN_EMAIL`       | Compte admin créé au 1er démarrage                |
| `DIRECTUS_ADMIN_PASSWORD`    | Mot de passe admin (fort)                         |
| `DIRECTUS_DB_NAME`           | Base dédiée (`apsys_directus_cms`)                |
| `DIRECTUS_DB_USER`           | Utilisateur SQL dédié (`apsys_directus_user`)     |
| `DIRECTUS_DB_PASSWORD`       | Mot de passe de l'utilisateur dédié               |
| `DIRECTUS_DB_ROOT_PASSWORD`  | Mot de passe root de la base Directus dédiée      |
| `DIRECTUS_SECRET`            | Secret applicatif (`openssl rand -hex 32`)        |
| `DIRECTUS_KEY`               | Clé applicative (`openssl rand -hex 32`)          |
| `DIRECTUS_PUBLIC_URL`        | `http://IP_DU_NAS:8055` (jamais un domaine public)|
| `DIRECTUS_BIND_ADDR`         | `0.0.0.0` ou IP LAN du NAS pour restreindre       |
| `DIRECTUS_TZ`                | Fuseau (`Europe/Paris`)                           |

### App QR — lien de menu optionnel (facultatif)

Pour afficher l'entrée « CMS interne » (superadmin uniquement), ajouter dans le
`.env` **de l'app QR** :

```
DIRECTUS_ADMIN_URL=http://IP_DU_NAS:8055
```

- Si la variable est **absente ou vide**, **aucun lien** n'apparaît : impact nul.
- Le lien ouvre Directus dans un **nouvel onglet**. L'app QR ne fait **aucun appel
  API** vers Directus ; elle ne fait qu'afficher l'URL.

> Version Directus : voir §13. La doc officielle recommande de **piner** une
> version (jamais `:latest`). Branche stable actuelle : **11.x**. Remplacer
> `directus/directus:VERSION_A_VALIDER` dans `docker-compose.directus.yml` par le
> dernier patch 11.x validé sur https://hub.docker.com/r/directus/directus/tags
> (exemple récent : `11.17.0`). Pin mineur accepté : `directus/directus:11`.

---

## 5. Commandes de démarrage

Depuis le dossier du projet (là où se trouve `docker-compose.directus.yml`) :

```bash
cp .env.directus.example .env.directus      # 1) créer le fichier d'env
# 2) éditer .env.directus : remplacer tous les CHANGE_ME
docker compose -f docker-compose.directus.yml --env-file .env.directus up -d
docker compose -f docker-compose.directus.yml ps
docker logs -f apsys-directus               # suivre l'initialisation
```

Accès admin : `http://IP_DU_NAS:8055` (identifiants = `DIRECTUS_ADMIN_EMAIL` /
`DIRECTUS_ADMIN_PASSWORD`).

### 5.1 Amorçage automatique du CMS

Une fois Directus démarré et sain, créer les collections CMS APSYS sans passer par
l'interface manuelle :

```bash
docker exec apsys-directus node /directus/extensions/bootstrap-cms.mjs
```

Le script utilise le compte admin déjà présent dans l'environnement du conteneur
Directus. Il crée uniquement ce qui manque :

- dossier `cms_apsys`
- collections `cms_dashboard_widgets`, `cms_ui_texts`,
  `cms_product_form_fields`, `cms_quality_steps`, `cms_internal_pages`,
  `cms_public_product_templates`, `cms_public_bundle_templates`,
  `cms_logistics_scan_rules`
- quelques données de départ pour voir immédiatement le CMS dans Directus

Relancer le script est possible : les collections/champs existants sont conservés
et les lignes de départ ne sont pas doublées.

---

## 6. Commandes d'arrêt

```bash
# Arrêt en conservant les données (base, uploads, extensions) :
docker compose -f docker-compose.directus.yml down

# Vérifier l'utilisation des ressources :
docker stats apsys-directus apsys-directus-db
```

---

## 7. Commandes de rollback (réversibilité totale)

```bash
# A) Retirer le module Directus (l'app QR n'est pas affectée) :
docker compose -f docker-compose.directus.yml down

# B) Retirer aussi TOUTES les données du CMS (irréversible pour le CMS) :
docker compose -f docker-compose.directus.yml down -v
rm -rf ./directus/db ./directus/uploads/* ./directus/extensions/*

# C) Retirer le lien de menu : supprimer DIRECTUS_ADMIN_URL du .env de l'app QR
#    puis recréer le conteneur de l'app QR :
docker compose up -d --force-recreate apsys-qr
```

> Après `down`, l'application QR continue de fonctionner **exactement comme avant**.
> Le code applicatif ajouté est purement additif (un lien masqué par défaut).

---

## 8. Méthode de sauvegarde

Le module stocke tout sous `./directus/` (bind mounts), ce qui rend la sauvegarde
simple. Sauvegarder **à froid** de préférence (Directus arrêté) :

```bash
docker compose -f docker-compose.directus.yml stop
tar czf directus-backup-$(date +%F).tar.gz directus/ .env.directus
docker compose -f docker-compose.directus.yml start
```

Sauvegarde logique de la base CMS uniquement (à chaud) :

```bash
docker exec apsys-directus-db sh -c \
  'mariadb-dump -uroot -p"$MARIADB_ROOT_PASSWORD" apsys_directus_cms' \
  > directus-cms-$(date +%F).sql
```

> Note MariaDB 11.4 : utiliser `mariadb-dump` (et non `mysqldump`).

---

## 9. Vérifier que l'app QR fonctionne toujours

```bash
# L'app QR répond indépendamment de Directus :
curl -s http://IP_DU_NAS:8000/health        # {"status":"ok",...}

# Arrêter Directus ne doit rien casser côté QR :
docker compose -f docker-compose.directus.yml down
curl -s http://IP_DU_NAS:8000/health        # toujours {"status":"ok",...}
```

Côté interface : se connecter à l'intranet QR, vérifier que les fiches produits,
QR, contrôle qualité, etc. fonctionnent. Le lien « CMS interne » n'apparaît que
pour un superadmin **et** seulement si `DIRECTUS_ADMIN_URL` est défini.

---

## 10. Vérifier que Directus n'a pas accès à la base métier

```bash
# 1) Directus pointe bien sur sa base dédiée :
docker exec apsys-directus printenv DB_HOST DB_DATABASE DB_USER
#    -> directus-db / apsys_directus_cms / apsys_directus_user

# 2) Le conteneur Directus ne voit PAS la base métier (réseaux séparés) :
docker exec apsys-directus sh -c "getent hosts apsys-qr-db || echo 'base metier injoignable (OK)'"

# 3) L'utilisateur SQL dédié n'existe que sur la base Directus dédiée et n'a aucun
#    droit ailleurs (serveur MariaDB physiquement distinct) :
docker exec apsys-directus-db sh -c \
  'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" -e "SHOW GRANTS FOR \"apsys_directus_user\"@\"%\";"'
#    -> droits limités à apsys_directus_cms.*
```

---

## 11. Vérifier que la télémétrie / IA / MCP sont désactivés

```bash
docker exec apsys-directus printenv \
  TELEMETRY AI_ENABLED MCP_ENABLED MCP_OAUTH_ENABLED \
  AI_TELEMETRY_ENABLED AI_TELEMETRY_RECORD_IO
# Tout doit afficher : false
```

Non configurés volontairement (donc inactifs) : OpenAI, Anthropic, Gemini,
Langfuse, Braintrust, MCP, webhooks externes, analytics externes, email externe,
SSO externe, Directus Cloud, marketplace externe, `LICENSE_KEY` en ligne.

---

## 12. Limiter les sorties Internet du conteneur (Synology) — procédure prudente

> **Aucune règle iptables n'est appliquée automatiquement.** Ci-dessous des
> méthodes **documentées** à appliquer manuellement, par ordre de prudence. Tester
> après chaque changement que `http://IP_DU_NAS:8055` reste accessible en LAN.

**Niveau 0 — déjà en place (au niveau applicatif).** `TELEMETRY=false`,
`AI_ENABLED=false`, `MCP_ENABLED=false`, aucune intégration externe configurée :
Directus n'envoie pas de données. C'est la première ligne de défense.

**Niveau 1 — ne jamais exposer le port (recommandé, sans risque).**
- Sur le routeur : **aucune redirection (port-forwarding)** du port 8055.
- Synology · Panneau de configuration → Sécurité → Pare-feu : créer une règle
  **autorisant 8055 uniquement depuis le sous-réseau LAN** (ex. `192.168.1.0/24`)
  et **refusant** le reste. Cela contrôle les **entrées**.
- Pour un accès distant : passer par **VPN** (Synology VPN Server), pas par une
  ouverture Internet.

**Niveau 2 — bloquer les sorties Internet du conteneur (optionnel, à tester).**
Docker permet un réseau **sans accès Internet** tout en conservant le port publié
en LAN. Dans `docker-compose.directus.yml`, décommenter `internal: true` sous le
réseau `apsys_directus_net`, puis :

```bash
docker compose -f docker-compose.directus.yml up -d
# TEST 1 — l'accès LAN fonctionne toujours :
curl -s -o /dev/null -w "%{http_code}\n" http://IP_DU_NAS:8055/server/ping   # 200
# TEST 2 — le conteneur n'a plus de sortie Internet :
docker exec apsys-directus sh -c "wget -q -T5 -O- https://directus.io >/dev/null && echo 'SORTIE INTERNET ACTIVE' || echo 'sortie Internet bloquee (OK)'"
```

> Effets attendus de `internal: true` : plus de marketplace d'extensions en ligne,
> plus de vérification de mise à jour, plus d'email/webhook sortant — ce qui est
> précisément le comportement « no data out » recherché. Le **pull de l'image**
> reste possible (réalisé par le démon Docker, pas par le conteneur). Si l'accès
> LAN au 8055 ne fonctionne plus après ce changement, recommenter `internal: true`
> et relancer : on retombe sur le Niveau 1.

**Niveau 3 — pare-feu de sortie au routeur (avancé).** Bloquer au routeur les
flux sortants de l'IP du NAS vers des domaines de télémétrie connus. À réserver à
un admin réseau ; non nécessaire si Niveaux 0–1 sont en place.

---

## 13. Plan d'évolution vers une synchronisation contrôlée

Évolutions possibles, **toujours dans le sens Directus → app**, sans jamais donner
à Directus un accès en écriture à la base métier :

1. **Phase actuelle** : Directus isolé, collections CMS préparées (voir
   `DIRECTUS_CMS_COLLECTIONS.md`), aucune synchro.
2. **Lecture contrôlée** : l'app QR lit l'API REST de Directus (en lecture seule,
   token à portée limitée) pour des contenus non critiques (textes UI, widgets
   dashboard). Mise en cache côté app ; si Directus est down, l'app garde ses
   valeurs par défaut.
3. **Export validé** : un script d'export ponctuel (déclenché manuellement,
   jamais automatique au début) recopie des contenus Directus validés vers des
   tables **dédiées** de l'app (jamais les tables métier existantes).
4. **Jamais** : accès SQL direct de Directus aux bases métier, écriture de
   Directus vers QR/QC/SAV, migration destructive.

> Choisir une version Directus pinée et la faire évoluer **délibérément** (lire le
> changelog Directus avant toute montée de version).
