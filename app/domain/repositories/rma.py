"""Acces aux donnees du module SAV / RMA (dossiers, produits, journal, etc.).

Role du fichier : encapsuler les requetes des cinq tables ``rma_*``. Couche
infrastructure (detail SQL/ORM) ; les regles metier vivent dans
``app/domain/rma/`` (machine a etats, numerotation) et les cas d'usage arriveront
en S2.

PERIMETRE DU LOT S1 — couche d'acces MINIMALE, volontairement pauvre : de quoi
ecrire et relire le socle, et rien de plus. Ne sont PAS ici (et c'est
intentionnel) : la verification des permissions, la validation des transitions,
la vue paginee/filtrable (S3), la verification des magic bytes et des quotas de
pieces jointes (S2), le recalcul du statut produit (S2). Ce module n'est
reference par AUCUNE route : le socle est DORMANT.

Regle de transaction du projet (SKILL §10) : **aucun ``commit`` ici**. Seulement
des ``flush`` quand l'identifiant genere est necessaire. La transaction
appartient a la couche appelante (``transaction(db)`` / ``app/core/uow.py``).

Invariant APPEND-ONLY : ``rma_events`` n'expose que ``add_event`` et des
lectures. Aucune methode de mise a jour ou de suppression d'evenement ne doit
etre ajoutee par un lot ulterieur.

Invariant NUMERO IMMUABLE : ``rma_number`` est attribue a la creation et
n'apparait dans AUCUNE signature de mise a jour.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.domain.models import (
    RmaAttachment,
    RmaCase,
    RmaComment,
    RmaEvent,
    RmaItem,
    utc_now,
)
from app.domain.repositories.document_counter import DocumentCounterRepository
from app.domain.rma.constants import (
    ACTIVE_STATUSES,
    DEFAULT_ORIGIN,
    DEFAULT_PRIORITY,
    DEFAULT_VISIBILITY,
    STATUS_DRAFT,
)
from app.domain.services.public_token import generate_public_token


class RmaRepository:
    """Lectures et ecritures elementaires des dossiers SAV.

    Ne valide pas le vocabulaire (statut/priorite/origine) : c'est le role des
    cas d'usage, qui s'appuient sur ``app/domain/rma/``. Ce repository suppose
    ses entrees deja normalisees par l'appelant.
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    # ------------------------------------------------------------------
    # Ecritures
    # ------------------------------------------------------------------
    def create_case(
        self,
        *,
        year: int,
        client_id: int,
        client_name: str,
        status: str = STATUS_DRAFT,
        priority: str = DEFAULT_PRIORITY,
        origin: str = DEFAULT_ORIGIN,
        contact: str | None = None,
        description: str | None = None,
        opened_at: datetime | None = None,
        demande_sav_id: int | None = None,
        created_by_user_id: int | None = None,
        created_by_username: str | None = None,
    ) -> RmaCase:
        """Cree un dossier : reserve le numero de l'annee et pose le jeton public.

        ``year`` est fourni par l'appelant (jamais ``date.today()`` ici) : c'est
        lui qui determine la file de numerotation, donc le reset annuel (D5).

        Le numero est reserve DANS la transaction courante : le verrou du
        compteur est tenu jusqu'au ``commit`` de l'appelant, ce qui serialise
        deux creations simultanees. Un rollback laisse un TROU de numerotation —
        acceptable ; une reutilisation ne le serait pas.

        Le jeton public est pose des la creation (il sert au QR de l'etiquette,
        S4). La colonne reste nullable pour permettre la revocation.

        Effet de bord : ecritures BD via ``flush`` (jamais de ``commit``).
        """
        case = RmaCase(
            rma_number=DocumentCounterRepository(self.db).reserve_next_rma_number(year),
            client_id=client_id,
            client_name=client_name,
            contact=contact,
            status=status,
            priority=priority,
            origin=origin,
            description=description,
            opened_at=opened_at,
            public_token=generate_public_token(),
            demande_sav_id=demande_sav_id,
            created_by_user_id=created_by_user_id,
            created_by_username=created_by_username,
            created_at=utc_now(),
        )
        self.db.add(case)
        self.db.flush()
        return case

    def add_item(
        self,
        case: RmaCase,
        *,
        product_id: int | None = None,
        serial_normalized: str | None = None,
        bundle_id: int | None = None,
        declared_fault: str | None = None,
        previous_product_status: str | None = None,
    ) -> RmaItem:
        """Ajoute un produit au dossier.

        Le refus du DOUBLON de serie est porte par la contrainte
        ``UNIQUE(rma_case_id, serial_normalized)`` : un second ajout de la meme
        serie leve ``IntegrityError`` au ``flush``. Le message utilisateur est du
        ressort du cas d'usage (S2), qui verifiera en amont ; la contrainte reste
        le filet de securite contre une course entre deux requetes.
        """
        item = RmaItem(
            rma_case_id=case.id,
            product_id=product_id,
            serial_normalized=serial_normalized,
            bundle_id=bundle_id,
            declared_fault=declared_fault,
            previous_product_status=previous_product_status,
            created_at=utc_now(),
        )
        self.db.add(item)
        self.db.flush()
        return item

    def add_event(
        self,
        case: RmaCase,
        *,
        event_type: str,
        rma_item_id: int | None = None,
        user_id: int | None = None,
        username: str | None = None,
        role: str | None = None,
        description: str | None = None,
        old_values: str | None = None,
        new_values: str | None = None,
        event_metadata: str | None = None,
    ) -> RmaEvent:
        """Ajoute une ligne au journal du dossier (**seule ecriture possible**).

        ``old_values`` / ``new_values`` / ``event_metadata`` sont attendus deja
        serialises en JSON par l'appelant, et deja rediges (aucun secret, aucune
        donnee personnelle superflue) : ce repository ne relit pas leur contenu.
        """
        event = RmaEvent(
            rma_case_id=case.id,
            rma_item_id=rma_item_id,
            event_type=event_type,
            user_id=user_id,
            username=username,
            role=role,
            description=description,
            old_values=old_values,
            new_values=new_values,
            event_metadata=event_metadata,
            created_at=utc_now(),
        )
        self.db.add(event)
        self.db.flush()
        return event

    def add_comment(
        self,
        case: RmaCase,
        *,
        content: str | None,
        visibility: str = DEFAULT_VISIBILITY,
        author_user_id: int | None = None,
        author_username: str | None = None,
    ) -> RmaComment:
        """Ajoute un commentaire (``internal`` par defaut — jamais public par accident)."""
        comment = RmaComment(
            rma_case_id=case.id,
            author_user_id=author_user_id,
            author_username=author_username,
            content=content,
            visibility=visibility,
            created_at=utc_now(),
        )
        self.db.add(comment)
        self.db.flush()
        return comment

    def soft_delete_comment(self, comment: RmaComment, *, when: datetime | None = None) -> None:
        """Marque un commentaire comme supprime (decision PO D7 : jamais de DELETE).

        Idempotent : un commentaire deja supprime garde sa date d'origine.
        """
        if comment.deleted_at is None:
            comment.deleted_at = when or utc_now()
            self.db.flush()

    def add_attachment(
        self,
        case: RmaCase,
        *,
        content: bytes,
        kind: str,
        visibility: str = DEFAULT_VISIBILITY,
        rma_item_id: int | None = None,
        content_type: str | None = None,
        filename: str | None = None,
        uploaded_by_user_id: int | None = None,
        uploaded_by_username: str | None = None,
    ) -> RmaAttachment:
        """Stocke une piece jointe telle quelle (LONGBLOB en base).

        ⚠️ AUCUNE validation de contenu a ce stade : la verification des magic
        bytes, les types autorises et les quotas sont REPORTES en S2 (decision du
        brief S1), en meme temps que la surface d'upload. Ne pas brancher ce
        point d'entree sur une route sans eux.

        ``size_bytes`` est derive du contenu (jamais d'une valeur declaree par le
        client, qui pourrait mentir).
        """
        attachment = RmaAttachment(
            rma_case_id=case.id,
            rma_item_id=rma_item_id,
            content=content,
            content_type=content_type,
            filename=filename,
            size_bytes=len(content),
            kind=kind,
            visibility=visibility,
            uploaded_by_user_id=uploaded_by_user_id,
            uploaded_by_username=uploaded_by_username,
            created_at=utc_now(),
        )
        self.db.add(attachment)
        self.db.flush()
        return attachment

    def soft_delete_attachment(
        self, attachment: RmaAttachment, *, when: datetime | None = None
    ) -> None:
        """Marque une piece jointe comme supprimee (D7 : suppression LOGIQUE).

        Le binaire reste en base : c'est assume (une piece d'un dossier SAV est
        une preuve). Une purge physique serait une decision separee, avec sa
        propre migration et son propre audit.
        """
        if attachment.deleted_at is None:
            attachment.deleted_at = when or utc_now()
            self.db.flush()

    # ------------------------------------------------------------------
    # Lectures
    # ------------------------------------------------------------------
    def find_by_id(self, case_id: int) -> RmaCase | None:
        """Dossier par identifiant technique, ou ``None``."""
        return self.db.get(RmaCase, case_id)

    def find_by_number(self, rma_number: str) -> RmaCase | None:
        """Dossier par numero ``RMA-AAAA-XXXXXX``, ou ``None``.

        Aucune validation de format ici : l'appelant filtre en amont avec
        ``is_valid_rma_number`` pour rejeter tot une saisie fantaisiste.
        """
        return self.db.execute(
            select(RmaCase).where(RmaCase.rma_number == rma_number)
        ).scalar_one_or_none()

    def find_by_public_token(self, public_token: str) -> RmaCase | None:
        """Dossier par jeton public opaque, ou ``None`` (surface publique S5)."""
        return self.db.execute(
            select(RmaCase).where(RmaCase.public_token == public_token)
        ).scalar_one_or_none()

    def items_of(self, case_id: int) -> list[RmaItem]:
        """Produits d'un dossier, dans l'ordre d'ajout."""
        return list(
            self.db.execute(
                select(RmaItem).where(RmaItem.rma_case_id == case_id).order_by(RmaItem.id)
            ).scalars()
        )

    def events_of(self, case_id: int) -> list[RmaEvent]:
        """Journal d'un dossier, du plus ancien au plus recent (ordre d'ecriture)."""
        return list(
            self.db.execute(
                select(RmaEvent).where(RmaEvent.rma_case_id == case_id).order_by(RmaEvent.id)
            ).scalars()
        )

    def comments_of(self, case_id: int, *, include_deleted: bool = False) -> list[RmaComment]:
        """Commentaires d'un dossier ; les supprimes sont EXCLUS par defaut.

        ⚠️ Ne filtre PAS sur la visibilite : c'est a la lecture PUBLIQUE (S5) de
        ne retenir que ``customer``. Un appelant public qui utiliserait cette
        methode telle quelle exposerait les commentaires internes.
        """
        query = select(RmaComment).where(RmaComment.rma_case_id == case_id)
        if not include_deleted:
            query = query.where(RmaComment.deleted_at.is_(None))
        return list(self.db.execute(query.order_by(RmaComment.id)).scalars())

    def attachments_of(self, case_id: int, *, include_deleted: bool = False) -> list[RmaAttachment]:
        """Pieces jointes d'un dossier ; les supprimees sont EXCLUES par defaut.

        Charge le binaire : reserve aux usages qui en ont besoin. Une liste
        d'apercu (S3) passera par une projection sans ``content``.
        """
        query = select(RmaAttachment).where(RmaAttachment.rma_case_id == case_id)
        if not include_deleted:
            query = query.where(RmaAttachment.deleted_at.is_(None))
        return list(self.db.execute(query.order_by(RmaAttachment.id)).scalars())

    def has_other_active_case_for_serial(
        self, serial_normalized: str, *, exclude_case_id: int | None = None
    ) -> bool:
        """Existe-t-il un AUTRE dossier ACTIF portant cette serie ? (cadrage §3.6)

        « Actif » = statut hors ``CLOSED``/``CANCELLED`` (``ACTIVE_STATUSES``).
        Sert a la cloture : le statut produit anterieur n'est restaure que si
        plus aucun autre dossier ne retient le produit en SAV. Sert aussi a
        avertir a l'ajout d'un produit deja pris en charge ailleurs.

        ``exclude_case_id`` retire le dossier courant du calcul (sans quoi un
        dossier se bloquerait lui-meme).
        """
        if not serial_normalized:
            return False
        condition = (
            (RmaItem.serial_normalized == serial_normalized)
            & (RmaItem.rma_case_id == RmaCase.id)
            & RmaCase.status.in_(tuple(sorted(ACTIVE_STATUSES)))
        )
        if exclude_case_id is not None:
            condition = condition & (RmaCase.id != exclude_case_id)
        return bool(self.db.execute(select(exists().where(condition))).scalar())
