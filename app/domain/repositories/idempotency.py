"""Persistance des cles d'idempotence de l'API mobile 1.2 (durcissement C4).

Role du fichier : lecture/ecriture des reponses idempotentes indexees par
``(utilisateur, endpoint, cle)``.
Couche : infrastructure (repository — detail SQL).
Module metier : API mobile (endpoints batch mutants).

Ne valide JAMAIS la transaction (SKILL §10 : le ``commit`` appartient a la
couche application — ici la ligne d'idempotence est ecrite dans la MEME
transaction que l'operation metier, pour que les deux persistent ensemble ou
pas du tout). Effets de bord : ecritures BD via ``flush`` uniquement.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, cast

from sqlalchemy import delete, select
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from app.domain.models import IdempotencyKey


class IdempotencyRepository:
    """Acces a la table ``idempotency_keys`` (scope utilisateur + endpoint)."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def find(self, scope_user_id: int, endpoint: str, key: str) -> IdempotencyKey | None:
        """Ligne d'idempotence exacte, ou ``None`` si jamais vue pour ce scope."""
        return self.db.scalar(
            select(IdempotencyKey).where(
                IdempotencyKey.scope_user_id == scope_user_id,
                IdempotencyKey.endpoint == endpoint,
                IdempotencyKey.idempotency_key == key,
            )
        )

    def store(
        self,
        *,
        scope_user_id: int,
        endpoint: str,
        key: str,
        request_hash: str,
        status_code: int,
        response_json: str,
        expires_at: datetime,
    ) -> IdempotencyKey:
        """Insere la reponse idempotente (``flush`` uniquement, pas de ``commit``).

        L'unicite ``(scope_user_id, endpoint, key)`` peut lever ``IntegrityError``
        au ``flush``/``commit`` si un rejeu concurrent a insere la meme cle entre
        temps — c'est l'appelant (couche application) qui capture ce cas et rejoue
        la reponse gagnante.
        """
        row = IdempotencyKey(
            scope_user_id=scope_user_id,
            endpoint=endpoint,
            idempotency_key=key,
            request_hash=request_hash,
            status_code=status_code,
            response_json=response_json,
            expires_at=expires_at,
        )
        self.db.add(row)
        self.db.flush()
        return row

    def purge_expired(self, now: datetime) -> int:
        """Supprime les cles perimees (``expires_at`` <= ``now``). Best-effort.

        Renvoie le nombre de lignes supprimees. N'emet pas de ``commit`` : la
        purge est declenchee par un appelant qui possede la transaction.
        """
        result = cast(
            "CursorResult[Any]",
            self.db.execute(delete(IdempotencyKey).where(IdempotencyKey.expires_at <= now)),
        )
        return int(result.rowcount or 0)
