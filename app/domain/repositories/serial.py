"""Repository des generations de numeros de serie."""

from __future__ import annotations


from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.models import (
    SerialGeneration,
    SerialGenerationItem,
    User,
    utc_now,
)

class SerialGenerationRepository:
    """Historique des generations de numeros de serie."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, user: User, prefix: str, serials: list[str]) -> SerialGeneration:
        generation = SerialGeneration(
            created_by_user_id=user.id,
            created_by_username=user.username,
            prefix=prefix,
            quantity=len(serials),
            first_serial=serials[0] if serials else None,
            last_serial=serials[-1] if serials else None,
            created_at=utc_now(),
        )
        self.db.add(generation)
        self.db.flush()
        for serial in serials:
            self.db.add(
                SerialGenerationItem(
                    generation_id=generation.id,
                    serial=serial,
                    created_at=utc_now(),
                )
            )
        return generation

    def find_for_export(
        self, generation_id: int, user: User, *, can_export_any: bool
    ) -> SerialGeneration | None:
        """Génération exportable : accessible si l'appelant détient la permission
        d'export global (``can_export_any``, résolu de ``series.generer`` en
        présentation) OU s'il en est le créateur. La décision de permission est
        prise par l'appelant (couche présentation) : le domaine ne compare plus de
        rôle en dur.
        """
        generation = self.db.get(SerialGeneration, generation_id)
        if generation is None:
            return None
        if can_export_any or generation.created_by_user_id == user.id:
            return generation
        return None

    def last_for_user(self, user: User) -> SerialGeneration | None:
        return self.db.scalar(
            select(SerialGeneration)
            .where(SerialGeneration.created_by_user_id == user.id)
            .order_by(SerialGeneration.created_at.desc(), SerialGeneration.id.desc())
            .limit(1)
        )

    def count_all(self) -> int:
        """Nombre total de generations, pour la pagination de l'historique."""
        return self.db.scalar(select(func.count(SerialGeneration.id))) or 0

    def list_paginated(self, limit: int, offset: int) -> list[SerialGeneration]:
        """Historique des generations, tri antichronologique, page par page."""
        return list(
            self.db.scalars(
                select(SerialGeneration)
                .order_by(SerialGeneration.created_at.desc(), SerialGeneration.id.desc())
                .limit(limit)
                .offset(offset)
            ).all()
        )

    def items(self, generation_id: int) -> list[SerialGenerationItem]:
        return list(
            self.db.scalars(
                select(SerialGenerationItem)
                .where(SerialGenerationItem.generation_id == generation_id)
                .order_by(SerialGenerationItem.id.asc())
            ).all()
        )
