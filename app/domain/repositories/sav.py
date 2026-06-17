"""Repository des demandes SAV."""

from __future__ import annotations

from typing import Any

from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.orm import Session

from app.domain.models import (
    SavRequest,
)

class SavRepository:
    """Demandes SAV creees depuis la fiche publique."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, data: dict[str, Any]) -> None:
        self.db.execute(
            mysql_insert(SavRequest).values(
                serial=data["serial"],
                nom=data["nom"],
                email=data["email"],
                telephone=data.get("telephone") or None,
                probleme=data["probleme"],
                statut="nouvelle",
            )
        )
