# Audit NAS APSYS QR v1.4.13

Date : 2026-06-03

## Objectif

Verifier l'application Python intranet et l'application mobile associee pour une
exploitation sur NAS Synology avec plusieurs utilisateurs en meme temps, sans
changer la logique metier utile ni les mots de passe de production.

## Synthese

La base fonctionnelle v1.4.12 est conservee. La v1.4.13 corrige surtout les
points d'exploitation : moins de requetes SQL repetees, connexions MariaDB mieux
controlees, rate-limit memoire borne, nettoyage de routes legacy et meilleure
documentation NAS.

## Architecture

Points positifs :

- Routes web, API mobile, repositories et services metier restent separes.
- Les ecritures critiques passent majoritairement par repositories/services.
- La personnalisation UI ne stocke que du texte et des dispositions JSON
  validees par liste blanche.

Actions realisees :

- Suppression des anciennes routes `/api/dashboard-layout` remplacees par
  `/api/page-layout`.
- Suppression du repository legacy de dashboard dedie qui doublonnait le
  systeme courant de modules par page.
- Conservation d'une fonction commune de validation numerique pour les grilles.

Risque restant :

- Plusieurs routes FastAPI sont declarees `async` tout en utilisant SQLAlchemy
  synchrone. Pour un intranet NAS avec quelques postes, c'est acceptable. Si le
  nombre d'utilisateurs augmente fortement, il faudra soit passer ces routes en
  endpoints sync, soit migrer vers SQLAlchemy async.

## Base de donnees

Actions realisees :

- Ajout d'un pool SQLAlchemy configurable :
  `APSYS_DB_POOL_SIZE`, `APSYS_DB_MAX_OVERFLOW`,
  `APSYS_DB_POOL_TIMEOUT_SECONDS`, `APSYS_DB_POOL_RECYCLE_SECONDS`,
  `APSYS_DB_CONNECT_TIMEOUT_SECONDS`.
- Ajout d'indexes idempotents sur les recherches frequentes :
  produits actifs/corbeille, produit/sous-ensemble, statut, historiques produit
  et controles qualite.
- Regroupement des statistiques produits en une seule requete SQL.
- Regroupement des statistiques controle qualite en une seule requete SQL.

Risque restant :

- Les migrations restent idempotentes au demarrage plutot que gerees par Alembic.
  C'est simple et coherent avec le projet actuel, mais une future version plus
  industrialisee devrait introduire des migrations versionnees.

## Performance NAS

Actions realisees :

- Cache court des libelles personnalisables avec invalidation apres modification.
- Cache par repository des familles/sous-ensembles pendant une requete.
- Cache local des resolutions `serial -> product_id` pendant une operation de
  journalisation.
- Docker lance un seul worker uvicorn et limite le keep-alive.
- Docker Compose ajoute un healthcheck applicatif.
- MariaDB est configuree avec `--max-connections=80`.

Recommandation exploitation :

- Garder un seul worker tant que le rate-limit est en memoire.
- Pour plus de charge, ajouter Redis pour le rate-limit avant d'augmenter le
  nombre de workers.
- Sur un NAS modeste, commencer avec pool `5 + 5 overflow`, puis surveiller les
  logs avant d'augmenter.

## Securite

Points verifies :

- `.env.example` ne contient pas de secret reel.
- Les variables NAS sensibles restent a fournir dans `.env`, non versionne.
- Les endpoints d'ecriture API mobile conservent CSRF et utilisateur authentifie.
- Les dispositions UI sont validees par liste blanche de pages/modules.
- Les textes personnalisables sont limites en longueur et affiches comme texte.
- Le rate-limit memoire supprime les cles expirees et limite la taille totale.

Risque restant :

- En HTTP intranet, `APSYS_SECURE_COOKIES=false` est normal. Si le NAS passe
  derriere HTTPS, passer `APSYS_SECURE_COOKIES=true` et
  `APSYS_ENABLE_HSTS=true`.
- Le rate-limit n'est pas partage entre plusieurs processus.

## Interface

Points verifies :

- Le systeme actuel de personnalisation de libelles reste centralise.
- Les grilles de modules gardent une liste blanche cote backend.
- La page de personnalisation legacy n'est plus necessaire au fonctionnement
  courant, mais les libelles restent administrables via le bouton de page.

Risque restant :

- L'ergonomie des pages tres denses dependra du volume reel de produits,
  sous-ensembles et regles QC. Si les listes grandissent fortement, ajouter une
  pagination serveur sur les referentiels.

## Application mobile

Constat :

- L'application mobile n'utilise plus d'endpoint SAV.
- Les endpoints mobiles principaux restent conserves : dashboard, produits,
  scan, affectation, controle qualite, numeros de serie, utilisateurs et mot de
  passe.

Risque restant :

- Une future version non debug release doit etre signee avec une cle privee non
  versionnee avant diffusion terrain.

## Tests manuels prioritaires

1. Ouvrir `http://192.168.0.10:8000/health`.
2. Se connecter avec admin puis operateur.
3. Generer une serie et verifier que les numeros restent non affectes.
4. Affecter un sous-ensemble depuis le web et depuis Android.
5. Faire un controle QC complet et verifier que le stock est refuse avant la fin.
6. Nettoyer l'historique QC d'un produit de test.
7. Modifier un libelle via `Personnalisation Application`.
8. Deplacer une colonne produit et verifier que l'ordre est conserve.
9. Tester trois utilisateurs en parallele sur login, recherche produit et QC.
