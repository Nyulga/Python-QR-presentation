"""Cas d'usage : conversion d'une demande publique ``/sav`` en dossier RMA (D2).

Couche : application. Module métier : SAV / RMA.
Décision PO D2 : le formulaire ``/sav`` et la table ``demandes_sav`` sont
CONSERVÉS comme canal d'entrée client ; ce cas d'usage transforme une demande en
un vrai dossier RMA (origine ``PUBLIC_FORM``) et marque la demande ``en_cours``.

Atomicité : création du dossier + ajout de l'item (série de la demande) + bascule
du statut de la demande vivent dans UNE seule transaction (via les « cœurs » sans
transaction ``create_case_core`` / ``add_item_core``). Un échec ne laisse ni
dossier orphelin, ni demande à moitié convertie.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.application.rma.cases import create_case_core
from app.application.rma.items import add_item_core
from app.core.uow import transaction
from app.domain.models import RmaCase, User
from app.domain.repositories.rma import RmaRepository
from app.domain.repositories.sav import SavRepository
from app.domain.rma.constants import DEFAULT_PRIORITY, ORIGIN_PUBLIC_FORM, STATUS_OPEN
from app.domain.rma.errors import DemandeNotFoundError

# Statut de la demande après conversion (vocabulaire ENUM de ``demandes_sav``).
_DEMANDE_IN_PROGRESS = "en_cours"


def _contact_from_demande(demande) -> str:
    """Compose un contact lisible à partir des coordonnées de la demande."""
    parts = [demande.nom, demande.email, demande.telephone]
    return " · ".join(p for p in (str(x or "").strip() for x in parts) if p)


def convert_demande_to_case(
    db: Session,
    user: User,
    demande_id: int,
    *,
    client_id: int,
    client_name: str,
    year: int | None = None,
    priority: str = DEFAULT_PRIORITY,
) -> RmaCase:
    """Convertit la demande ``demande_id`` en dossier RMA d'origine ``PUBLIC_FORM``.

    Le client (obligatoire pour un dossier) est fourni par l'appelant : une
    demande publique ne porte pas de FK client (juste un nom/e-mail libres), le
    rattachement est un choix humain fait dans l'UI (S3). Le dossier reprend le
    problème (description + défaut déclaré de l'item) et la série de la demande.
    Renseigne ``demande_sav_id``, marque la demande ``en_cours``, émet
    ``EVENT_CASE_CREATED`` (métadonnées : demande d'origine).

    Lève ``DemandeNotFoundError`` si la demande n'existe pas.
    """
    sav_repo = SavRepository(db)
    demande = sav_repo.get(demande_id)
    if demande is None:
        raise DemandeNotFoundError(demande_id)

    serial = str(demande.serial or "").strip()
    probleme = demande.probleme
    contact = _contact_from_demande(demande)
    rma_repo = RmaRepository(db)

    with transaction(db):
        case = create_case_core(
            db,
            user,
            rma_repo,
            client_id=client_id,
            client_name=client_name,
            year=year,
            status=STATUS_OPEN,
            priority=priority,
            origin=ORIGIN_PUBLIC_FORM,
            contact=contact,
            description=probleme,
            demande_sav_id=demande.id,
            origin_metadata={"demande_sav_id": demande.id, "serial": serial or None},
        )
        if serial:
            add_item_core(
                db,
                user,
                case,
                rma_repo,
                serial=serial,
                declared_fault=probleme,
            )
        sav_repo.set_status(demande.id, _DEMANDE_IN_PROGRESS)
    return case


__all__ = ["convert_demande_to_case"]
