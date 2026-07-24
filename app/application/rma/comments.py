"""Cas d'usage : commentaires d'un dossier SAV (interne / client, suppression logique).

Couche : application. Module métier : SAV / RMA.
Un commentaire est ``internal`` par défaut (jamais public par accident) ; la
visibilité ``customer`` est destinée à la page publique par token (S5). La
suppression est LOGIQUE (décision PO D7). Commenter reste permis sur un dossier
terminal (documenter un dossier clos est légitime) : pas de garde d'éditabilité.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.application.rma._shared import record_event
from app.core.uow import transaction
from app.domain.models import RmaCase, RmaComment, User
from app.domain.repositories.rma import RmaRepository
from app.domain.rma.constants import (
    DEFAULT_VISIBILITY,
    EVENT_COMMENT_ADDED,
    VISIBILITIES,
)
from app.domain.rma.errors import InvalidRmaValueError


def add_comment(
    db: Session,
    user: User,
    case: RmaCase,
    *,
    content: str | None,
    visibility: str = DEFAULT_VISIBILITY,
) -> RmaComment:
    """Ajoute un commentaire au dossier ; émet ``EVENT_COMMENT_ADDED``.

    Rejette une visibilité hors vocabulaire AVANT persistance.
    """
    if visibility not in VISIBILITIES:
        raise InvalidRmaValueError("visibility", visibility, VISIBILITIES)

    repo = RmaRepository(db)
    with transaction(db):
        comment = repo.add_comment(
            case,
            content=content,
            visibility=visibility,
            author_user_id=getattr(user, "id", None),
            author_username=getattr(user, "username", None),
        )
        record_event(
            repo,
            case,
            user,
            EVENT_COMMENT_ADDED,
            description="Commentaire ajouté",
            event_metadata={"visibility": visibility, "comment_id": comment.id},
        )
    return comment


def delete_comment(db: Session, user: User, case: RmaCase, comment: RmaComment) -> None:
    """Supprime LOGIQUEMENT un commentaire (``deleted_at``, jamais de DELETE).

    Pas d'événement dédié : le vocabulaire figé du journal (``EVENT_TYPES``) n'a
    pas de « commentaire supprimé », et le journal reste APPEND-ONLY. La trace de
    la suppression est ``rma_comments.deleted_at`` lui-même.
    """
    with transaction(db):
        RmaRepository(db).soft_delete_comment(comment)


__all__ = ["add_comment", "delete_comment"]
