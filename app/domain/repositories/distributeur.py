"""Repository des distributeurs SAV et de la correspondance client → distributeur.

Le champ ``client`` du produit est un texte libre : ``resolve_for_client`` fait
la correspondance (insensible à la casse/aux espaces) vers le distributeur à
utiliser pour le bouton SAV public. Aucune dépendance MySQL (upsert géré en ORM)
pour rester testable sur SQLite.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.domain.models import ClientDistributeur, Distributeur


def _norm_client(value: str) -> str:
    """Normalise un nom de client pour la correspondance (casse/espaces)."""
    return " ".join(str(value or "").split()).strip().lower()


class DistributeurRepository:
    """Référentiel distributeurs + correspondance client → distributeur."""

    def __init__(self, db: Session) -> None:
        self.db = db

    @staticmethod
    def normalize_client(value: str) -> str:
        """Normalisation publique du nom de client (casse/espaces)."""
        return _norm_client(value)

    # ---- Distributeurs -----------------------------------------------------

    def all(self) -> list[Distributeur]:
        return list(
            self.db.scalars(select(Distributeur).order_by(Distributeur.nom)).all()
        )

    def active(self) -> list[Distributeur]:
        return list(
            self.db.scalars(
                select(Distributeur)
                .where(Distributeur.actif.is_(True))
                .order_by(Distributeur.nom)
            ).all()
        )

    def get(self, distributeur_id: int) -> Distributeur | None:
        return self.db.get(Distributeur, int(distributeur_id))

    def create(self, data: dict[str, Any]) -> Distributeur:
        distributeur = Distributeur(
            nom=str(data.get("nom") or "").strip()[:150],
            email_sav=str(data.get("email_sav") or "").strip()[:190],
            telephone=(str(data.get("telephone") or "").strip()[:50] or None),
            site_url=(str(data.get("site_url") or "").strip()[:255] or None),
            actif=bool(data.get("actif", True)),
        )
        self.db.add(distributeur)
        self.db.flush()
        return distributeur

    def update(self, distributeur_id: int, data: dict[str, Any]) -> Distributeur | None:
        distributeur = self.get(distributeur_id)
        if distributeur is None:
            return None
        distributeur.nom = str(data.get("nom") or "").strip()[:150]
        distributeur.email_sav = str(data.get("email_sav") or "").strip()[:190]
        distributeur.telephone = str(data.get("telephone") or "").strip()[:50] or None
        distributeur.site_url = str(data.get("site_url") or "").strip()[:255] or None
        distributeur.actif = bool(data.get("actif", True))
        self.db.flush()
        return distributeur

    def delete(self, distributeur_id: int) -> None:
        distributeur = self.get(distributeur_id)
        if distributeur is not None:
            # Les correspondances liées partent en cascade (FK ondelete=CASCADE).
            self.db.delete(distributeur)
            self.db.flush()

    # ---- Correspondance client → distributeur ------------------------------

    def mappings(self) -> list[ClientDistributeur]:
        return list(
            self.db.scalars(
                select(ClientDistributeur).order_by(ClientDistributeur.client)
            ).all()
        )

    def set_mapping(self, client: str, distributeur_id: int) -> None:
        """Associe un nom de client (normalisé) à un distributeur (idempotent)."""
        key = _norm_client(client)
        if not key:
            return
        existing = self.db.scalars(
            select(ClientDistributeur).where(ClientDistributeur.client == key)
        ).first()
        if existing is None:
            self.db.add(ClientDistributeur(client=key, distributeur_id=int(distributeur_id)))
        else:
            existing.distributeur_id = int(distributeur_id)
        self.db.flush()

    def remove_mapping(self, client: str) -> None:
        key = _norm_client(client)
        if not key:
            return
        self.db.execute(
            delete(ClientDistributeur).where(ClientDistributeur.client == key)
        )
        self.db.flush()

    def resolve_for_client(self, client: str) -> Distributeur | None:
        """Distributeur actif à utiliser pour un nom de client, ou None."""
        key = _norm_client(client)
        if not key:
            return None
        mapping = self.db.scalars(
            select(ClientDistributeur).where(ClientDistributeur.client == key)
        ).first()
        if mapping is None:
            return None
        distributeur = self.get(mapping.distributeur_id)
        if distributeur is None or not distributeur.actif:
            return None
        return distributeur

    def sav_index(self) -> dict[str, Distributeur]:
        """Index {client normalisé → distributeur ACTIF} pour la synchro miroir.

        Chargé en une passe pour éviter une requête par produit. Les clés sont
        déjà normalisées (``set_mapping`` normalise à l'écriture).
        """
        by_id = {d.id: d for d in self.all()}
        index: dict[str, Distributeur] = {}
        for mapping in self.mappings():
            distributeur = by_id.get(mapping.distributeur_id)
            if distributeur is not None and distributeur.actif and distributeur.email_sav:
                index[mapping.client] = distributeur
        return index
