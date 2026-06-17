"""Unit of Work : gestion centralisee des transactions SQLAlchemy.

Evite la duplication des blocs ``try/commit/except/rollback`` dans les routes
(SRP) et permet de tester la logique transactionnelle isolement (DIP). La
migration des routes vers ce pattern se fait progressivement, route par route.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy.orm import Session


@contextmanager
def transaction(db: Session) -> Iterator[Session]:
    """Gere commit/rollback automatiquement autour d'un bloc metier.

    Usage::

        with transaction(db):
            repo.save(obj)

    Le commit n'a lieu que si le bloc se termine sans exception ; toute
    exception declenche un rollback puis est re-levee telle quelle.
    """

    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
