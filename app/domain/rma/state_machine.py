"""Machine à états du dossier SAV / RMA — première machine à états du projet.

Rôle du fichier :
  Décider si un dossier peut passer d'un statut à un autre, et rien d'autre.
  C'est la seule autorité sur les transitions : aucun cas d'usage ne doit
  ré-encoder « à la main » une liste de statuts autorisés.

Couche architecturale : domaine PUR — stdlib uniquement (garde-fou AST).

Périmètre VOLONTAIREMENT étroit (validation STRUCTURELLE) :
  - la machine ne connaît NI les permissions (``rma.transition``,
    ``rma.close``… sont vérifiées par les cas d'usage en S2), NI la base, NI
    l'utilisateur, NI l'horloge ;
  - les effets de bord d'une transition (horodatage ``received_at`` /
    ``closed_at``, effacement de la résolution à la réouverture, recalcul du
    statut produit, écriture d'un événement) appartiennent aux cas d'usage —
    ici, aucun état n'est muté, on répond seulement « autorisé ou non ».

Règles portées (identiques à la fiche mission) :
  1. Table des transitions nominales ``_NOMINAL_TRANSITIONS`` ci-dessous.
  2. ``CANCELLED`` est atteignable depuis TOUT statut sauf ``CLOSED`` et
     ``CANCELLED`` (on n'annule pas un dossier déjà sorti du flux).
  3. Passer à ``CLOSED`` EXIGE une résolution (paramètre ``has_resolution``).
  4. RÉOUVERTURE : ``CLOSED → UNDER_DIAGNOSIS`` et rien d'autre. Choix de
     coordination assumé : ``UNDER_DIAGNOSIS`` est l'état le plus NEUTRE pour
     re-instruire un dossier (on ne présume ni d'une réparation à reprendre,
     ni d'une attente de pièce), et il est en amont de toutes les branches de
     traitement — rouvrir vers ``OPEN`` ou ``RECEIVED`` obligerait à re-jouer
     une réception déjà faite. Le nettoyage associé (résolution et date de
     clôture remises à vide) est un effet du CAS D'USAGE (S2), pas d'ici.
"""

from __future__ import annotations

from app.domain.rma.constants import (
    STATUS_CANCELLED,
    STATUS_CLOSED,
    STATUS_DRAFT,
    STATUS_IN_REPAIR,
    STATUS_OPEN,
    STATUS_READY_TO_RETURN,
    STATUS_RECEIVED,
    STATUS_SHIPPED,
    STATUS_UNDER_DIAGNOSIS,
    STATUS_WAITING_FOR_CUSTOMER,
    STATUS_WAITING_FOR_PART,
    STATUS_WAITING_FOR_RECEPTION,
    STATUSES,
    TERMINAL_STATUSES,
)
from app.domain.rma.errors import (
    ResolutionRequiredError,
    TransitionNotAllowedError,
    UnknownStatusError,
)

# Transitions NOMINALES (cycle de vie du dossier), recopiées telles quelles de
# la fiche mission. L'annulation et la réouverture sont des règles TRANSVERSES
# ajoutées ci-dessous — les garder à part rend visible, à la lecture, que ce
# tableau décrit le parcours « normal ».
_NOMINAL_TRANSITIONS: dict[str, frozenset[str]] = {
    STATUS_DRAFT: frozenset({STATUS_OPEN}),
    STATUS_OPEN: frozenset({STATUS_WAITING_FOR_RECEPTION, STATUS_RECEIVED}),
    STATUS_WAITING_FOR_RECEPTION: frozenset({STATUS_RECEIVED}),
    STATUS_RECEIVED: frozenset({STATUS_UNDER_DIAGNOSIS}),
    STATUS_UNDER_DIAGNOSIS: frozenset(
        {
            STATUS_IN_REPAIR,
            STATUS_WAITING_FOR_CUSTOMER,
            STATUS_WAITING_FOR_PART,
            STATUS_READY_TO_RETURN,
        }
    ),
    STATUS_IN_REPAIR: frozenset(
        {STATUS_WAITING_FOR_CUSTOMER, STATUS_WAITING_FOR_PART, STATUS_READY_TO_RETURN}
    ),
    STATUS_WAITING_FOR_CUSTOMER: frozenset({STATUS_UNDER_DIAGNOSIS, STATUS_IN_REPAIR}),
    STATUS_WAITING_FOR_PART: frozenset({STATUS_IN_REPAIR}),
    STATUS_READY_TO_RETURN: frozenset({STATUS_SHIPPED, STATUS_CLOSED}),
    STATUS_SHIPPED: frozenset({STATUS_CLOSED}),
    STATUS_CLOSED: frozenset(),
    STATUS_CANCELLED: frozenset(),
}

# Statut de destination UNIQUE d'une réouverture (cf. §4 du docstring).
REOPEN_TARGET_STATUS = STATUS_UNDER_DIAGNOSIS


def _merged_transitions() -> dict[str, frozenset[str]]:
    """Table COMPLÈTE des transitions = nominal + annulation + réouverture.

    Construite une fois à l'import, à partir des règles transverses, pour qu'il
    n'existe qu'UNE table interrogeable (pas de règle cachée dans ``if``
    dispersés). ``ALLOWED_TRANSITIONS`` en est l'unique vue publique.
    """

    merged: dict[str, frozenset[str]] = {}
    for status in STATUSES:
        targets = set(_NOMINAL_TRANSITIONS[status])
        # Règle transverse 2 : annulation possible depuis tout statut non terminal.
        if status not in TERMINAL_STATUSES:
            targets.add(STATUS_CANCELLED)
        # Règle transverse 4 : réouverture, seule sortie d'un dossier clôturé.
        if status == STATUS_CLOSED:
            targets.add(REOPEN_TARGET_STATUS)
        merged[status] = frozenset(targets)
    return merged


# Vue publique en lecture : statut courant → statuts atteignables.
ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = _merged_transitions()


def _require_known(status: str, role: str) -> None:
    """Rejette un statut hors vocabulaire (jamais un simple « refusé »)."""

    if status not in ALLOWED_TRANSITIONS:
        raise UnknownStatusError(f"Statut {role} inconnu : {status!r}.")


def is_known_status(status: str) -> bool:
    """Le statut appartient-il au vocabulaire figé du module ?"""

    return status in ALLOWED_TRANSITIONS


def is_terminal(status: str) -> bool:
    """Le dossier est-il sorti du flux de traitement (``CLOSED``/``CANCELLED``) ?

    ⚠️ Terminal ≠ immuable : un dossier ``CLOSED`` peut encore être ROUVERT
    (``CLOSED → UNDER_DIAGNOSIS``). Pour « ce dossier bloque-t-il le produit ? »,
    utiliser ``constants.ACTIVE_STATUSES`` (le complément exact).
    """

    _require_known(status, "courant")
    return status in TERMINAL_STATUSES


def is_active(status: str) -> bool:
    """Le dossier est-il encore en cours de traitement (≠ CLOSED/CANCELLED) ?"""

    return not is_terminal(status)


def allowed_transitions(current: str) -> frozenset[str]:
    """Statuts atteignables depuis ``current`` (annulation/réouverture incluses).

    Ne tient PAS compte de la résolution : ``CLOSED`` peut figurer dans le
    résultat alors que la transition serait refusée faute de résolution. Pour
    une décision complète, appeler ``can_transition``/``assert_transition``.
    """

    _require_known(current, "courant")
    return ALLOWED_TRANSITIONS[current]


def can_transition(current: str, target: str, *, has_resolution: bool = True) -> bool:
    """``current`` peut-il devenir ``target`` ? (validation structurelle pure)

    ``has_resolution`` : le dossier porte-t-il (ou l'appelant fournit-il) une
    résolution ? N'a d'effet que pour une clôture. Le défaut ``True`` fait de
    ce paramètre une contrainte à ajouter volontairement, jamais un refus
    surprise pour un appelant qui n'interroge que la topologie du graphe.

    Lève ``UnknownStatusError`` si l'un des deux statuts est hors vocabulaire :
    une valeur inconnue est une anomalie, pas un « non ».
    """

    _require_known(current, "courant")
    _require_known(target, "cible")
    if target not in ALLOWED_TRANSITIONS[current]:
        return False
    if target == STATUS_CLOSED and not has_resolution:
        return False
    return True


def assert_transition(current: str, target: str, *, has_resolution: bool = True) -> None:
    """Valide une transition ou lève l'erreur domaine correspondante.

    Lève :
      - ``UnknownStatusError`` : statut hors vocabulaire ;
      - ``ResolutionRequiredError`` : clôture sans résolution (cas distinguable,
        pour un message précis à l'utilisateur) ;
      - ``TransitionNotAllowedError`` : transition absente de la table.

    Aucun effet de bord : la mise à jour du dossier reste au cas d'usage.
    """

    _require_known(current, "courant")
    _require_known(target, "cible")
    if target not in ALLOWED_TRANSITIONS[current]:
        raise TransitionNotAllowedError(current, target)
    if target == STATUS_CLOSED and not has_resolution:
        raise ResolutionRequiredError(current, target)


def is_reopening(current: str, target: str) -> bool:
    """La transition demandée est-elle la RÉOUVERTURE d'un dossier clôturé ?

    Permet au cas d'usage (S2) de déclencher le nettoyage associé (résolution et
    date de clôture effacées, événement ``case.reopened``) sans ré-encoder la
    règle. N'exprime AUCUNE opinion sur l'autorisation : appeler
    ``assert_transition`` reste nécessaire.
    """

    return current == STATUS_CLOSED and target == REOPEN_TARGET_STATUS
