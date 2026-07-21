# Portail client — exploitation, sécurité, rollback

> Document opérationnel dédié à la mission « espace client » (portail client
> authentifié sur l'application publique). Complète `docs/PROD_CHECKLIST.md`
> (qui orchestre la mise en production complète) sans le remplacer — voir sa
> section **7bis** pour l'insertion dans la séquence globale de déploiement.
>
> Fiche mission complète (arbitrages, plan de lots) :
> `docs/ai/missions/MISSION_ESPACE_CLIENT_PORTAIL.md`.

## 1. Résumé architecture

```text
Application publique (apsys-qr-public)
├── QR anonyme            → base MIROIR (lecture seule, apsys_qr_public_reader)
└── Portail client         → base PORTAIL DÉDIÉE (apsys_qr_portal)
                              + base MIROIR (lecture des fiches produit/bundle)
                              JAMAIS la base PRINCIPALE (apsys_qr)

Intranet (apsys-qr)
└── Administration → Accès clients → base PORTAIL (apsys_portal_admin, DML sans DDL)
                                      + base PRINCIPALE (vérifie l'existence
                                        d'un produit/bundle avant attribution)
```

Trois bases MariaDB totalement séparées, trois chaînes Alembic indépendantes
(`alembic/`, `alembic/mirror/`, `alembic/portal/`), trois comptes SQL distincts
côté portail (`apsys_portal_public`, `apsys_portal_admin`, `apsys_portal_migrator`)
en plus des comptes existants. Aucun compte n'est partagé entre deux bases —
vérifié à la fois par `scripts/validate_production_config.py` et par
`tests/test_portal_isolation.py` (garde-fou statique : l'application publique
n'importe, même transitivement, ni `app.core.database` — session de la base
principale — ni les routes intranet).

## 2. Déploiement (production)

Séquence complète référencée depuis `docs/PROD_CHECKLIST.md` §7bis :

1. **Sauvegarde** complète des bases existantes (principale + miroir) avant
   toute opération — la base portail est neuve, rien à sauvegarder pour elle
   la première fois.
2. **Provisionner** les comptes SQL portail et la base `apsys_qr_portal`
   (`database/provisioning/01_create_accounts.sql.example` §7 — DÉJÀ inclus
   dans le modèle : `apsys_portal_public`, `apsys_portal_admin`,
   `apsys_portal_migrator`, extension du compte `apsys_qr_backup`).
   ⚠️ Les GRANT **par table** du §7b (`apsys_portal_public`) ne peuvent être
   exécutés qu'APRÈS l'étape 3 (MariaDB refuse un grant par table sur une
   table inexistante, ERROR 1146) : jouer le `CREATE USER` et les grants par
   base maintenant, puis rejouer le bloc §7b une fois la migration passée.
3. **Migrer** la base portail :
   ```bash
   docker compose run --rm portal-migrate upgrade
   docker compose run --rm portal-migrate validate-schema
   ```
4. **Configurer** les variables `APSYS_PORTAL_DB_*` dans `.env` (compte
   `apsys_portal_admin`, lu par l'intranet) et `.env.public` (compte
   `apsys_portal_public`, lu par l'app publique) — voir modèles
   `.env.production.example` / `.env.public.production.example`.
5. **Redéployer** l'application publique (`apsys-qr-public`) — au démarrage,
   si `APSYS_PORTAL_DB_*` est configuré, elle **refuse de démarrer** tant que
   la base portail n'est pas migrée à `head` (règle F6 étendue, même logique
   que pour le miroir). Redéployer aussi l'intranet (`apsys-qr`) pour activer
   la section Administration → Accès clients.
6. **Vérifier les QR existants** (`/p/{token}`, `/b/{token}`) — non-régression
   critique : cette mission n'y touche pas, mais la vérifier reste la première
   preuve qu'un déploiement n'a rien cassé.
7. **Créer une entreprise de test**, un compte de test, attribuer un produit de
   test (Administration → Accès clients) et **valider le scénario terrain**
   complet ci-dessous avant d'ouvrir à un vrai client.

## 3. Scénario de validation terrain (bout en bout)

- [ ] Superadmin : Administration → Accès clients → créer une entreprise.
- [ ] Créer un compte pour cette entreprise → le mot de passe temporaire
      s'affiche **une seule fois** (rafraîchir la page : il a disparu).
- [ ] Attribuer un produit existant par son numéro de série exact → apparaît
      dans la liste des accès actifs.
- [ ] Tenter d'attribuer un numéro de série inexistant → refusé avec message
      explicite, rien n'est écrit en base portail.
- [ ] Sur l'app publique : `/client/login` avec le compte créé → redirection
      vers le changement de mot de passe obligatoire (temporaire).
- [ ] Changer le mot de passe → redirection vers l'espace client, connecté.
- [ ] Rechercher le produit attribué par son numéro de série exact → fiche
      trouvée, ouverture de la fiche.
- [ ] Rechercher un numéro de série **non attribué à ce client** (même s'il
      existe pour un autre client) → « Produit introuvable ou non accessible. »
      strictement identique au cas d'un numéro totalement inexistant.
- [ ] Ouvrir les outils réseau du navigateur : aucun numéro de série dans une
      URL après une recherche ; réponses `/client*` portent
      `Cache-Control: no-store` et `X-Robots-Tag: noindex, nofollow`.
- [ ] Se déconnecter → retour à la page de connexion ; revenir en arrière
      (bouton précédent du navigateur) ne redonne pas accès à l'espace client.
- [ ] QR public existant (`/p/{token}`) toujours fonctionnel, sans connexion.
- [ ] Superadmin : révoquer l'accès attribué → immédiatement introuvable côté
      client (revérification à chaque affichage, pas de cache).
- [ ] Superadmin : désactiver l'entreprise → le client ne peut plus se
      connecter (message générique, identique à un identifiant inconnu).

## 4. Sécurité — points non négociables (rappel)

- Mots de passe clients : **Argon2id uniquement**, jamais en clair, jamais
  réversibles ; mot de passe temporaire généré aléatoirement par
  l'administration, jamais tapé, jamais journalisé.
- Sessions **serveur** (cookie `__Host-apsys-portal` en production — le
  préfixe `__Host-` exige `Secure`, donc HTTPS fonctionnel obligatoire avant
  toute mise en production du portail), jamais de JWT ni de `localStorage`.
- CSRF sur tous les formulaires portail (double-soumission à la connexion,
  jeton lié à la session ensuite).
- Limiteurs anti-abus **en mémoire** : valides uniquement en configuration
  **mono-worker** (`--workers 1`, déjà la configuration de production actuelle
  du service public). Ne jamais augmenter le nombre de workers sans migrer les
  limiteurs vers un backend partagé (Redis) — sinon chaque worker aurait son
  propre compteur et la limite réelle serait multipliée par le nombre de workers.
- Refus par défaut : un produit/bundle sans ligne active dans
  `portal_asset_access` est invisible du portail, quelle que soit
  l'entreprise connectée.
- Aucune donnée interne, financière, de fabrication ou de QC détaillé n'est
  exposée sur la fiche portail (mêmes restrictions que la fiche QR publique,
  cf. spec mission §9.5) ; le token QR et son URL sont explicitement filtrés
  du contexte avant rendu (`app/portal_web/fiche.py`).

## 5. Rollback

| Composant | Procédure de retour arrière |
|---|---|
| Migration base portail | `docker compose run --rm portal-migrate` n'expose pas de commande `downgrade` en CLI de routine ; la révision `0001_portal_initial_schema.downgrade()` supprime les 5 tables (DROP). **Sauvegarde préalable obligatoire** — ces données (comptes clients, droits) ne sont pas recréables automatiquement. |
| Application publique/intranet | Redéployer l'image précédente (tag Git antérieur à cette mission) ; la base portail neuve reste inerte tant qu'aucun code ne la lit — aucune casse rétroactive. |
| Désactivation SANS rollback | Vider `APSYS_PORTAL_DB_*` dans `.env`/`.env.public` et redéployer : le portail redevient invisible (404 sur `/client*` côté public, section Administration → Accès clients affiche un état neutre côté intranet) SANS supprimer les données — réversible dans les deux sens. **Solution recommandée** si un problème est détecté après ouverture : plus rapide et moins risqué qu'une migration `downgrade`. |
| Compte client compromis | Superadmin : Administration → Accès clients → désactiver le compte (coupe toutes ses sessions immédiatement) puis réinitialiser le mot de passe si réactivation prévue. |
| Fuite suspectée d'un accès produit | Révoquer l'attribution concernée (immédiat, revérifié à chaque affichage — pas de cache à purger). |

## 6. Dépannage courant

| Symptôme | Cause probable | Action |
|---|---|---|
| L'app publique refuse de démarrer, log « Révision en base différente du head attendu » (label `[portail]`) | Base portail configurée (`APSYS_PORTAL_DB_*` présent) mais migration non lancée | `docker compose run --rm portal-migrate upgrade` avant de redémarrer le service public |
| L'app publique refuse de démarrer, log « [portail] Base non migrée : table 'alembic_version' absente » **alors que `portal-migrate upgrade` est bien passé** | Le compte `apsys_portal_public` n'a que des droits par table : sans `GRANT SELECT` sur `alembic_version`, MariaDB masque cette table dans `information_schema` et la validation de schéma au boot conclut à tort que la base n'est pas migrée (constaté au premier déploiement NAS, 2026-07-21) | `GRANT SELECT ON apsys_qr_portal.alembic_version TO 'apsys_portal_public'@'%';` (inclus au §7b du modèle de provisionnement depuis la v1.23.3) puis redémarrer le service public |
| Section « Accès clients » affiche « Base portail non configurée » | `APSYS_PORTAL_DB_*` absent du `.env` intranet | Vérifier `.env` (compte `apsys_portal_admin`) ; fonctionnement dégradé attendu tant que non configuré, pas une erreur |
| Attribution refusée « Produit introuvable » alors que le produit existe | Numéro de série mal normalisé (espaces, casse) ou produit soft-supprimé (`deleted_at` non nul) | Vérifier le numéro exact dans l'intranet (fiche produit) ; un produit dans la corbeille n'est pas attribuable |
| Client bloqué après plusieurs échecs de connexion | Verrouillage anti-bruteforce (5 échecs / 15 min, en mémoire) | Attendre l'expiration du verrou, ou superadmin → réinitialiser le mot de passe (lève aussi le verrou) |
| Recherche client toujours « introuvable » après une attribution fraîche | Cache navigateur/proxy improbable (en-têtes `no-store` déjà posés) ; plus probable : série mal saisie à l'attribution, ou fiche miroir pas encore synchronisée pour un produit tout juste créé | Vérifier la synchro miroir (Réglages intranet → « Synchroniser maintenant ») puis retester |

## 7. Dette opérationnelle connue

> **Point comblé le 2026-07-16 :** la base portail est désormais incluse dans la
> sauvegarde quotidienne. Le service `apsys-backup` dumpe `apsys_qr_portal` (4e
> dump, aux côtés principale/archive/miroir), activé via `MYSQL_PORTAL_*` dans
> `.env.backup` — cf. `docker-compose.yml` (bloc « Dump base PORTAIL ») et
> `docs/database/SQL_PRIVILEGES_MODEL.md` (le compte `apsys_qr_backup` avait déjà
> le `SELECT` sur les quatre bases ; seul le script de dump ne s'en servait pas
> encore). Gap détecté lors du Lot 5 de la mission import/export.

- **Purge des sessions expirées non planifiée** : `PortalSessionService.purge_expired()`
  (`SqlPortalSessionRepository.delete_expired`, compte `apsys_portal_public` déjà habilité au
  `DELETE` nécessaire) existe mais n'est appelée par AUCUNE route, script ou tâche planifiée —
  la table `portal_sessions` grandit sans purge automatique (les lignes expirées/révoquées
  restent, simplement ignorées à la validation, jamais supprimées). Impact : croissance de
  table non bornée sur le long terme, PAS de fuite de sécurité (une session expirée/révoquée
  est déjà refusée à chaque validation, purgée ou non). Contournement en attendant un
  déclencheur automatique (à planifier si le volume devient significatif) : invocation
  manuelle ponctuelle via `docker compose exec apsys-qr-public python -c "from app.domain.portal_repositories.portal_sessions import SqlPortalSessionRepository; from app.domain.portal_db import portal_engine; from datetime import datetime, UTC; SqlPortalSessionRepository(portal_engine()).delete_expired(now=datetime.now(UTC).replace(tzinfo=None))"`.
  Détecté lors de la revue multi-agents du Lot 6 ; assumé comme dette documentée plutôt que de
  construire une nouvelle tâche planifiée hors périmètre de cette mission (cf. précédent
  « backup non instrumenté » de la mission journal-bugs — même logique de dette assumée et
  documentée pour une contrainte structurelle similaire).
