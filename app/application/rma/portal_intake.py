"""Cas d'usage : RELÈVE de la boîte aux lettres SAV du portail (lot S8).

Couche : application. Module métier : SAV / RMA.

Placé ICI, et non dans ``app/application/portal/`` : la relève ÉCRIT dans la base
PRINCIPALE (``demandes_sav``), donc elle a besoin d'une ``Session`` SQLAlchemy —
ce que le garde-fou d'architecture ``tests/test_portal_architecture.py`` interdit
au paquet ``portal`` (cas d'usage purs, dépendants des seuls ports). Même
arbitrage, même raison que ``app/application/settings/portal_auto_grant.py`` :
c'est un point de CÂBLAGE, là où les services purs rencontrent les moteurs.

⛔ Décision PO **D9** — LA PROMESSE CENTRALE DU LOT : relever une boîte n'est PAS
créer un dossier. Ce module crée UNE LIGNE ``demandes_sav`` au statut
``nouvelle`` et rien d'autre. Il n'importe ni ``create_case``, ni
``convert_demande_to_case``, ni ``RmaRepository`` — un ``RmaCase`` n'existe
qu'après le clic d'un humain sur ``/sav/demandes``. Un test explicite verrouille
cette absence.

Sens de la traversée : le geste part de l'INTÉRIEUR. L'intranet lit la base
portail qu'il administre déjà (compte ``apsys_portal_admin``, ``portal_engine()``)
et recopie. Aucune requête ne va du public vers l'intranet, aucun droit nouveau
n'est donné à l'application publique.

⚠️ DEUX BASES, PAS DE TRANSACTION DISTRIBUÉE. L'arbitrage, argumenté :
- la transaction PORTAIL encadre l'écriture principale (verrou de ligne pris
  avant, marquage ``collected`` après — cf. ``collect_one``) ;
- si l'écriture principale échoue, la transaction portail est annulée : la
  demande reste ``pending``, elle sera relevée au passage suivant ;
- si le processus MEURT entre l'écriture principale (commitée) et le marquage
  portail, la ligne ``demandes_sav`` existe et la demande reste ``pending`` :
  le passage suivant la RETROUVE (clé naturelle ``(serial, email, created_at)``,
  cf. ``SavRepository.find_collected_from_portal``) au lieu d'en créer une
  seconde, puis termine le marquage ;
- CHOIX ASSUMÉ : jamais de perte silencieuse d'une demande client, quitte à
  retenter. L'inverse (marquer d'abord, écrire ensuite) ferait disparaître une
  demande sans trace — inacceptable pour un canal client.
La relève est donc IDEMPOTENTE : la relancer ne duplique rien.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from functools import partial

from sqlalchemy.orm import Session

from app.application.rma.attachments import add_attachment
from app.core.config import get_settings
from app.core.logging import record_system_event
from app.core.uow import transaction
from app.domain.models import RmaCase, User
from app.domain.portal.entities import PortalSavRequest, PortalSavRequestPhoto
from app.domain.portal.ports import PortalSavRequestRepositoryPort
from app.domain.portal.rules import utc_now
from app.domain.portal_db import portal_engine
from app.domain.portal_repositories.portal_sav_requests import SqlPortalSavRequestRepository
from app.domain.repositories.logger import ProductLogger
from app.domain.repositories.sav import SavRepository
from app.domain.rma.constants import ATTACHMENT_KIND_PHOTO, VISIBILITY_CUSTOMER
from app.domain.rma.errors import AttachmentValidationError

logger = logging.getLogger(__name__)

# Action du journal produit (``logs_produits``) écrite à la relève — décision PO
# P-3. Distincte de ``sav_created`` (ancien formulaire public anonyme, éteint) :
# la provenance doit rester lisible dans le journal.
LOG_ACTION_COLLECTED = "sav_portal_collected"


@dataclass(frozen=True, slots=True)
class PortalIntakeSummary:
    """Bilan d'un passage de relève."""

    collected: int = 0
    skipped: int = 0
    failed: int = 0

    @property
    def touched(self) -> int:
        return self.collected + self.failed


def _portal_requests_repository() -> PortalSavRequestRepositoryPort | None:
    """Repository portail sur le moteur intranet, ou ``None`` si non configuré.

    Portail non configuré (``APSYS_PORTAL_DB_*`` absents) = fonctionnalité
    DÉSACTIVÉE, pas une erreur : état neutre, aucune exception, démarrage intact
    (même convention que le miroir et la base Legacy).
    """
    engine = portal_engine()
    if engine is None:
        return None
    return SqlPortalSavRequestRepository(engine)


def collect_portal_sav_requests(
    db: Session,
    *,
    limit: int | None = None,
    requests_repository: PortalSavRequestRepositoryPort | None = None,
) -> PortalIntakeSummary:
    """Relève les demandes ``pending`` de la boîte portail vers ``demandes_sav``.

    ⛔ Ne crée AUCUN dossier RMA (D9) : chaque demande devient une ligne
    ``demandes_sav`` au statut ``nouvelle``, qu'un humain convertira — ou pas.

    Best-effort par demande : une demande en échec est journalisée et laissée
    ``pending`` (elle sera retentée) sans interrompre le lot. ``requests_repository``
    est injectable pour les tests ; par défaut, le moteur portail réel.
    """
    repository = requests_repository or _portal_requests_repository()
    if repository is None:
        return PortalIntakeSummary()

    settings = get_settings()
    batch = limit if limit is not None else settings.portal_sav_intake_batch_size
    try:
        pending = repository.claim_next_pending(limit=batch)
    except Exception:  # noqa: BLE001 — base portail injoignable : état neutre
        logger.warning("Relève SAV portail : boîte illisible, passage ignoré.", exc_info=True)
        return PortalIntakeSummary()

    collected = skipped = failed = 0
    for request in pending:
        try:
            result = repository.collect_one(
                request.id, persist_to_intranet=partial(_persist_demande, db)
            )
        except Exception:  # noqa: BLE001 — best-effort demande par demande
            failed += 1
            logger.warning(
                "Relève SAV portail : demande portail id=%s non relevée (laissée en attente).",
                request.id,
                exc_info=True,
            )
            continue
        if result is None:
            skipped += 1  # relevée entre-temps par un autre passage (idempotence)
        else:
            collected += 1

    summary = PortalIntakeSummary(collected=collected, skipped=skipped, failed=failed)
    if collected:
        # Journal intranet (P-3) : une entrée d'observabilité par passage
        # PRODUCTIF, regroupée par catégorie côté mini-Sentry (aucun spam).
        record_system_event(
            "portal",
            f"Relève SAV portail : {collected} demande(s) client relevée(s) et "
            f"déposée(s) dans les demandes SAV (aucun dossier créé).",
            severity="info",
            metadata={"collected": collected, "skipped": skipped, "failed": failed},
        )
    if failed:
        record_system_event(
            "portal",
            f"Relève SAV portail : {failed} demande(s) client non relevée(s) — "
            f"laissée(s) en attente, nouvelle tentative au prochain passage.",
            severity="warning",
            metadata={"failed": failed, "collected": collected},
        )
    return summary


def _persist_demande(db: Session, request: PortalSavRequest) -> int:
    """Écrit (ou retrouve) la ligne ``demandes_sav`` d'une demande portail.

    Appelé PAR ``collect_one``, sous le verrou de la ligne portail. Renvoie
    l'identifiant de la ligne principale — créée à ce passage, ou retrouvée si un
    passage précédent était mort juste après l'avoir écrite (idempotence, cf.
    l'en-tête du module).

    ⛔ Statut ``nouvelle``, et rien de plus : aucun dossier, aucun numéro RMA.

    ⚠️ Pourquoi la recherche ci-dessous n'a PAS besoin d'être verrouillante — la
    question se pose, puisque la garde anti-double-conversion, elle, en a eu
    besoin (cf. ``convert_demande_to_case``) :

    on n'arrive ici QUE sous le verrou de la ligne portail, et seulement si son
    état est ``pending``. Or aucun autre processus ne peut avoir écrit une ligne
    pour cette demande ET l'avoir marquée : le marquage se fait sous ce même
    verrou. La seule ligne que la recherche puisse devoir retrouver est donc celle
    d'une tentative MORTE, nécessairement antérieure à cet appel — donc visible de
    l'instantané courant, même sous REPEATABLE READ. Verrouiller ici serait en
    outre nuisible : ``(serial, email, created_at)`` n'est pas indexé, une lecture
    verrouillante balayerait et verrouillerait toute la table ``demandes_sav``.
    """
    sav_repo = SavRepository(db)
    existing = sav_repo.find_collected_from_portal(
        serial=request.normalized_serial,
        email=request.contact_email,
        created_at=request.submitted_at,
    )
    if existing is not None:
        return int(existing.id)

    with transaction(db):
        demande = sav_repo.create_from_portal(
            serial=request.normalized_serial,
            nom=request.contact_name,
            email=request.contact_email,
            telephone=request.contact_phone,
            probleme=request.problem_description,
            created_at=request.submitted_at,
        )
        # Journal produit (P-3), dans la MÊME transaction que la demande : une
        # demande relevée sans trace, ou une trace sans demande, seraient deux
        # incohérences. Aucune coordonnée client ici (le journal produit est
        # consulté largement) — seulement de quoi remonter à la demande.
        ProductLogger(db).log(
            None,
            request.normalized_serial or "*",
            LOG_ACTION_COLLECTED,
            None,
            {
                "demande_sav_id": demande.id,
                "portal_request_key": request.public_key,
                "photos": request.photo_count,
            },
        )
    return int(demande.id)


def run_portal_sav_intake_once() -> PortalIntakeSummary:
    """Relève un lot depuis une session PROPRE — point d'entrée de la boucle de fond.

    Ouvre et referme sa propre session (la boucle de fond n'a pas de requête HTTP
    dont hériter), et n'échoue jamais bruyamment : une panne de la base portail
    ne doit pas tuer la tâche de fond de l'intranet.
    """
    from app.core.database import SessionLocal

    db = SessionLocal()
    try:
        return collect_portal_sav_requests(db)
    except Exception:  # noqa: BLE001 — tâche de fond : jamais d'exception qui remonte
        logger.warning("Relève SAV portail : passage en échec complet.", exc_info=True)
        return PortalIntakeSummary()
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Photos : recopie en pièces jointes du dossier, À LA CONVERSION
#
# ⚠️ ÉCART AU BRIEF, DÉCLARÉ (note de livraison §écarts) : le brief §3.3 demande
# que les photos soient recopiées « vers la base principale, comme pièces
# jointes de la demande » DÈS LA RELÈVE. C'est impossible sans violer une
# contrainte plus forte du même brief : la base principale n'a AUCUNE table de
# pièces jointes rattachable à une ``demandes_sav`` (``rma_attachments.rma_case_id``
# est NOT NULL vers ``rma_cases``), et créer un dossier à la relève violerait D9,
# tandis que créer une table dans la chaîne principale violerait « aucune
# migration hors de la chaîne portail ».
# Les photos restent donc dans la base PORTAIL jusqu'à la conversion, où le
# dossier existe enfin : elles y sont recopiées en pièces jointes VISIBLES PAR
# LE CLIENT (il en est l'auteur), photo par photo et de façon idempotente
# (``transferred_at``). Avant conversion, elles sont consultables depuis
# l'intranet, servies depuis la base portail — l'humain décide avec les preuves
# sous les yeux.
# ---------------------------------------------------------------------------


def transfer_portal_photos_to_case(
    db: Session,
    user: User,
    case: RmaCase,
    demande_id: int,
    *,
    requests_repository: PortalSavRequestRepositoryPort | None = None,
) -> int:
    """Recopie les photos de la demande portail en pièces jointes du dossier.

    Renvoie le nombre de photos effectivement attachées. Idempotent : une photo
    déjà transférée (``transferred_at`` non nul) est ignorée, donc un second
    appel ne duplique rien.

    Best-effort : une photo refusée par ``add_attachment`` (quota du dossier
    atteint, signature devenue illisible) est journalisée et laissée NON
    transférée — elle reste consultable côté portail. Le dossier, lui, est déjà
    créé : une photo manquante ne doit pas défaire une conversion réussie.

    Le contenu est REVALIDÉ par ``add_attachment`` (magic bytes, taille, quota) :
    défense en profondeur, même si le dépôt l'avait déjà fait.
    """
    repository = requests_repository or _portal_requests_repository()
    if repository is None:
        return 0
    try:
        request = repository.get_by_demande_id(demande_id)
        if request is None:
            return 0  # demande non issue du portail : rien à recopier
        photos = repository.photos_of(
            request.id, with_content=True, pending_transfer_only=True
        )
    except Exception:  # noqa: BLE001 — base portail injoignable : rien à recopier
        logger.warning(
            "Conversion : photos portail illisibles pour la demande id=%s.",
            demande_id,
            exc_info=True,
        )
        return 0

    attached = 0
    for photo in photos:
        try:
            add_attachment(
                db,
                user,
                case,
                content=photo.content or b"",
                kind=ATTACHMENT_KIND_PHOTO,
                filename=photo.original_filename,
                # Le client est l'AUTEUR de la photo : la lui cacher n'aurait
                # aucun sens (S5 la lui montrera sur la page publique du dossier).
                visibility=VISIBILITY_CUSTOMER,
            )
        except AttachmentValidationError:
            logger.warning(
                "Conversion : photo portail id=%s refusée à l'attachement "
                "(laissée non transférée).",
                photo.id,
            )
            continue
        except Exception:  # noqa: BLE001 — best-effort ASSUMÉ, et c'est le point
            # Le dossier est DÉJÀ créé et commité : une panne de stockage sur une
            # photo (paquet MariaDB trop petit, base pleine) ne doit pas produire
            # un 500 sur une conversion RÉUSSIE. La photo reste non transférée et
            # consultable depuis la demande ; l'incident est tracé.
            logger.warning(
                "Conversion : échec du transfert de la photo portail id=%s "
                "(dossier %s déjà créé, photo laissée côté portail).",
                photo.id,
                getattr(case, "rma_number", "?"),
                exc_info=True,
            )
            continue
        # Marqué APRÈS l'attachement : si le marquage échoue, la photo sera
        # simplement re-proposée — jamais perdue (le doublon éventuel est
        # visible et corrigeable, l'absence ne l'est pas).
        repository.mark_photo_transferred(photo.id, at=utc_now())
        attached += 1
    return attached


def portal_photo_counts(
    demande_ids: list[int],
    *,
    requests_repository: PortalSavRequestRepositoryPort | None = None,
) -> dict[int, int]:
    """``demandes_sav.id -> nombre de photos`` pour la liste ``/sav/demandes``.

    État neutre si le portail n'est pas configuré ou si la boîte est illisible :
    dictionnaire vide, aucun écran cassé pour une base secondaire absente.
    """
    repository = requests_repository or _portal_requests_repository()
    if repository is None:
        return {}
    try:
        return repository.photo_counts_by_demande_ids(demande_ids)
    except Exception:  # noqa: BLE001 — écran intranet : jamais bloqué par le portail
        logger.warning("Compteur de photos portail illisible.", exc_info=True)
        return {}


def portal_photos_for_demande(
    demande_id: int,
    *,
    requests_repository: PortalSavRequestRepositoryPort | None = None,
) -> list[PortalSavRequestPhoto]:
    """Photos (SANS binaire) de la demande portail à l'origine de ``demande_id``.

    Sert l'écran de conversion : l'humain qui décide voit les preuves fournies
    par le client AVANT de convertir. Liste vide si la demande n'est pas issue du
    portail, si le portail n'est pas configuré, ou si la boîte est illisible.
    """
    repository = requests_repository or _portal_requests_repository()
    if repository is None:
        return []
    try:
        request = repository.get_by_demande_id(demande_id)
        if request is None:
            return []
        return repository.photos_of(request.id, with_content=False)
    except Exception:  # noqa: BLE001 — écran intranet : jamais bloqué par le portail
        logger.warning(
            "Photos portail illisibles pour la demande id=%s.", demande_id, exc_info=True
        )
        return []


def portal_photo_content(
    demande_id: int,
    photo_id: int,
    *,
    requests_repository: PortalSavRequestRepositoryPort | None = None,
) -> PortalSavRequestPhoto | None:
    """Une photo AVEC son binaire, ou ``None``.

    ANTI-IDOR : la demande de l'URL fait partie du critère — la photo doit
    appartenir à la demande portail qui a produit ``demande_id``. Une photo
    inexistante, ou appartenant à une AUTRE demande, renvoie ``None`` (404 côté
    route), sans distinguer les deux cas.
    """
    repository = requests_repository or _portal_requests_repository()
    if repository is None:
        return None
    try:
        request = repository.get_by_demande_id(demande_id)
        if request is None:
            return None
        for photo in repository.photos_of(request.id, with_content=True):
            if photo.id == int(photo_id):
                return photo
    except Exception:  # noqa: BLE001 — écran intranet : jamais bloqué par le portail
        logger.warning(
            "Photo portail illisible (demande id=%s, photo id=%s).",
            demande_id,
            photo_id,
            exc_info=True,
        )
    return None


__all__ = [
    "PortalIntakeSummary",
    "collect_portal_sav_requests",
    "portal_photo_content",
    "portal_photo_counts",
    "portal_photos_for_demande",
    "run_portal_sav_intake_once",
    "transfer_portal_photos_to_case",
]
