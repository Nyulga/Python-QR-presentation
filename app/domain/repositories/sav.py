"""Repository des demandes SAV."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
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

    # ------------------------------------------------------------------
    # Lecture / mutation ponctuelle (lot S2 — conversion demande -> dossier RMA)
    # Aucun ``commit`` ici (transaction portee par le cas d'usage).
    # ------------------------------------------------------------------
    def get(self, demande_id: int) -> SavRequest | None:
        """Demande SAV par identifiant, ou ``None``."""
        return self.db.get(SavRequest, demande_id)

    # ------------------------------------------------------------------
    # Lecture — liste paginee/filtrable (lot S3b, patron ``error_log``)
    # ------------------------------------------------------------------
    def _filtered(self, *, statut: str = ""):
        """``SELECT`` filtre commun a ``count`` et ``list_recent``.

        Un ``statut`` vide = « tous » (option par defaut du select HTML). Le
        controle du vocabulaire (ENUM ``nouvelle``/``en_cours``/``terminee``/
        ``annulee``) appartient a l'appelant : ce repository applique ce qu'on
        lui donne.
        """
        stmt = select(SavRequest)
        if statut:
            stmt = stmt.where(SavRequest.statut == statut)
        return stmt

    def count(self, *, statut: str = "") -> int:
        """Nombre de demandes correspondant au filtre (pagination). Lecture seule."""
        stmt = self._filtered(statut=statut).order_by(None)
        return int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)

    def list_recent(
        self, limit: int = 50, offset: int = 0, *, statut: str = ""
    ) -> list[SavRequest]:
        """Page de demandes, de la plus recente a la plus ancienne. Lecture seule.

        ``limit`` est borne a [1, 200] et ``offset`` a >= 0 : une URL forgee ne
        peut ni demander une page geante ni un decalage negatif.
        """
        stmt = (
            self._filtered(statut=statut)
            .order_by(SavRequest.created_at.desc(), SavRequest.id.desc())
            .limit(max(1, min(int(limit or 50), 200)))
            .offset(max(0, int(offset or 0)))
        )
        return list(self.db.execute(stmt).scalars())

    def set_status(self, demande_id: int, statut: str) -> bool:
        """Change le statut d'une demande (``nouvelle`` -> ``en_cours`` a la
        conversion). Retourne ``False`` si la demande n'existe pas.

        La valeur ``statut`` doit appartenir au vocabulaire de la colonne ENUM
        (``nouvelle``/``en_cours``/``terminee``/``annulee``) : le controle du
        vocabulaire est fait par le cas d'usage appelant.
        """
        demande = self.db.get(SavRequest, demande_id)
        if demande is None:
            return False
        demande.statut = statut
        self.db.flush()
        return True
