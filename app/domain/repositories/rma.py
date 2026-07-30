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

from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session, defer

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
from app.domain.services.public_token import generate_public_token, is_valid_public_token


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

    def remove_item(self, item: RmaItem) -> None:
        """Retire (SUPPRESSION PHYSIQUE) un produit d'un dossier.

        Un ``rma_items`` n'a pas de ``deleted_at`` (contrairement aux
        commentaires et pieces jointes) : retirer un produit ajoute par erreur
        avant traitement est un vrai retrait, pas une trace a conserver. La
        restauration conditionnelle du statut produit est du ressort du cas
        d'usage (lot S2), qui appelle cette methode DANS sa transaction.
        """
        self.db.delete(item)
        self.db.flush()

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
    # Lectures — liste paginee/filtrable (lot S3a)
    # ------------------------------------------------------------------
    # Type de retour choisi : ENTITES ``RmaCase`` (pas des dicts). La vue liste a
    # besoin d'un peu tout (numero, client, statut, priorite, affecte, dates) et
    # le template applique deja le mapping statut->chip ; renvoyer l'entite evite
    # une projection a maintenir en double et reste coherent avec ``items_of`` /
    # ``events_of``. Lecture seule : ni ``commit`` ni ``flush`` (les WHERE ne
    # touchent a rien).

    # Bornes de recherche : la saisie ``query`` est tronquee a 100 caracteres
    # (comme ``error_log``) avant le ``LIKE`` — un filtre, jamais une injection de
    # charge (le ``LIKE '%...%'`` reste index-insensible, c'est assume au volume
    # d'un atelier).
    _QUERY_MAX = 100

    def _filtered(
        self,
        *,
        status: str = "",
        active_only: bool = False,
        client_id: int | None = None,
        assignee_user_id: int | None = None,
        query: str = "",
    ):
        """Construit le ``SELECT`` filtre commun a ``count`` et ``list_recent``.

        Chaque axe n'ajoute sa clause QUE s'il est fourni : une valeur vide /
        ``None`` = « tous » (l'option par defaut des selects HTML). Les trois
        premiers axes sont indexes (cf. modele ``RmaCase``) ; ``query`` est un
        ``LIKE`` sur le numero OU le nom client (snapshot), borne a 100 car.
        """
        stmt = select(RmaCase)
        if status:
            stmt = stmt.where(RmaCase.status == status)
        elif active_only:
            stmt = stmt.where(RmaCase.status.in_(tuple(sorted(ACTIVE_STATUSES))))
        if client_id:
            stmt = stmt.where(RmaCase.client_id == client_id)
        if assignee_user_id:
            stmt = stmt.where(RmaCase.assignee_user_id == assignee_user_id)
        if query:
            like = f"%{str(query).strip()[: self._QUERY_MAX]}%"
            stmt = stmt.where(
                or_(RmaCase.rma_number.like(like), RmaCase.client_name.like(like))
            )
        return stmt

    def _order_for(self, sort: str):
        """Colonnes de tri selon ``sort`` (repli sur ``recent``).

        ``recent`` s'appuie sur ``created_at`` (TOUJOURS renseigne, contrairement
        a ``opened_at`` qui est nul tant que le dossier est en brouillon), avec
        ``id`` en depart de finalite pour un ordre total stable.
        """
        if sort == "status":
            return (RmaCase.status.asc(), RmaCase.id.desc())
        if sort == "oldest":
            return (RmaCase.created_at.asc(), RmaCase.id.asc())
        return (RmaCase.created_at.desc(), RmaCase.id.desc())

    def count(
        self,
        *,
        status: str = "",
        active_only: bool = False,
        client_id: int | None = None,
        assignee_user_id: int | None = None,
        query: str = "",
    ) -> int:
        """Nombre de dossiers correspondant aux filtres (pagination). Lecture seule."""
        stmt = self._filtered(
            status=status,
            active_only=active_only,
            client_id=client_id,
            assignee_user_id=assignee_user_id,
            query=query,
        ).order_by(None)
        return int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)

    def list_recent(
        self,
        limit: int = 50,
        offset: int = 0,
        *,
        status: str = "",
        active_only: bool = False,
        client_id: int | None = None,
        assignee_user_id: int | None = None,
        query: str = "",
        sort: str = "recent",
    ) -> list[RmaCase]:
        """Page de dossiers filtres+tries (entites ``RmaCase``). Lecture seule.

        ``limit`` est borne a [1, 200] et ``offset`` a >= 0 : une URL forgee ne
        peut ni demander une page geante ni un decalage negatif.
        """
        stmt = (
            self._filtered(
                status=status,
                active_only=active_only,
                client_id=client_id,
                assignee_user_id=assignee_user_id,
                query=query,
            )
            .order_by(*self._order_for(sort))
            .limit(max(1, min(int(limit or 50), 200)))
            .offset(max(0, int(offset or 0)))
        )
        return list(self.db.execute(stmt).scalars())

    # ------------------------------------------------------------------
    # Lectures — unitaires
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

    def find_by_demande_sav_id(
        self, demande_sav_id: int, *, for_update: bool = False
    ) -> RmaCase | None:
        """Dossier DÉJÀ issu de cette demande ``demandes_sav``, ou ``None``.

        Garde anti-double-conversion (lot S8, reportée de S7) : ``demande_sav_id``
        n'est pas UNIQUE en base (aucune migration de la chaîne principale n'est
        autorisée dans ce lot), c'est donc le cas d'usage de conversion qui
        vérifie ici, SOUS LE VERROU de la demande (``SavRepository
        .get_for_update``), qu'aucun dossier n'existe déjà.

        ⚠️⚠️ ``for_update=True`` EST INDISPENSABLE À LA GARDE, et ce n'est pas
        une précaution décorative — c'est un défaut RÉEL, trouvé par le test de
        concurrence de ce lot (8 dossiers créés au lieu d'un) :

        MariaDB/InnoDB est en **REPEATABLE READ**. Une lecture NON verrouillante
        sert l'instantané (« read view ») établi à la PREMIÈRE lecture cohérente
        de la transaction — donc, dans une requête web, AVANT la conversion (la
        route a déjà lu l'utilisateur et le client). Le concurrent qui obtient
        enfin le verrou de la demande lirait alors un instantané ANTÉRIEUR au
        commit du gagnant : il ne verrait pas le dossier fraîchement créé et en
        créerait un second. Une lecture VERROUILLANTE, elle, est une « current
        read » : elle voit le dernier état commité, quel que soit l'instantané.
        L'index de la clé étrangère ``demande_sav_id`` (créé d'office par InnoDB)
        borne le verrou à la valeur visée — aucun balayage complet de table.

        Le paramètre reste optionnel (défaut ``False``) pour les lectures
        purement informatives, qui n'ont pas à verrouiller.

        ``.limit(1)`` volontaire plutôt que ``scalar_one_or_none`` : si une base
        historique portait déjà deux dossiers pour une même demande (état
        antérieur à cette garde), la lecture ne doit pas exploser en 500 — elle
        doit constater « déjà converti » et refuser.
        """
        statement = (
            select(RmaCase)
            .where(RmaCase.demande_sav_id == demande_sav_id)
            .order_by(RmaCase.id.asc())
            .limit(1)
        )
        if for_update:
            # ``populate_existing`` : si un dossier de cette demande traînait déjà
            # dans l'identity map (chargé plus tôt dans la requête), l'ORM
            # renverrait l'objet mémorisé SANS rafraîchir ses attributs — la
            # « current read » serait alors annulée côté Python.
            statement = statement.with_for_update().execution_options(
                populate_existing=True
            )
        return self.db.scalar(statement)

    def find_by_public_token(self, public_token: str) -> RmaCase | None:
        """Dossier par jeton public opaque, ou ``None`` (surface publique S5).

        PIÈGE FERMÉ ICI (lot S5) — une comparaison SQLAlchemy avec ``None`` ne
        compare pas, elle teste la NULLITÉ :

        ``find_by_public_token(None)`` produirait
        ``WHERE rma_cases.public_token IS NULL``, c'est-à-dire exactement
        l'ensemble des dossiers **RÉVOQUÉS** (S4 passe le jeton à ``NULL`` à la
        révocation). Un appel avec ``None`` inverserait donc la révocation, et
        deux dossiers révoqués suffiraient à lever ``MultipleResultsFound`` →
        500. Rien ne l'appelle ainsi aujourd'hui ; le lot qui ouvre la surface
        publique est celui qui ferme la porte.

        La garde REFUSE TÔT tout ce qui n'est pas un jeton bien formé — ``None``,
        ``""`` et toute valeur fantaisiste — **avant** la moindre requête SQL.
        """
        if not is_valid_public_token(public_token):
            return None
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

    def find_item(self, case_id: int, item_id: int) -> RmaItem | None:
        """Produit d'un dossier donné, ou ``None`` (garde anti-IDOR)."""
        return self.db.execute(
            select(RmaItem).where(
                (RmaItem.id == item_id) & (RmaItem.rma_case_id == case_id)
            )
        ).scalar_one_or_none()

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
        d'apercu (S3) passe par ``attachments_preview`` (sans ``content``).
        """
        query = select(RmaAttachment).where(RmaAttachment.rma_case_id == case_id)
        if not include_deleted:
            query = query.where(RmaAttachment.deleted_at.is_(None))
        return list(self.db.execute(query.order_by(RmaAttachment.id)).scalars())

    def attachments_preview(
        self, case_id: int, *, include_deleted: bool = False
    ) -> list[dict[str, object]]:
        """Apercu des pieces jointes SANS le binaire (lot S3b).

        INVARIANT : le ``content`` (LONGBLOB, jusqu'a 20 Mo par piece) ne doit
        JAMAIS transiter par une liste. La projection ne SELECT que les colonnes
        d'affichage ; le binaire n'existe que sur le chemin de telechargement
        (``get_attachment_content``). Lecture seule.
        """
        query = select(
            RmaAttachment.id,
            RmaAttachment.rma_item_id,
            RmaAttachment.filename,
            RmaAttachment.content_type,
            RmaAttachment.size_bytes,
            RmaAttachment.kind,
            RmaAttachment.visibility,
            RmaAttachment.uploaded_by_username,
            RmaAttachment.created_at,
        ).where(RmaAttachment.rma_case_id == case_id)
        if not include_deleted:
            query = query.where(RmaAttachment.deleted_at.is_(None))
        return [
            {
                "id": row.id,
                "rma_item_id": row.rma_item_id,
                "filename": row.filename,
                "content_type": row.content_type,
                "size_bytes": row.size_bytes,
                "kind": row.kind,
                "visibility": row.visibility,
                "uploaded_by": row.uploaded_by_username,
                "created_at": row.created_at,
            }
            for row in self.db.execute(query.order_by(RmaAttachment.id))
        ]

    def find_attachment(self, case_id: int, attachment_id: int) -> RmaAttachment | None:
        """Piece jointe d'UN dossier donne, ou ``None`` (lot S3b).

        ANTI-IDOR : le dossier fait partie du critere, il n'est pas verifie apres
        coup — une piece d'un autre dossier est introuvable par construction.
        Les pieces supprimees logiquement sont EXCLUES (une piece supprimee
        n'est plus ni telechargeable ni re-supprimable).

        Le binaire est DIFFERE (``defer``) : ce getter sert les chemins qui n'ont
        pas besoin du contenu (suppression). Le telechargement passe par
        ``get_attachment_content``.
        """
        return self.db.execute(
            select(RmaAttachment)
            .options(defer(RmaAttachment.content))
            .where(
                (RmaAttachment.id == attachment_id)
                & (RmaAttachment.rma_case_id == case_id)
                & RmaAttachment.deleted_at.is_(None)
            )
        ).scalar_one_or_none()

    def get_attachment_content(
        self, case_id: int, attachment_id: int
    ) -> tuple[bytes, str, str | None] | None:
        """Binaire + type + nom d'une piece jointe d'UN dossier, ou ``None``.

        Equivalent RMA de ``DeliveryNoteRepository.get_photo``, avec le dossier
        DANS le critere (anti-IDOR, cf. ``find_attachment``) et l'exclusion des
        pieces supprimees logiquement.

        Le ``content_type`` renvoye est celui STOCKE (deduit des magic bytes a
        l'upload par le cas d'usage S2) : jamais devine depuis le nom de fichier.
        """
        row = self.db.execute(
            select(
                RmaAttachment.content,
                RmaAttachment.content_type,
                RmaAttachment.filename,
            ).where(
                (RmaAttachment.id == attachment_id)
                & (RmaAttachment.rma_case_id == case_id)
                & RmaAttachment.deleted_at.is_(None)
            )
        ).one_or_none()
        if row is None or not row.content:
            return None
        return bytes(row.content), (row.content_type or "application/octet-stream"), row.filename

    def find_comment(self, case_id: int, comment_id: int) -> RmaComment | None:
        """Commentaire d'UN dossier donne, ou ``None`` (lot S3b).

        Meme garde anti-IDOR que ``find_attachment`` : le dossier est dans le
        critere. Les commentaires deja supprimes sont EXCLUS (la suppression
        logique reste idempotente cote cas d'usage ; ici elle est simplement
        sans objet).
        """
        return self.db.execute(
            select(RmaComment).where(
                (RmaComment.id == comment_id)
                & (RmaComment.rma_case_id == case_id)
                & RmaComment.deleted_at.is_(None)
            )
        ).scalar_one_or_none()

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

    def serial_exists_in_case(self, case_id: int, serial_normalized: str) -> bool:
        """Ce dossier porte-t-il DEJA un item avec cette serie ? (pre-check doublon)

        Sert au cas d'usage ``add_item`` a rejeter le doublon avec une erreur
        metier lisible AVANT le ``flush`` (la contrainte UNIQUE reste le filet de
        securite contre une course). Une serie vide/``None`` n'est jamais un
        doublon (plusieurs items sans serie coexistent, cf. UNIQUE composite +
        NULL).
        """
        if not serial_normalized:
            return False
        return bool(
            self.db.execute(
                select(
                    exists().where(
                        (RmaItem.rma_case_id == case_id)
                        & (RmaItem.serial_normalized == serial_normalized)
                    )
                )
            ).scalar()
        )

    def previous_statuses_for_serial_in_active_cases(
        self, serial_normalized: str, *, exclude_case_id: int | None = None
    ) -> list[str]:
        """Statuts produit ANTERIEURS memorises par les AUTRES dossiers actifs
        portant cette serie (les ``NULL`` sont exclus), du plus ancien au plus
        recent.

        Sert au cas d'usage a retrouver le VRAI statut d'origine d'un produit
        deja pris en charge ailleurs (deja en ``SAV``), pour ne pas memoriser
        ``"SAV"`` comme statut a restaurer (cadrage S2 §5). Le repository ne
        connait pas le statut ``SAV`` : c'est l'application qui filtre.
        """
        if not serial_normalized:
            return []
        condition = (
            (RmaItem.serial_normalized == serial_normalized)
            & (RmaItem.rma_case_id == RmaCase.id)
            & RmaCase.status.in_(tuple(sorted(ACTIVE_STATUSES)))
            & RmaItem.previous_product_status.is_not(None)
        )
        if exclude_case_id is not None:
            condition = condition & (RmaCase.id != exclude_case_id)
        rows = self.db.execute(
            select(RmaItem.previous_product_status)
            .where(condition)
            .order_by(RmaItem.id)
        ).scalars()
        return [str(value) for value in rows]

    def count_attachments(self, case_id: int, *, include_deleted: bool = False) -> int:
        """Nombre de pieces jointes d'un dossier (les supprimees EXCLUES par
        defaut) — sert au controle du quota par dossier (cas d'usage S2), sans
        charger les binaires."""
        query = select(func.count()).select_from(RmaAttachment).where(
            RmaAttachment.rma_case_id == case_id
        )
        if not include_deleted:
            query = query.where(RmaAttachment.deleted_at.is_(None))
        return int(self.db.execute(query).scalar() or 0)
