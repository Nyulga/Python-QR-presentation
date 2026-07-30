"""Environnement Alembic.

Utilise les modeles SQLAlchemy de l'application (``app.domain.models.Base``)
comme metadata cible et l'URL de ``get_settings().database_url`` pour que la
configuration reste unique (pas de duplication d'identifiants dans
``alembic.ini``).
"""

from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context

from app.core.config import get_settings
from app.domain.models import Base

config = context.config

if config.config_file_name is not None:
    # ``disable_existing_loggers=False`` est OBLIGATOIRE : le defaut de
    # ``fileConfig`` vaut True, ce qui DESACTIVE tous les loggers deja crees
    # (ceux de l'application, instancies a l'import) des qu'une migration est
    # jouee. En suite complete, le premier test touchant Alembic eteignait ainsi
    # les journaux pour TOUT le reste de la session — un diagnostic a l'aveugle.
    # Cf. les contournements historiques de tests/test_permission_resolver.py et
    # tests/test_users_change_role.py, et le garde-fou
    # tests/test_alembic_logging_guard.py qui verrouille les QUATRE environnements.
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# URL resolue depuis la configuration applicative (env / .env)
config.set_main_option("sqlalchemy.url", get_settings().database_url)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Migrations en mode 'offline' (genere le SQL sans connexion)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Migrations en mode 'online' (connexion directe a la base)."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
