# Architecture

L'application est structurée en couches aux responsabilités séparées (Clean
Architecture légère), avec des patrons inspirés de Refactoring.Guru.

## Couches

- `app/main.py` : assemblage de l'app intranet FastAPI (middlewares, statique,
  routes, gestion d'erreurs, cycle de vie).
- `app/public_main.py` : app publique isolée (lecture de la base miroir uniquement,
  aucun accès à la base métier).
- `app/core/` : configuration, sécurité, sessions, base de données, templates,
  rate limit, dates, journalisation.
- `app/domain/models.py` : mapping SQLAlchemy du schéma MySQL/MariaDB.
- `app/domain/repositories/` : accès base de données derrière des interfaces
  abstraites (`base.py` définit les `Abstract*Repository`), requêtes paramétrées.
- `app/domain/services.py` : règles métier réutilisées par le web et l'API mobile.
- `app/web/routes/` : pages HTML Jinja2 (un module par domaine : produits,
  qualité, logistique, séries, administration, manufacturing…).
- `app/api/routes/` : API JSON pour l'application mobile et le site.
- `app/templates/` : vues Jinja2.
- `app/static/` : CSS, JavaScript, manifeste PWA et service worker.

## Patrons de conception (Refactoring.Guru)

Les choix restent volontairement simples et explicites :

- **Repository** : isolation de SQL derrière `ProductRepository`,
  `CategoryRepository`, `BundleRepository`, etc. Les services dépendent des
  interfaces `Abstract*Repository` (`app/domain/repositories/base.py`), pas des
  implémentations concrètes (DIP).
- **Service layer** : règles d'import, écriture mobile, audit et génération dans
  `ProductImportService`, `ProductCatalogService`, `ProductLogger`,
  `SerialService`.
- **Strategy** : `RolePolicy` adapte catégories/statuts autorisés selon le rôle.
- **Facade** : les routes FastAPI consomment des services propres au lieu de
  connaître toutes les tables.

## Isolation publique

L'app publique (`public_main.py`) ne charge pas les routes intranet, ne se
connecte pas à la base principale et lit uniquement la table publique de la base
miroir. La synchronisation est explicite (`MirrorSyncService`).

## API mobile

Les endpoints `/api/mobile/*` partagent la logique métier (services) avec le web
et conservent l'authentification par session + CSRF :

- `POST /api/mobile/login`
- `GET /api/mobile/scan/check?sn=SERIAL`
- `POST /api/mobile/scan/save`
- `GET /api/mobile/dashboard`
- `GET /api/mobile/quality`
- `POST /api/mobile/quality/save`
