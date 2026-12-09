"""SAV de démonstration : trois dossiers RMA à des stades différents.

Uniquement les cas d'usage ``app.application.rma`` (numéro ``RMA-AAAA-…`` réservé
au compteur de documents, événements ``rma_events``, statut produit « SAV » posé
et restauré par l'intégration produit) :
- « ouvert »        : création au statut OPEN + produit(s) ;
- « en réparation » : réception, diagnostic, commentaire interne, IN_REPAIR ;
- « clôturé »       : idem puis prêt à retourner, clôture « Réparé » — le produit
  retrouve son statut antérieur (« Expédié »).

Un dossier de démonstration se reconnaît à son client « DEMO … » et à sa
description préfixée ``[DEMO]`` : s'il existe déjà, il est laissé tel quel.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.rma import (
    add_comment,
    add_item,
    close_case,
    create_case,
    diagnose_item,
    receive_item,
    transition_status,
)
from app.domain.models import RmaCase, User
from app.domain.repositories import ClientRepository
from app.domain.repositories.rma import RmaRepository
from app.domain.rma.constants import (
    ORIGIN_PHONE,
    PRIORITY_HIGH,
    PRIORITY_NORMAL,
    RESOLUTION_REPAIRED,
    STATUS_IN_REPAIR,
    STATUS_OPEN,
    STATUS_READY_TO_RETURN,
    STATUS_RECEIVED,
    STATUS_UNDER_DIAGNOSIS,
    VISIBILITY_CUSTOMER,
)
from scripts.demo_data.contexte import Bilan
from scripts.demo_data.plan import (
    DOSSIERS_SAV,
    STADE_CLOTURE,
    STADE_OUVERT,
    DossierSavDemo,
    serie,
)

RUBRIQUE_SAV = "Dossiers SAV DEMO"


def _existant(db: Session, dossier: DossierSavDemo) -> bool:
    return db.scalar(
        select(RmaCase.id).where(
            RmaCase.client_name == dossier.client,
            RmaCase.description == dossier.description,
        ).limit(1)
    ) is not None


def _instruire(db: Session, admin: User, case: RmaCase) -> None:
    """Réception, diagnostic et commentaire, jusqu'à « En réparation »."""
    transition_status(db, admin, case, STATUS_RECEIVED)
    items = RmaRepository(db).items_of(case.id)
    for item in items:
        receive_item(db, admin, case, item, cosmetic_state="Bon état", accessories="Aucun")
    transition_status(db, admin, case, STATUS_UNDER_DIAGNOSIS)
    for item in items:
        diagnose_item(
            db, admin, case, item,
            diagnosis="Carte d'alimentation défaillante (démo)",
            action_taken="Remplacement de la carte d'alimentation",
            technician=admin,
        )
    add_comment(db, admin, case, content="Démo : pièce en stock, réparation lancée.")
    transition_status(db, admin, case, STATUS_IN_REPAIR)


def _cloturer(db: Session, admin: User, case: RmaCase) -> None:
    """Retour prêt, message visible du client, clôture « Réparé »."""
    for item in RmaRepository(db).items_of(case.id):
        diagnose_item(db, admin, case, item, result="Réparé, testé OK en atelier")
    transition_status(db, admin, case, STATUS_READY_TO_RETURN)
    add_comment(
        db, admin, case,
        content="Démo : votre produit a été réparé et vous est renvoyé.",
        visibility=VISIBILITY_CUSTOMER,
    )
    close_case(db, admin, case, resolution=RESOLUTION_REPAIRED)


def creer_dossiers(db: Session, admin: User, bilan: Bilan) -> None:
    """Crée les dossiers SAV de démonstration absents et les mène à leur stade."""
    clients = ClientRepository(db)
    for dossier in DOSSIERS_SAV:
        if _existant(db, dossier):
            bilan.deja_present(RUBRIQUE_SAV)
            continue
        client = clients.by_name(dossier.client)
        if client is None:
            bilan.avertir(f"Dossier SAV ignoré : client {dossier.client} absent.")
            continue
        case = create_case(
            db, admin,
            client_id=client.id,
            client_name=client.nom,
            status=STATUS_OPEN,
            priority=PRIORITY_HIGH if dossier.stade == STADE_OUVERT else PRIORITY_NORMAL,
            origin=ORIGIN_PHONE,
            contact=dossier.contact,
            description=dossier.description,
        )
        for numero, panne in dossier.pannes:
            add_item(db, admin, case, serial=serie(numero), declared_fault=panne)
        if dossier.stade != STADE_OUVERT:
            _instruire(db, admin, case)
        if dossier.stade == STADE_CLOTURE:
            _cloturer(db, admin, case)
        bilan.cree(RUBRIQUE_SAV)
