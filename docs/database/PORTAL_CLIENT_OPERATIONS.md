# Portail client — exploitation, sécurité, rollback

> Document opérationnel dédié à la mission « espace client » (portail client
> authentifié sur l'application publique). Complète `docs/PROD_CHECKLIST.md`
> (qui orchestre la mise en production complète) sans le remplacer — voir sa
> section **7bis** pour l'insertion dans la séquence globale de déploiement.
>
> Fiche mission complète (arbitrages, plan de lots) :
> `docs/ai/missions/MISSION_ESPACE_CLIENT_PORTAIL.md`.
>
> **Étendu par la mission « rattachement automatique portail ↔ fiches
> client »** (2026-07-22, migration portail 0002 + migration miroir 0004) :
> §2/§7bis (séquence de déploiement à 2 migrations), §3bis (rattachement des
> fiches client), §3ter (réglage de publication des bons de livraison), §6
> (dépannage étendu). Fiche mission complète : voir
> `docs/ai/missions/MISSION_PORTAIL_RATTACHEMENT_CLIENTS.md`.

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
2. **Construire TOUTES les images** AVANT toute migration :
   ```bash
   docker compose build
   ```
   ⚠️ Piège connu (mémoire PO, constaté sur d'autres migrations) : un
   `docker compose run --rm portal-migrate upgrade` sur une image `migrate`
   PAS reconstruite rejoue l'ancien code de migration — invisible tant que la
   révision cible n'est pas dans l'image. Reconstruire systématiquement avant
   tout `upgrade`, même quand seule une migration a changé.
3. **Provisionner** les comptes SQL portail et la base `apsys_qr_portal`
   (`database/provisioning/01_create_accounts.sql.example` §7 — DÉJÀ inclus
   dans le modèle : `apsys_portal_public`, `apsys_portal_admin`,
   `apsys_portal_migrator`, extension du compte `apsys_qr_backup`).
   ⚠️ Les GRANT **par table** du §7b (`apsys_portal_public`) ne peuvent être
   exécutés qu'APRÈS l'étape 4 (MariaDB refuse un grant par table sur une
   table inexistante, ERROR 1146) : jouer le `CREATE USER` et les grants par
   base maintenant, puis rejouer le bloc §7b une fois la migration passée.

   ⚠️⚠️ **Lot SAV S8 (migration portail 0003)** — le §7b comporte DEUX GRANT
   supplémentaires, sur des tables ÉCRITES par l'app publique ET exigées par
   `REQUIRED_PORTAL_TABLES`. **Les oublier FAIT ÉCHOUER LE DÉPLOIEMENT** :
   l'application publique refuse de démarrer sur « [portail] Tables manquantes :
   portal_sav_request_photos, portal_sav_requests » — une table sans GRANT public
   est masquée dans `information_schema` pour un compte à droits par table (leçon
   du 2026-07-21). À jouer APRÈS `portal-migrate upgrade` :
   ```sql
   GRANT SELECT, INSERT ON apsys_qr_portal.portal_sav_requests
     TO 'apsys_portal_public'@'%';
   GRANT INSERT ON apsys_qr_portal.portal_sav_request_photos
     TO 'apsys_portal_public'@'%';
   FLUSH PRIVILEGES;
   ```
4. **Migrer les DEUX chaînes concernées, dans cet ordre** (mission
   « rattachement », 2026-07-22 — la migration portail 0002 pose la table de
   rattachement, la migration miroir 0004 pose les tables BL ; aucune
   dépendance entre les deux, mais l'ordre ci-dessous correspond à celui
   validé en recette) :
   ```bash
   docker compose run --rm portal-migrate upgrade          # → 0002 (portal_organization_clients)
   docker compose run --rm portal-migrate validate-schema
   docker compose run --rm mirror-migrate upgrade           # → 0004 (mirror_public_delivery_notes(_lines))
   docker compose run --rm mirror-migrate validate-schema
   ```
   Un déploiement qui n'active QUE le portail (première mise en service, sans
   cette mission) s'arrête à la migration `portal-migrate` seule — la
   migration miroir 0004 est déjà comprise dans la chaîne `alembic/mirror`
   habituelle (§7 de `docs/PROD_CHECKLIST.md`), rien de spécifique à activer.
5. **Configurer** les variables `APSYS_PORTAL_DB_*` dans `.env` (compte
   `apsys_portal_admin`, lu par l'intranet) et `.env.public` (compte
   `apsys_portal_public`, lu par l'app publique) — voir modèles
   `.env.production.example` / `.env.public.production.example`.
6. **Redéployer** l'application publique (`apsys-qr-public`) — au démarrage,
   si `APSYS_PORTAL_DB_*` est configuré, elle **refuse de démarrer** tant que
   la base portail n'est pas migrée à `head` (règle F6 étendue, même logique
   que pour le miroir). Redéployer aussi l'intranet (`apsys-qr`) pour activer
   la section Administration → Accès clients (dont le rattachement de fiches
   client, §3bis) et l'écran « Réglages Logistique » (réglage BL, §3ter —
   déménagé de « Sync SQL » au lot P5).
7. **Vérifier les QR existants** (`/p/{token}`, `/b/{token}`) — non-régression
   critique : cette mission n'y touche pas, mais la vérifier reste la première
   preuve qu'un déploiement n'a rien cassé.
8. **Créer une entreprise de test**, rattacher une fiche client de test
   (§3bis), attribuer/laisser l'auto-grant poser un produit de test à la
   prochaine synchro miroir, cocher a minima une colonne dans le réglage BL
   (§3ter) et **valider le scénario terrain** complet ci-dessous avant
   d'ouvrir à un vrai client.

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
- [ ] Rattacher une fiche client (§3bis) → à la synchro miroir suivante, le
      produit expédié à ce nom de client apparaît **automatiquement** dans
      l'onglet Produits de l'espace client, **sans passer par « Accès
      clients »** (critère d'acceptation §1 de la fiche mission).
- [ ] Cocher au moins une colonne du réglage BL (§3ter) → le bon de livraison
      de l'expédition ci-dessus apparaît dans l'onglet Bons de livraison, avec
      son détail (lignes accessibles, lien vers la fiche produit).
- [ ] Trier/filtrer une liste (Produits ou BL), imprimer la vue filtrée
      (aperçu avant impression navigateur) → seules les lignes filtrées sont
      imprimées, sans les éléments de navigation.

## 3bis. Rattachement des fiches client (mission « rattachement »)

Depuis la fiche entreprise (Administration → Accès clients → une entreprise),
bloc « Fiches client rattachées » :

- **Rattacher** : sélectionner une fiche du registre `clients` **actif**
  (aucune saisie libre — évite les fautes de frappe qui casseraient le
  rapprochement). Plusieurs fiches peuvent être rattachées à la même
  entreprise (utile pour les variantes d'orthographe d'un même client dans
  l'historique des expéditions).
- **Retirer** : désactive le rattachement (`is_active = 0`), ne supprime rien.
  ⚠️ **Retirer un rattachement ne révoque PAS les droits produits déjà posés**
  par les synchros précédentes (décision PO §2.3 de la fiche mission) — pour
  couper l'accès à des produits déjà visibles, révoquer chaque accès
  individuellement (comme aujourd'hui) ou désactiver l'entreprise entière.
- **Provenance** (colonne badge sur le tableau des produits/bundles
  attribués) : « Synchro » = posé automatiquement par une synchro miroir
  réussie (`source_sync_reference` renseigné) ; « Manuel » = attribué à la
  main (comme avant cette mission). Les deux se cumulent normalement — un
  produit manuel n'est jamais touché par l'auto-grant, une révocation
  manuelle n'est jamais réactivée par la synchro suivante.
- **Effet différé** : un rattachement ne pose aucun droit tout seul — il ne
  produit d'effet qu'à la **prochaine synchro miroir réussie** (automatique,
  ou déclenchée manuellement depuis Réglages → Sync SQL →
  « Synchroniser maintenant », lien présent sur la fiche entreprise). Un échec
  de synchro ne pose aucun droit (pas de synchro partielle).
- **Événement système** : chaque synchro qui pose au moins un droit produit
  un événement `system` (catégorie, niveau info) avec le décompte de droits
  posés — visible dans Administration → Journal des bugs/événements. Un
  décompte à 0 après un rattachement fraîchement créé signifie qu'aucun
  produit du miroir ne porte encore ce nom de client exact (attendre la
  prochaine expédition, ou vérifier l'orthographe exacte dans la fiche
  produit).

### Rattachement ambigu (un même nom pour plusieurs entreprises)

Depuis la version 1.27.5 (décision PO P0-1), l'auto-grant **refuse de poser
tout nouveau droit** dès qu'un même nom de fiche client normalisé est rattaché
à **au moins deux entreprises ACTIVES** : dans ce cas, la synchro ne saurait
pas à quelle entreprise attribuer les produits de ce client, et un rattachement
en trop exposerait les produits d'un client à une entreprise tierce.

- **Blocage strict au run** : aucune des entreprises concernées ne reçoit de
  droit, aucune série de ce client n'est posée pendant la synchro. Le blocage
  ne concerne QUE les nouveaux auto-grants — **les droits déjà posés
  (historique, ou attribués manuellement) restent intacts**, rien n'est retiré.
- **Alerte admin** : chaque synchro qui rencontre un client ambigu produit un
  événement système **catégorie `portal`, niveau `warning`**, visible dans
  Administration → Journal des bugs/événements. Le regroupement est **par
  client** : un groupe de bug distinct par nom client ambigu, dont le compteur
  d'occurrences s'incrémente à chaque synchro tant que l'ambiguïté n'est pas
  résolue (pas de spam d'un nouveau bug à chaque run). Le message indique le nom
  client, le nombre d'entreprises rattachées et le nombre de séries non posées.
- **Résolution (3 issues possibles)** — l'admin tranche explicitement :
  1. **Attribuer manuellement** les produits à la bonne entreprise (bloc
     « Produits/bundles attribués » de la fiche entreprise, comme avant la
     mission) : l'attribution manuelle applique l'unicité globale (un numéro de
     série donné ne peut être actif que chez une seule entreprise).
  2. **Détacher le rattachement en trop** (bouton « Retirer » sur la fiche de
     l'entreprise qui ne doit pas voir ces produits), puis laisser la **synchro
     suivante** poser les droits : une fois qu'il ne reste qu'un seul
     rattachement actif pour ce nom, le cas redevient nominal.
  3. **Assumer les deux rattachements** et poser les droits **manuellement des
     deux côtés, série par série** : possible pour des séries DIFFÉRENTES, mais
     **impossible pour le MÊME numéro de série** (l'unicité globale l'interdit —
     un produit donné n'appartient qu'à une entreprise à la fois).
- Une fois l'ambiguïté levée, passer le bug correspondant en `resolved` dans le
  journal ; s'il réapparaît (occurrence++), c'est qu'un rattachement ambigu
  subsiste.

## 3ter. Réglage de publication des bons de livraison (BL)

Écran **Réglages Logistique** (déménagé de Sync SQL au lot P5), bloc dédié aux
bons de livraison :

- **Opt-in strict, défaut = rien de coché** : tant qu'aucune case n'est
  cochée (ni colonne fixe, ni champ logistique dynamique), **aucun BL n'est
  publié au miroir** — les tables miroir BL restent vides et l'onglet Bons de
  livraison de l'espace client est vide pour tout le monde, sans erreur.
- **Colonnes fixes cochables** : n° de commande, date du bon, nombre de
  produits, nombre de bundles (en-tête) ; produit, sous-ensemble, référence,
  désignation (par ligne de produit expédié).
- **Champs logistique dynamiques** : les mêmes champs que ceux capturés à
  l'expédition (« Logistique » affichés), cochables un par un — un champ
  logistique désactivé depuis sa création n'est plus publié même s'il reste
  coché ici (ignoré silencieusement).
- **N° de BL toujours publié** : structurel, pas une case à cocher — c'est
  l'identifiant du document qui figure déjà sur le papier remis au client.
- **Filtrage multi-tenant à la LECTURE, pas à la publication** : la synchro
  publie tous les BL selon la liste blanche choisie ; c'est la lecture côté
  espace client qui ne montre que les BL dont au moins un produit est
  accessible à l'entreprise connectée (et, dans le détail d'un BL, seulement
  les lignes accessibles). Aucune donnée supplémentaire n'est donc exposée en
  cochant une case ici — seule la liste des colonnes POSSIBLES change.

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
| Un produit rattaché par son client n'apparaît **toujours pas** côté client après une synchro réussie | (a) Orthographe du nom de client en base ≠ orthographe rattachée (la normalisation gère casse/espaces, pas les fautes de frappe/abréviations différentes) ; (b) le rattachement vient d'être créé mais aucune synchro n'a encore tourné depuis ; (c) le droit a été révoqué manuellement (la synchro ne le réactive JAMAIS, décision PO §2.3) | Vérifier le nom exact du client sur la fiche produit vs. le(s) nom(s) rattachés (§3bis) ; relancer une synchro manuelle ; si révoqué intentionnellement, le re-poser à la main (Accès clients) plutôt que via un nouveau rattachement |
| Onglet Bons de livraison vide pour TOUS les clients | Liste blanche BL entièrement vide (§3ter) — comportement attendu, opt-in strict | Cocher au moins une colonne dans Réglages Logistique, section BL, puis synchroniser |
| Onglet Bons de livraison vide pour UN client en particulier (d'autres clients voient les leurs) | Aucun produit de ce client n'apparaît encore dans un BL publié (le BL n'est visible que si ≥1 de ses lignes porte un produit accessible à l'entreprise) — pas un bug, c'est le filtrage multi-tenant attendu | Vérifier qu'un produit du client a bien été expédié dans un BL ET que ce client a bien un droit actif sur au moins un produit de ce BL |
| Log « Auto-grant portail post-synchro indisponible : passage ignoré » | Best-effort STRICT (la synchro miroir ne doit jamais échouer à cause du portail) — cause possible : base portail temporairement injoignable, ou conflit de verrou (gap-lock MariaDB théorique entre deux synchros simultanées, cf. revue Lot 1) | Isolé et rare : la synchro suivante répare seule (idempotence), aucune action requise. **Si ce warning apparaît de façon RÉPÉTÉE** (plusieurs synchros de suite), vérifier la connectivité/l'état de la base portail — signal d'un problème sous-jacent, pas un bruit normal |
| `docker compose run --rm mirror-migrate upgrade` échoue sur la révision 0004 alors que 0001-0003 sont déjà passées | Image `mirror-migrate` non reconstruite après avoir tiré le code de cette mission (piège §2 étape 2 ci-dessus) | `docker compose build` (toutes les images) puis relancer `mirror-migrate upgrade` |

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
