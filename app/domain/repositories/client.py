"""Repository du registre des clients (Fiche Client, v2.63.0).

Chaque client porte son contact SAV. ``resolve_for_client`` / ``sav_index``
routent le bouton SAV public vers l'email du client (résolu par nom, insensible
à la casse/aux espaces). ``names`` alimente le menu déroulant « client » des
fiches produit. Aucune dépendance MySQL (ORM) pour rester testable sur SQLite.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.models import Client


def _norm(value: str) -> str:
    return " ".join(str(value or "").split()).strip().lower()


class ClientRepository:
    """Registre des clients + résolution du contact SAV."""

    def __init__(self, db: Session) -> None:
        self.db = db

    @staticmethod
    def normalize(value: str) -> str:
        """Normalisation publique d'un nom de client (casse/espaces)."""
        return _norm(value)

    def all(self) -> list[Client]:
        return list(self.db.scalars(select(Client).order_by(Client.nom)).all())

    def active(self) -> list[Client]:
        return list(
            self.db.scalars(
                select(Client).where(Client.actif.is_(True)).order_by(Client.nom)
            ).all()
        )

    def names(self) -> list[str]:
        """Noms des clients actifs (menu déroulant des fiches produit)."""
        return [c.nom for c in self.active()]

    def get(self, client_id: int) -> Client | None:
        return self.db.get(Client, int(client_id))

    def by_name(self, nom: str) -> Client | None:
        key = _norm(nom)
        if not key:
            return None
        for client in self.all():
            if _norm(client.nom) == key:
                return client
        return None

    def create(self, data: dict[str, Any]) -> Client | None:
        """Crée un client (nom obligatoire, reste facultatif). None si nom vide
        ou déjà présent (unicité par nom, insensible à la casse)."""
        nom = str(data.get("nom") or "").strip()[:150]
        if not nom or self.by_name(nom) is not None:
            return None
        client = Client(
            nom=nom,
            adresse=(str(data.get("adresse") or "").strip()[:255] or None),
            email_sav=(str(data.get("email_sav") or "").strip()[:190] or None),
            telephone=(str(data.get("telephone") or "").strip()[:50] or None),
            site_url=(str(data.get("site_url") or "").strip()[:255] or None),
            actif=bool(data.get("actif", True)),
        )
        self.db.add(client)
        self.db.flush()
        return client

    def update(self, client_id: int, data: dict[str, Any]) -> Client | None:
        client = self.get(client_id)
        if client is None:
            return None
        nom = str(data.get("nom") or "").strip()[:150]
        if nom:
            client.nom = nom
        client.adresse = str(data.get("adresse") or "").strip()[:255] or None
        client.email_sav = str(data.get("email_sav") or "").strip()[:190] or None
        client.telephone = str(data.get("telephone") or "").strip()[:50] or None
        client.site_url = str(data.get("site_url") or "").strip()[:255] or None
        client.actif = bool(data.get("actif", True))
        self.db.flush()
        return client

    def delete(self, client_id: int) -> None:
        client = self.get(client_id)
        if client is not None:
            self.db.delete(client)
            self.db.flush()

    def resolve_for_client(self, nom: str) -> Client | None:
        """Client actif avec email SAV pour un nom donné, ou None."""
        client = self.by_name(nom)
        if client is None or not client.actif or not client.email_sav:
            return None
        return client

    def sav_index(self) -> dict[str, Client]:
        """Index {nom normalisé → client actif avec email} pour la synchro miroir."""
        index: dict[str, Client] = {}
        for client in self.active():
            if client.email_sav:
                index[_norm(client.nom)] = client
        return index
