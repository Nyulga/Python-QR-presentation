"""Environnement Alembic dédié à la BASE MIROIR publique (audit A15).

Distinct de l'environnement intranet (``alembic/``) : la base miroir est une
base **séparée** (``get_settings().mirror_database_url``). Elle ne doit ni
hériter du ``Base.metadata`` intranet, ni partager l'historique Alembic
principal. Les tables miroir sont gérées en SQL explicite (pas de modèle ORM),
donc ``target_metadata = None`` (pas d'autogenerate ici).

Ce module n'est lancé QUE par ``scripts/mirror_migrate.py`` (jamais par
``app.main`` / lifespan). Si la base miroir n'est pas configurée, on échoue avec
un message opérateur clair, sans impacter le démarrage de l'application.
"""

from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context

from app.core.config import get_settings

config = context.config

if config.config_file_name is not None:
    # ``disable_existing_loggers=False`` OBLIGATOIRE — meme piege que
    # ``alembic/env.py`` : le defaut True eteint les loggers deja crees des
    # qu'une migration est jouee. Verrouille par tests/test_alembic_logging_guard.py.
    fileConfig(config.config_file_name, disable_existing_loggers=False)

_mirror_url = str(get_settings().mirror_database_url or "").strip()
if not _mirror_url:
    raise RuntimeError(
        "Base miroir non configurée (variables APSYS_MIRROR_DB_* absentes) : "
        "migration miroir impossible. Configure la base miroir ou n'exécute pas "
        "scripts/mirror_migrate.py."
    )
config.set_main_option("sqlalchemy.url", _mirror_url)

# Pas de metadata cible : schéma miroir géré en SQL explicite dans les révisions.
target_metadata = None


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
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
