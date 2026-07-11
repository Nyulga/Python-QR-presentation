"""Repository SQL des sessions serveur du portail (table ``portal_sessions``).

Couche : infrastructure (implémente ``PortalSessionRepositoryPort``).
Base : ``apsys_qr_portal`` — SQL explicite, pas d'ORM.

Le token de session n'existe JAMAIS ici : seule son empreinte SHA-256
(``token_hash``) transite. Toute la logique de validité (expiration absolue,
inactivité, version de session, statut du compte) vit dans
``app/application/portal/sessions.py`` — ce repository ne fait que persister.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.domain.portal.entities import PortalSession

_SELECT = """
    SELECT id, account_id, token_hash, session_version, created_at,
           last_seen_at, expires_at, revoked_at, user_agent_hash, ip_hash
    FROM portal_sessions
"""


def _map(row: Any) -> PortalSession:
    return PortalSession(
        id=int(row["id"]),
        account_id=int(row["account_id"]),
        token_hash=str(row["token_hash"]),
        session_version=int(row["session_version"]),
        created_at=row["created_at"],
        last_seen_at=row["last_seen_at"],
        expires_at=row["expires_at"],
        revoked_at=row["revoked_at"],
        user_agent_hash=row["user_agent_hash"],
        ip_hash=row["ip_hash"],
    )


class SqlPortalSessionRepository:
    """Accès SQL aux sessions portail."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def create(
        self,
        *,
        account_id: int,
        token_hash: str,
        session_version: int,
        created_at: datetime,
        expires_at: datetime,
        user_agent_hash: str | None,
        ip_hash: str | None,
    ) -> PortalSession:
        """Insère la session (``last_seen_at`` initialisé à la création)."""
        with self._engine.begin() as conn:
            result = conn.execute(
                text(
                    """
                    INSERT INTO portal_sessions
                      (account_id, token_hash, session_version, created_at,
                       last_seen_at, expires_at, user_agent_hash, ip_hash)
                    VALUES (:acc, :th, :sv, :created, :created, :expires, :ua, :ip)
                    """
                ),
                {
                    "acc": account_id,
                    "th": token_hash,
                    "sv": session_version,
                    "created": created_at,
                    "expires": expires_at,
                    "ua": user_agent_hash,
                    "ip": ip_hash,
                },
            )
            new_id = int(result.lastrowid)
            row = conn.execute(
                text(_SELECT + " WHERE id = :id"), {"id": new_id}
            ).mappings().first()
        assert row is not None
        return _map(row)

    def get_by_token_hash(self, token_hash: str) -> PortalSession | None:
        with self._engine.connect() as conn:
            row = conn.execute(
                text(_SELECT + " WHERE token_hash = :th"), {"th": token_hash}
            ).mappings().first()
        return _map(row) if row else None

    def touch(self, session_id: int, *, last_seen_at: datetime) -> None:
        """Fait glisser la fenêtre d'inactivité (30 min) à chaque requête validée."""
        with self._engine.begin() as conn:
            conn.execute(
                text("UPDATE portal_sessions SET last_seen_at = :at WHERE id = :id"),
                {"at": last_seen_at, "id": session_id},
            )

    def revoke(self, session_id: int, *, at: datetime) -> None:
        with self._engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE portal_sessions SET revoked_at = :at "
                    "WHERE id = :id AND revoked_at IS NULL"
                ),
                {"at": at, "id": session_id},
            )

    def revoke_all_for_account(self, account_id: int, *, at: datetime) -> int:
        """Révocation de confort (déconnexion globale visible immédiatement).

        La sécurité ne repose PAS sur cet appel : c'est ``session_version``
        (bumpé atomiquement côté compte) qui invalide réellement les sessions.
        """
        with self._engine.begin() as conn:
            result = conn.execute(
                text(
                    "UPDATE portal_sessions SET revoked_at = :at "
                    "WHERE account_id = :acc AND revoked_at IS NULL"
                ),
                {"at": at, "acc": account_id},
            )
        return int(result.rowcount or 0)

    def delete_expired(self, *, now: datetime) -> int:
        """Purge physique des sessions mortes (expirées OU révoquées).

        Seule opération DELETE accordée au compte SQL public — appelée en
        entretien paresseux, jamais indispensable à la sécurité (les sessions
        mortes sont déjà refusées à la validation).
        """
        with self._engine.begin() as conn:
            result = conn.execute(
                text(
                    "DELETE FROM portal_sessions "
                    "WHERE expires_at < :now OR revoked_at IS NOT NULL"
                ),
                {"now": now},
            )
        return int(result.rowcount or 0)
