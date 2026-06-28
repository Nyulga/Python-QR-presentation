"""Session MySQL et moteur SQLAlchemy.

Le site conserve la base MySQL existante. SQLAlchemy apporte les requetes
parametrees, le pooling et une separation propre entre routes et stockage.

Le schema n'est plus cree ni altere ici : les migrations sont une etape
d'exploitation EXPLICITE (Alembic, service ``migrate`` / ``mirror-migrate``).
L'application se contente de valider le schema en LECTURE SEULE au demarrage
(``app.core.schema_validation``) et refuse de demarrer s'il n'est pas a jour.
"""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=max(1, int(settings.db_pool_size or 5)),
    max_overflow=max(0, int(settings.db_max_overflow or 0)),
    pool_timeout=max(5, int(settings.db_pool_timeout_seconds or 30)),
    pool_recycle=max(60, int(settings.db_pool_recycle_seconds or 1800)),
    connect_args={"connect_timeout": max(3, int(settings.db_connect_timeout_seconds or 10))},
    future=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    class_=Session,
)


def get_db() -> Generator[Session, None, None]:
    """Dependency FastAPI fournissant une session par requete."""

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
