"""Briques internes partagées par les cas d'usage SAV / RMA (lot S2).

Couche : application. Regroupe ce que tous les modules du paquet ``rma``
réutilisent : sérialisation JSON du journal, sentinelle « champ non fourni »,
garde « dossier modifiable », journalisation d'un événement de dossier avec
l'auteur dénormalisé.

Rien ici ne porte de transaction : les transactions vivent dans les cas d'usage
publics (``cases.py``, ``items.py``…) via ``app/core/uow.transaction``.
"""

from __future__ import annotations

import json
from typing import Any

from app.domain.models import RmaCase, RmaEvent, User, utc_now
from app.domain.repositories.rma import RmaRepository
from app.domain.rma.errors import CaseNotEditableError
from app.domain.rma.state_machine import is_terminal

# Sentinelle « argument non transmis » : distingue « ne pas toucher au champ »
# (``_UNSET``) de « mettre le champ à ``None`` » (effacer un contact, p.ex.).
_UNSET: Any = object()


def json_or_none(payload: dict[str, Any] | None) -> str | None:
    """Sérialise un dictionnaire pour le journal (``old_values``/``new_values``/
    ``event_metadata``), ou ``None`` s'il est vide.

    ``default=str`` : les ``datetime`` (horodatages) sont rendus lisibles sans
    lever. ``ensure_ascii=False`` : accents conservés (journal francophone).
    """
    if not payload:
        return None
    return json.dumps(payload, ensure_ascii=False, default=str)


def ensure_editable(case: RmaCase) -> None:
    """Refuse une modification sur un dossier TERMINAL (``CLOSED``/``CANCELLED``).

    La seule sortie d'un dossier ``CLOSED`` est la réouverture explicite
    (``reopen_case``) ; ``CANCELLED`` est définitif. Les commentaires et pièces
    jointes n'appellent PAS ce garde (documenter un dossier clos reste permis).
    """
    if is_terminal(case.status):
        raise CaseNotEditableError(case.rma_number, case.status)


def record_event(
    db_repo: RmaRepository,
    case: RmaCase,
    user: User,
    event_type: str,
    *,
    rma_item_id: int | None = None,
    description: str | None = None,
    old_values: dict[str, Any] | None = None,
    new_values: dict[str, Any] | None = None,
    event_metadata: dict[str, Any] | None = None,
) -> RmaEvent:
    """Ajoute une ligne au journal du dossier avec l'auteur dénormalisé.

    Centralise la reprise de ``user.id``/``username``/``role`` et la
    sérialisation JSON, pour que chaque cas d'usage ne réécrive pas ce
    boilerplate. ``db_repo`` est le ``RmaRepository`` déjà lié à la session.
    """
    return db_repo.add_event(
        case,
        event_type=event_type,
        rma_item_id=rma_item_id,
        user_id=getattr(user, "id", None),
        username=getattr(user, "username", None),
        role=getattr(user, "role", None),
        description=description,
        old_values=json_or_none(old_values),
        new_values=json_or_none(new_values),
        event_metadata=json_or_none(event_metadata),
    )


def default_year() -> int:
    """Année courante (UTC) pour la file de numérotation d'un nouveau dossier.

    C'est ICI (couche application), et jamais dans le domaine pur, que l'horloge
    entre en jeu : le domaine reçoit toujours l'année en paramètre (cf. E1/S1).
    Le reset annuel (décision PO D5) découle du changement d'année.
    """
    return utc_now().year


__all__ = [
    "_UNSET",
    "default_year",
    "ensure_editable",
    "json_or_none",
    "record_event",
]
