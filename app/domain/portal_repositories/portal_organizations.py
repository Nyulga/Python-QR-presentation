"""Repository SQL des entreprises portail (table ``portal_organizations``).

Couche : infrastructure (implémente ``PortalOrganizationRepositoryPort``).
Base : ``apsys_qr_portal`` (moteur dédié ``app/domain/portal_db.py``) — SQL
explicite (``text()``), pas d'ORM (cohérent avec la chaîne ``alembic/portal``).

Contrat transactionnel : chaque méthode d'écriture ouvre SA transaction
(``engine.begin()``) — atomicité par appel, cf. ``app/domain/portal/ports.py``.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.domain.portal.entities import PortalOrganization

_SELECT = """
    SELECT id, public_key, display_name, status, created_by_user_id,
           created_at, updated_at
    FROM portal_organizations
"""


def _map(row: Any) -> PortalOrganization:
    return PortalOrganization(
        id=int(row["id"]),
        public_key=str(row["public_key"]),
        display_name=str(row["display_name"]),
        status=str(row["status"]),
        created_by_user_id=row["created_by_user_id"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class SqlPortalOrganizationRepository:
    """Accès SQL aux entreprises portail."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def get_by_id(self, organization_id: int) -> PortalOrganization | None:
        with self._engine.connect() as conn:
            row = conn.execute(
                text(_SELECT + " WHERE id = :id"), {"id": organization_id}
            ).mappings().first()
        return _map(row) if row else None

    def get_by_public_key(self, public_key: str) -> PortalOrganization | None:
        with self._engine.connect() as conn:
            row = conn.execute(
                text(_SELECT + " WHERE public_key = :pk"), {"pk": public_key}
            ).mappings().first()
        return _map(row) if row else None

    def create(
        self,
        *,
        public_key: str,
        display_name: str,
        created_by_user_id: int | None,
    ) -> PortalOrganization:
        """Insère l'entreprise (statut ``active``) et renvoie l'entité créée."""
        with self._engine.begin() as conn:
            result = conn.execute(
                text(
                    """
                    INSERT INTO portal_organizations
                      (public_key, display_name, created_by_user_id)
                    VALUES (:pk, :name, :uid)
                    """
                ),
                {"pk": public_key, "name": display_name, "uid": created_by_user_id},
            )
            new_id = int(result.lastrowid)
            row = conn.execute(
                text(_SELECT + " WHERE id = :id"), {"id": new_id}
            ).mappings().first()
        assert row is not None  # vient d'être insérée dans la même transaction
        return _map(row)

    def set_status(self, organization_id: int, status: str) -> bool:
        """Active/désactive l'entreprise. False si l'id est inconnu."""
        with self._engine.begin() as conn:
            result = conn.execute(
                text("UPDATE portal_organizations SET status = :s WHERE id = :id"),
                {"s": status, "id": organization_id},
            )
        return bool(result.rowcount)

    def list_all(self) -> list[PortalOrganization]:
        with self._engine.connect() as conn:
            rows = conn.execute(text(_SELECT + " ORDER BY display_name, id")).mappings().all()
        return [_map(row) for row in rows]
