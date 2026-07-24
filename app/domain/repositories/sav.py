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

    # ------------------------------------------------------------------
    # Lecture / mutation ponctuelle (lot S2 — conversion demande -> dossier RMA)
    # Volontairement SANS ``list`` : la liste interne des demandes est du ressort
    # de la vue web S3, pas de ce repository. Aucun ``commit`` ici (transaction
    # portee par le cas d'usage).
    # ------------------------------------------------------------------
    def get(self, demande_id: int) -> SavRequest | None:
        """Demande SAV par identifiant, ou ``None``."""
        return self.db.get(SavRequest, demande_id)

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
