"""Repository SQL des rattachements entreprise ↔ noms de fiches client.

Couche : infrastructure (implémente ``PortalOrganizationClientRepositoryPort``).
Base : ``apsys_qr_portal`` (moteur dédié ``app/domain/portal_db.py``) — SQL
explicite (``text()``), pas d'ORM (cohérent avec la chaîne ``alembic/portal``).

Table ``portal_organization_clients`` (migration 0002). Écrite par l'écran
intranet « Accès clients » (Lot 2) ; ``list_active_normalized`` est l'index de
correspondance consommé par l'auto-grant post-synchro (mission « rattachement
portail »). La normalisation des noms (``client_name_normalized``) est calculée
en AMONT par la couche application (normaliseur UNIQUE du registre client
intranet, injecté) : ce repository stocke la valeur telle quelle, il n'invente
aucune règle de normalisation.

Contrat transactionnel : chaque méthode d'écriture ouvre SA transaction
(``engine.begin()``) — atomicité par appel, cf. ``app/domain/portal/ports.py``.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.domain.portal.entities import PortalOrganizationClient

_SELECT = """
    SELECT id, organization_id, client_name, client_name_normalized,
           is_active, created_at, updated_at
    FROM portal_organization_clients
"""


def _map(row: Any) -> PortalOrganizationClient:
    return PortalOrganizationClient(
        id=int(row["id"]),
        organization_id=int(row["organization_id"]),
        client_name=str(row["client_name"]),
        client_name_normalized=str(row["client_name_normalized"]),
        is_active=bool(row["is_active"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class SqlPortalOrganizationClientRepository:
    """Accès SQL aux rattachements entreprise ↔ noms de fiches client."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def list_for_organization(
        self, organization_id: int, *, active_only: bool
    ) -> list[PortalOrganizationClient]:
        """Rattachements d'une entreprise (SQL statique : filtre par paramètre 0/1)."""
        with self._engine.connect() as conn:
            rows = conn.execute(
                text(
                    _SELECT
                    + """
                    WHERE organization_id = :org
                      AND (:only_active = 0 OR is_active = 1)
                    ORDER BY client_name, id
                    """
                ),
                {"org": organization_id, "only_active": 1 if active_only else 0},
            ).mappings().all()
        return [_map(row) for row in rows]

    def list_active_normalized(self) -> list[PortalOrganizationClient]:
        """Rattachements ACTIFS d'entreprises ACTIVES (index de l'auto-grant).

        JOIN sur ``portal_organizations`` : un rattachement d'une entreprise
        désactivée est ignoré, sans requête supplémentaire côté service.
        """
        with self._engine.connect() as conn:
            rows = conn.execute(
                text(
                    # Colonnes QUALIFIÉES (poc.*) : le JOIN introduit un second
                    # ``id`` (portal_organizations) — sans préfixe, MariaDB lève
                    # « Column 'id' is ambiguous ».
                    """
                    SELECT poc.id, poc.organization_id, poc.client_name,
                           poc.client_name_normalized, poc.is_active,
                           poc.created_at, poc.updated_at
                    FROM portal_organization_clients poc
                    JOIN portal_organizations o ON o.id = poc.organization_id
                    WHERE poc.is_active = 1 AND o.status = 'active'
                    """
                )
            ).mappings().all()
        return [_map(row) for row in rows]

    def add(
        self,
        *,
        organization_id: int,
        client_name: str,
        client_name_normalized: str,
    ) -> PortalOrganizationClient:
        """Rattache un nom de client — ou RÉACTIVE le rattachement existant.

        ``INSERT ... ON DUPLICATE KEY UPDATE`` sur la clé UNIQUE
        ``(organization_id, client_name_normalized)`` : réajouter un nom
        précédemment retiré le réactive (``is_active`` = 1) et rafraîchit son
        libellé d'origine, sans lever sur la contrainte (idempotent, cf. port).
        """
        with self._engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO portal_organization_clients
                      (organization_id, client_name, client_name_normalized)
                    VALUES (:org, :name, :norm)
                    ON DUPLICATE KEY UPDATE
                      client_name = VALUES(client_name),
                      is_active = 1
                    """
                ),
                {"org": organization_id, "name": client_name, "norm": client_name_normalized},
            )
            row = conn.execute(
                text(
                    _SELECT
                    + """
                    WHERE organization_id = :org
                      AND client_name_normalized = :norm
                    """
                ),
                {"org": organization_id, "norm": client_name_normalized},
            ).mappings().first()
        assert row is not None  # vient d'être insérée/réactivée dans la même transaction
        return _map(row)

    def deactivate(self, mapping_id: int, *, organization_id: int) -> bool:
        """Désactive un rattachement (l'auto-grant cesse d'en tenir compte).

        False si inconnu, déjà inactif, OU appartenant à une AUTRE entreprise
        (appartenance vérifiée dans le WHERE, pas seulement par l'appelant).
        Les droits DÉJÀ posés ne sont pas révoqués (retrait = décision manuelle,
        §2.3) : désactiver un rattachement empêche seulement de futurs grants.
        """
        with self._engine.begin() as conn:
            result = conn.execute(
                text(
                    """
                    UPDATE portal_organization_clients
                    SET is_active = 0
                    WHERE id = :id AND is_active = 1 AND organization_id = :org
                    """
                ),
                {"id": mapping_id, "org": organization_id},
            )
        return bool(result.rowcount)
