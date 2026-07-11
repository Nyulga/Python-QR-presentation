"""Repository SQL des droits d'accès portail (table ``portal_asset_access``).

Couche : infrastructure (implémente ``PortalAssetAccessRepositoryPort``).
Base : ``apsys_qr_portal`` — SQL explicite, pas d'ORM.

Refus par défaut : ce repository ne renvoie JAMAIS d'information sur un droit
inexistant (``None``) ; la décision d'autorisation (org identique + actif)
appartient au service ``PortalAssetAccessService``, pas au SQL.

Côté public, le compte SQL ``apsys_portal_public`` n'a que SELECT sur cette
table : ``grant``/``revoke`` ne sont atteignables que depuis l'intranet
(``apsys_portal_admin``, Lot 5).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.domain.portal.entities import PortalAssetAccess

_SELECT = """
    SELECT id, portal_asset_id, organization_id, asset_type,
           source_asset_reference, normalized_serial, is_active,
           granted_at, revoked_at, source_sync_reference
    FROM portal_asset_access
"""


def _map(row: Any) -> PortalAssetAccess:
    return PortalAssetAccess(
        id=int(row["id"]),
        portal_asset_id=str(row["portal_asset_id"]),
        organization_id=int(row["organization_id"]),
        asset_type=str(row["asset_type"]),
        normalized_serial=str(row["normalized_serial"]),
        is_active=bool(row["is_active"]),
        source_asset_reference=row["source_asset_reference"],
        granted_at=row["granted_at"],
        revoked_at=row["revoked_at"],
        source_sync_reference=row["source_sync_reference"],
    )


class SqlPortalAssetAccessRepository:
    """Accès SQL aux droits d'accès produit/bundle."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def get_by_portal_asset_id(self, portal_asset_id: str) -> PortalAssetAccess | None:
        with self._engine.connect() as conn:
            row = conn.execute(
                text(_SELECT + " WHERE portal_asset_id = :pid"),
                {"pid": portal_asset_id},
            ).mappings().first()
        return _map(row) if row else None

    def find_active_for_org_by_serial(
        self, organization_id: int, normalized_serial: str
    ) -> PortalAssetAccess | None:
        """Droit ACTIF de l'entreprise sur cette série — la requête de recherche.

        Tous types confondus (les séries produit/bundle vivent dans des espaces
        de nommage distincts) ; ORDER BY fige un résultat déterministe au cas
        improbable où une même chaîne existerait dans les deux types.
        """
        with self._engine.connect() as conn:
            row = conn.execute(
                text(
                    _SELECT
                    + """
                    WHERE organization_id = :org
                      AND normalized_serial = :serial
                      AND is_active = 1
                    ORDER BY asset_type
                    LIMIT 1
                    """
                ),
                {"org": organization_id, "serial": normalized_serial},
            ).mappings().first()
        return _map(row) if row else None

    def find_any_active_by_serial(
        self, asset_type: str, normalized_serial: str
    ) -> PortalAssetAccess | None:
        """Droit ACTIF toutes entreprises confondues (contrôle d'unicité A8)."""
        with self._engine.connect() as conn:
            row = conn.execute(
                text(
                    _SELECT
                    + """
                    WHERE asset_type = :type
                      AND normalized_serial = :serial
                      AND is_active = 1
                    LIMIT 1
                    """
                ),
                {"type": asset_type, "serial": normalized_serial},
            ).mappings().first()
        return _map(row) if row else None

    def grant(
        self,
        *,
        organization_id: int,
        asset_type: str,
        normalized_serial: str,
        portal_asset_id: str,
        source_asset_reference: str | None,
        granted_at: datetime,
    ) -> PortalAssetAccess:
        """Attribue l'asset — ou RÉACTIVE la ligne révoquée de la même entreprise.

        La contrainte UNIQUE (org, type, série) impose une ligne unique par
        triplet : si elle existe (révoquée), on la réactive en CONSERVANT son
        ``portal_asset_id`` historique (identifiant stable, arbitrage A8) ;
        sinon on insère. Le contrôle « pas d'autre entreprise active » est fait
        AVANT par le service (``find_any_active_by_serial``).
        """
        with self._engine.begin() as conn:
            existing = conn.execute(
                text(
                    _SELECT
                    + """
                    WHERE organization_id = :org
                      AND asset_type = :type
                      AND normalized_serial = :serial
                    """
                ),
                {"org": organization_id, "type": asset_type, "serial": normalized_serial},
            ).mappings().first()
            if existing is not None:
                conn.execute(
                    text(
                        """
                        UPDATE portal_asset_access
                        SET is_active = 1, revoked_at = NULL, granted_at = :at,
                            source_asset_reference = :ref
                        WHERE id = :id
                        """
                    ),
                    {"at": granted_at, "ref": source_asset_reference, "id": existing["id"]},
                )
                row_id = int(existing["id"])
            else:
                result = conn.execute(
                    text(
                        """
                        INSERT INTO portal_asset_access
                          (portal_asset_id, organization_id, asset_type,
                           normalized_serial, source_asset_reference, granted_at)
                        VALUES (:pid, :org, :type, :serial, :ref, :at)
                        """
                    ),
                    {
                        "pid": portal_asset_id,
                        "org": organization_id,
                        "type": asset_type,
                        "serial": normalized_serial,
                        "ref": source_asset_reference,
                        "at": granted_at,
                    },
                )
                row_id = int(result.lastrowid)
            row = conn.execute(
                text(_SELECT + " WHERE id = :id"), {"id": row_id}
            ).mappings().first()
        assert row is not None
        return _map(row)

    def revoke(self, access_id: int, *, at: datetime) -> bool:
        """Révoque le droit (immédiatement inaccessible). False si déjà inactif."""
        with self._engine.begin() as conn:
            result = conn.execute(
                text(
                    """
                    UPDATE portal_asset_access
                    SET is_active = 0, revoked_at = :at
                    WHERE id = :id AND is_active = 1
                    """
                ),
                {"at": at, "id": access_id},
            )
        return bool(result.rowcount)

    def list_for_organization(
        self, organization_id: int, *, active_only: bool
    ) -> list[PortalAssetAccess]:
        """Liste les droits de l'entreprise (SQL statique : filtre par paramètre 0/1)."""
        with self._engine.connect() as conn:
            rows = conn.execute(
                text(
                    _SELECT
                    + """
                    WHERE organization_id = :org
                      AND (:only_active = 0 OR is_active = 1)
                    ORDER BY asset_type, normalized_serial
                    """
                ),
                {"org": organization_id, "only_active": 1 if active_only else 0},
            ).mappings().all()
        return [_map(row) for row in rows]

    def count_active_for_organization(self, organization_id: int) -> int:
        with self._engine.connect() as conn:
            value = conn.execute(
                text(
                    "SELECT COUNT(*) FROM portal_asset_access "
                    "WHERE organization_id = :org AND is_active = 1"
                ),
                {"org": organization_id},
            ).scalar()
        return int(value or 0)
