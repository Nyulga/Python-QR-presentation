"""Cas d'usage : maîtrise du LIEN PUBLIC d'un dossier SAV (lot S4).

Couche : application. Module métier : SAV / RMA.

Ce que porte ce module, et pourquoi :
  Le jeton public (``rma_cases.public_token``) est la CLÉ D'ACCÈS à la page de
  consultation client ``/r/{jeton}`` (décision de cadrage D3, page livrée en
  S5). Il est posé DÈS la création du dossier (``RmaRepository.create_case``) :
  aucun cas d'usage n'a donc à en attribuer un « à l'impression ». Ce qu'il
  manquait, et que ce lot livre, c'est la **maîtrise** de ce lien :

  - ``regenerate_public_token`` : écrit une NOUVELLE valeur. L'ancienne URL
    cesse de fonctionner **de fait**, puisque la colonne (UNIQUE) est écrasée :
    ``find_by_public_token(ancien)`` ne rend plus rien. C'est le geste à faire
    quand une étiquette a fuité.
  - ``revoke_public_token`` : remet la colonne à ``NULL``. Plus AUCUNE URL n'est
    valide. La colonne est nullable exactement pour cela (cf. ``RmaCase``).

Règles assumées :
  - **Aucune garde d'état terminal.** Révoquer est justement le geste utile
    APRÈS la clôture ; on n'appelle donc pas ``ensure_editable``.
  - **Révoquer est IDEMPOTENT** : un dossier déjà révoqué n'est pas une erreur,
    et n'écrit pas un second événement (le journal ne raconte que des faits).
  - **Régénérer après révocation est permis** : c'est le chemin de retour, on
    redonne un lien au client.
  - **Le jeton ne figure JAMAIS dans le journal** (ni l'ancien, ni le nouveau) :
    les métadonnées d'événement ne consignent que le geste et son auteur. Un
    journal lisible par tout porteur de ``rma.view`` ne doit pas contenir la clé
    d'accès publique.

Comme tous les cas d'usage du paquet, chaque fonction porte sa transaction
(``core/uow.transaction``) et écrit son événement d'historique DANS la même
transaction. Aucune permission n'est vérifiée ici (c'est le rôle des guards de
la couche web, lot S4 également).
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.application.rma._shared import record_event
from app.core.uow import transaction
from app.domain.models import RmaCase, User, utc_now
from app.domain.repositories.rma import RmaRepository
from app.domain.rma.constants import (
    EVENT_LABEL_PRINTED,
    EVENT_TOKEN_REGENERATED,
    EVENT_TOKEN_REVOKED,
)
from app.domain.services.public_token import generate_public_token


def regenerate_public_token(db: Session, user: User, case: RmaCase) -> str:
    """Attribue un NOUVEAU jeton public au dossier ; retourne sa valeur.

    L'ancien jeton devient inutilisable dès le commit : la colonne est écrasée,
    donc ``find_by_public_token(ancien)`` rend ``None``. Aucune trace de l'une
    ou l'autre valeur n'est écrite dans le journal.

    Fonctionne aussi bien sur un dossier révoqué (jeton ``NULL``) : c'est le
    chemin de retour, on redonne un lien public au client.

    Effets de bord : écriture BD + événement ``token.regenerated``, commit porté
    par la transaction de ce cas d'usage.
    """
    repo = RmaRepository(db)
    with transaction(db):
        case.public_token = generate_public_token()
        case.updated_at = utc_now()
        record_event(
            repo,
            case,
            user,
            EVENT_TOKEN_REGENERATED,
            description="Lien public régénéré",
            # Volontairement AUCUNE valeur de jeton (ni old_values, ni
            # new_values, ni métadonnées) : cf. docstring du module.
        )
    return case.public_token


def revoke_public_token(db: Session, user: User, case: RmaCase) -> None:
    """Révoque le lien public : ``public_token`` passe à ``NULL``.

    IDEMPOTENT : si le dossier n'a déjà plus de jeton, la fonction ne fait rien
    — ni écriture, ni second événement (le journal n'enregistre que des faits
    réels). Révoquer reste permis sur un dossier terminal : c'est même le cas
    d'usage principal (couper l'accès client après clôture).

    Effets de bord : écriture BD + événement ``token.revoked`` UNIQUEMENT si un
    jeton existait.
    """
    if not case.public_token:
        return
    repo = RmaRepository(db)
    with transaction(db):
        case.public_token = None
        case.updated_at = utc_now()
        record_event(
            repo,
            case,
            user,
            EVENT_TOKEN_REVOKED,
            description="Lien public révoqué",
        )


def record_label_printed(db: Session, user: User, case: RmaCase, *, copies: int) -> None:
    """Journalise la génération d'une planche d'étiquettes (``label.printed``).

    Le PDF lui-même est produit par le domaine (``rma_label_pdf``) et servi par
    la route ; ce cas d'usage ne porte QUE la trace et sa transaction — même
    découpage que ``tracer_export_etiquette_bundle`` côté logistique, et seul
    moyen pour que la route reste sans transaction (garde-fou architecture).

    Le nombre de copies est consigné (utile en audit d'atelier) ; le jeton, lui,
    ne l'est jamais — l'événement ne dit pas VERS QUOI pointe le QR.
    """
    repo = RmaRepository(db)
    with transaction(db):
        record_event(
            repo,
            case,
            user,
            EVENT_LABEL_PRINTED,
            description="Étiquette générée",
            event_metadata={"format": "Avery J8165", "copies": int(copies)},
        )


__all__ = ["record_label_printed", "regenerate_public_token", "revoke_public_token"]
