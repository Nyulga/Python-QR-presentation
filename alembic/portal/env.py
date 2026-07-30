"""Environnement Alembic dédié à la BASE PORTAIL client (mission « espace client »).

Distinct des environnements intranet (``alembic/``) et miroir (``alembic/mirror``) :
la base portail (``get_settings().portal_database_url``) héberge exclusivement les
données d'authentification et de droits du portail client (organisations, comptes,
sessions, droits d'accès, audit). Elle ne doit ni hériter du ``Base.metadata``
intranet, ni partager un historique Alembic avec une autre base. Les tables
portail sont gérées en SQL explicite (pas de modèle ORM), donc
``target_metadata = None`` (pas d'autogenerate ici).

Ce module n'est lancé QUE par ``scripts/portal_migrate.py`` (jamais par
``app.main`` / ``app.public_main`` : le DDL portail est une étape de déploiement
explicite). Si la base portail n'est pas configurée, on échoue avec un message
opérateur clair, sans impacter le démarrage de l'application.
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

_portal_url = str(get_settings().portal_database_url or "").strip()
if not _portal_url:
    raise RuntimeError(
        "Base portail non configurée (variables APSYS_PORTAL_DB_* absentes) : "
        "migration portail impossible. Configure la base portail ou n'exécute pas "
        "scripts/portal_migrate.py."
    )
config.set_main_option("sqlalchemy.url", _portal_url)

# Pas de metadata cible : schéma portail géré en SQL explicite dans les révisions.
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
