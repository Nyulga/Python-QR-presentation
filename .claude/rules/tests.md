---
paths:
  - "**/tests/**"
---
# Tests — pytest, dossier plat

- Dossier plat `tests/`, fichier `test_<domaine>_<aspect>.py` ; suffixe `_mariadb` quand le test a besoin de MariaDB. Où va quoi : cas d'usage → `test_application_<domaine>_*.py` (SQLite en mémoire) ; routes web → `test_*_routes.py` ; API mobile → `test_mobile_*.py` ; règle concurrente ou SQL spécifique MariaDB → `*_mariadb.py`.
- Fixtures de `tests/conftest.py` : `client` (TestClient sur SQLite en mémoire), `db_session`, `sqlite_session_factory`, `test_env`. Les utilisateurs se créent par des helpers locaux au fichier (`_seed_user(factory, username, role)`, `_login(client, username)` qui lit le jeton CSRF de la page).
- MariaDB réelle : `pytest_plugins = ["conftest_mariadb"]`, puis `mariadb_session` (annulée après chaque test) ou `mariadb_engine`. Sans Docker, ces tests s'auto-sautent : un skip n'est pas un vert.
- Marqueurs `unit` / `integration` posés automatiquement par `conftest.py` ; `slow` (≥ 5 s) et `concurrency` à poser à la main.
- Un test d'acceptation nomme son critère dans son nom et sa docstring : `test_ac1_...` / « AC1 — … ». Lancer ciblé : `uv run pytest {fichiers}`.
- Pas de `.env` à la racine du checkout pendant une suite : il fausse les résultats.

Anchor: tests/test_application_logistique_expedier.py
