# Principes de sécurité du futur Hub d'intégrations

> Statut : règles **contractuelles** pour toute mission d'intégration à venir.
> La release actuelle ne contient aucun connecteur : ces principes sont posés
> AVANT le premier échange réel, pour ne jamais être négociés après coup.

## 1. Exposition réseau

- **Aucun accès direct d'Internet vers l'intranet APSYS.** Le NAS Synology et
  les conteneurs intranet ne sont pas exposés pour les intégrations ; aucune
  redirection de port ni règle de pare-feu supplémentaire n'est ajoutée par le
  socle actuel.
- **Communication sortante privilégiée** : c'est APSYS (futur worker) qui
  appelle les fournisseurs, jamais l'inverse par défaut.
- **Reverse proxy + gateway dédiée uniquement si un webhook est imposé** par
  un fournisseur, et alors sur un composant isolé du cœur (pas de route
  `/webhooks/...` dans l'application intranet).

## 2. Rappels entrants (si un webhook devient inévitable)

Obligatoires dès le premier webhook :

- **validation de signature** du fournisseur (HMAC ou équivalent) ;
- **anti-rejeu** (horodatage + nonce/clé d'idempotence via l'Inbox) ;
- **rate limiting** sur l'endpoint de réception ;
- **validation stricte** du schéma des messages avant tout traitement ;
- journalisation d'audit de chaque message accepté ou rejeté.

## 3. Secrets et comptes

- **Secrets hors Git** : clés API et jetons uniquement dans le `.env` du NAS
  (jamais dans le dépôt, jamais dans `.env.example`, jamais dans un test).
- **Comptes techniques dédiés** par fournisseur (jamais un compte utilisateur
  humain), avec **principe de moindre privilège** : chaque connecteur n'obtient
  que les droits strictement nécessaires à son flux.
- Le socle actuel **n'exige aucun secret** : tant que
  `APSYS_INTEGRATIONS_ENABLED=false`, aucune variable sensible n'est requise.

## 4. Données

- **Pas de données financières ou sensibles dans le miroir public** : les
  informations issues des intégrations (prix, factures, clients) restent dans
  la base principale intranet ; le miroir public ne reçoit que ce qu'il expose
  déjà aujourd'hui.
- Les fournisseurs n'accèdent **jamais** directement à MariaDB (principale ou
  miroir) : tout passe par les cas d'usage APSYS.

## 5. Activation progressive obligatoire

Aucun fournisseur ne sera activé directement en production. Progression
imposée, pilotée par `APSYS_<FOURNISSEUR>_MODE` :

```text
disabled  →  dry_run  →  sandbox  →  production
```

1. **`dry_run`** : le connecteur simule (journalise ce qu'il enverrait,
   n'envoie rien) — validation des mappings sans risque ;
2. **`sandbox`** : échanges réels contre l'environnement de TEST du
   fournisseur ;
3. **`production`** : activation progressive (un flux à la fois), avec retour
   arrière possible en repassant le drapeau à `disabled`.

Le retour à `disabled` doit **toujours** rester sûr : l'application fonctionne
alors exactement comme avant l'intégration (c'est le comportement verrouillé
par le socle actuel).
