"""Vocabulaire figé du module SAV / RMA : statuts, priorités, origines, résolutions.

Rôle du fichier :
  Source de vérité UNIQUE des valeurs stockées en base pour un dossier SAV
  (``rma_cases.status`` / ``priority`` / ``origin`` / ``resolution``,
  ``rma_events.event_type``) et de leurs libellés français d'affichage.

Couche architecturale : domaine PUR — stdlib uniquement, aucun import
framework / ORM / configuration (garde-fou testé par AST, cf.
``tests/test_rma_domain.py``).

Convention (décision de cadrage) : la valeur TECHNIQUE stockée est en ANGLAIS,
stable et jamais traduite ; le libellé FRANÇAIS vit ici et ne sert qu'à
l'affichage. Renommer une valeur technique exigerait une migration de données —
ne jamais le faire à la légère. Aucune interférence avec les statuts PRODUIT
(``app/domain/constants.py``), qui sont des chaînes françaises libres : le
statut produit ``"SAV"`` (décision PO D4) reste le seul point de contact, et il
n'est PAS touché par ce lot.
"""

from __future__ import annotations

# --- Statuts du dossier (12) -----------------------------------------------
# Ordre = cycle de vie nominal (brouillon → clôture), puis l'annulation.

STATUS_DRAFT = "DRAFT"
STATUS_OPEN = "OPEN"
STATUS_WAITING_FOR_RECEPTION = "WAITING_FOR_RECEPTION"
STATUS_RECEIVED = "RECEIVED"
STATUS_UNDER_DIAGNOSIS = "UNDER_DIAGNOSIS"
STATUS_IN_REPAIR = "IN_REPAIR"
STATUS_WAITING_FOR_CUSTOMER = "WAITING_FOR_CUSTOMER"
STATUS_WAITING_FOR_PART = "WAITING_FOR_PART"
STATUS_READY_TO_RETURN = "READY_TO_RETURN"
STATUS_SHIPPED = "SHIPPED"
STATUS_CLOSED = "CLOSED"
STATUS_CANCELLED = "CANCELLED"

STATUSES: tuple[str, ...] = (
    STATUS_DRAFT,
    STATUS_OPEN,
    STATUS_WAITING_FOR_RECEPTION,
    STATUS_RECEIVED,
    STATUS_UNDER_DIAGNOSIS,
    STATUS_IN_REPAIR,
    STATUS_WAITING_FOR_CUSTOMER,
    STATUS_WAITING_FOR_PART,
    STATUS_READY_TO_RETURN,
    STATUS_SHIPPED,
    STATUS_CLOSED,
    STATUS_CANCELLED,
)

STATUS_LABELS: dict[str, str] = {
    STATUS_DRAFT: "Brouillon",
    STATUS_OPEN: "Ouvert",
    STATUS_WAITING_FOR_RECEPTION: "En attente de réception",
    STATUS_RECEIVED: "Reçu",
    STATUS_UNDER_DIAGNOSIS: "En diagnostic",
    STATUS_IN_REPAIR: "En réparation",
    STATUS_WAITING_FOR_CUSTOMER: "En attente du client",
    STATUS_WAITING_FOR_PART: "En attente de pièce",
    STATUS_READY_TO_RETURN: "Prêt à retourner",
    STATUS_SHIPPED: "Expédié",
    STATUS_CLOSED: "Clôturé",
    STATUS_CANCELLED: "Annulé",
}

# Statuts TERMINAUX : le dossier est sorti du flux de traitement. Ni l'un ni
# l'autre n'est annulable ; seul ``CLOSED`` admet une RÉOUVERTURE explicite
# (``CLOSED → UNDER_DIAGNOSIS``, cf. ``state_machine``), ``CANCELLED`` est un
# cul-de-sac définitif.
TERMINAL_STATUSES: frozenset[str] = frozenset({STATUS_CLOSED, STATUS_CANCELLED})

# Statuts ACTIFS = tout ce qui n'est pas terminal. Sert notamment à la règle
# « ce produit est-il déjà dans un AUTRE dossier actif ? » (cadrage §3.6) et,
# plus tard, au recalcul du statut produit à la clôture.
ACTIVE_STATUSES: frozenset[str] = frozenset(STATUSES) - TERMINAL_STATUSES


# --- Priorités --------------------------------------------------------------

PRIORITY_LOW = "LOW"
PRIORITY_NORMAL = "NORMAL"
PRIORITY_HIGH = "HIGH"
PRIORITY_URGENT = "URGENT"

PRIORITIES: tuple[str, ...] = (PRIORITY_LOW, PRIORITY_NORMAL, PRIORITY_HIGH, PRIORITY_URGENT)

DEFAULT_PRIORITY = PRIORITY_NORMAL

PRIORITY_LABELS: dict[str, str] = {
    PRIORITY_LOW: "Basse",
    PRIORITY_NORMAL: "Normale",
    PRIORITY_HIGH: "Haute",
    PRIORITY_URGENT: "Urgente",
}


# --- Origines ---------------------------------------------------------------
# Par quel canal le dossier est-il entré. ``PUBLIC_FORM`` est prévu DÈS
# MAINTENANT (au-delà de la liste de la mission) : c'est l'origine des dossiers
# issus de la conversion d'une ``demandes_sav`` du formulaire public /sav
# (décision PO D2 — la table et le formulaire sont conservés comme canal
# d'entrée client). Aucun cas d'usage de conversion dans ce lot (S2).

ORIGIN_INTERNAL = "INTERNAL"
ORIGIN_CUSTOMER = "CUSTOMER"
ORIGIN_PHONE = "PHONE"
ORIGIN_EMAIL = "EMAIL"
ORIGIN_MOBILE_APP = "MOBILE_APP"
ORIGIN_CUSTOMER_PORTAL = "CUSTOMER_PORTAL"
ORIGIN_PUBLIC_FORM = "PUBLIC_FORM"
ORIGIN_OTHER = "OTHER"

ORIGINS: tuple[str, ...] = (
    ORIGIN_INTERNAL,
    ORIGIN_CUSTOMER,
    ORIGIN_PHONE,
    ORIGIN_EMAIL,
    ORIGIN_MOBILE_APP,
    ORIGIN_CUSTOMER_PORTAL,
    ORIGIN_PUBLIC_FORM,
    ORIGIN_OTHER,
)

DEFAULT_ORIGIN = ORIGIN_INTERNAL

ORIGIN_LABELS: dict[str, str] = {
    ORIGIN_INTERNAL: "Interne",
    ORIGIN_CUSTOMER: "Client",
    ORIGIN_PHONE: "Téléphone",
    ORIGIN_EMAIL: "E-mail",
    ORIGIN_MOBILE_APP: "Application mobile",
    ORIGIN_CUSTOMER_PORTAL: "Portail client",
    ORIGIN_PUBLIC_FORM: "Formulaire public SAV",
    ORIGIN_OTHER: "Autre",
}


# --- Résolutions (7) --------------------------------------------------------
# Obligatoire pour passer un dossier à CLOSED (cf. ``state_machine``).

RESOLUTION_REPAIRED = "REPAIRED"
RESOLUTION_REPLACED = "REPLACED"
RESOLUTION_REFUNDED = "REFUNDED"
RESOLUTION_NO_FAULT_FOUND = "NO_FAULT_FOUND"
RESOLUTION_OUT_OF_WARRANTY = "OUT_OF_WARRANTY"
RESOLUTION_UNREPAIRABLE = "UNREPAIRABLE"
RESOLUTION_RETURNED_WITHOUT_ACTION = "RETURNED_WITHOUT_ACTION"

RESOLUTIONS: tuple[str, ...] = (
    RESOLUTION_REPAIRED,
    RESOLUTION_REPLACED,
    RESOLUTION_REFUNDED,
    RESOLUTION_NO_FAULT_FOUND,
    RESOLUTION_OUT_OF_WARRANTY,
    RESOLUTION_UNREPAIRABLE,
    RESOLUTION_RETURNED_WITHOUT_ACTION,
)

RESOLUTION_LABELS: dict[str, str] = {
    RESOLUTION_REPAIRED: "Réparé",
    RESOLUTION_REPLACED: "Remplacé",
    RESOLUTION_REFUNDED: "Remboursé",
    RESOLUTION_NO_FAULT_FOUND: "Aucun défaut constaté",
    RESOLUTION_OUT_OF_WARRANTY: "Hors garantie",
    RESOLUTION_UNREPAIRABLE: "Irréparable",
    RESOLUTION_RETURNED_WITHOUT_ACTION: "Retourné sans intervention",
}


# --- Visibilité (commentaires et pièces jointes) ----------------------------
# ``internal`` n'est JAMAIS exposé au client (invariant de la mission) ;
# ``customer`` est destiné à la page publique par token (S5).

VISIBILITY_INTERNAL = "internal"
VISIBILITY_CUSTOMER = "customer"
VISIBILITIES: tuple[str, ...] = (VISIBILITY_INTERNAL, VISIBILITY_CUSTOMER)
DEFAULT_VISIBILITY = VISIBILITY_INTERNAL

VISIBILITY_LABELS: dict[str, str] = {
    VISIBILITY_INTERNAL: "Interne",
    VISIBILITY_CUSTOMER: "Visible par le client",
}


# --- Nature d'une pièce jointe ---------------------------------------------

ATTACHMENT_KIND_PHOTO = "photo"
ATTACHMENT_KIND_DOCUMENT = "document"
ATTACHMENT_KINDS: tuple[str, ...] = (ATTACHMENT_KIND_PHOTO, ATTACHMENT_KIND_DOCUMENT)

ATTACHMENT_KIND_LABELS: dict[str, str] = {
    ATTACHMENT_KIND_PHOTO: "Photo",
    ATTACHMENT_KIND_DOCUMENT: "Document",
}


# --- Types d'événements (``rma_events.event_type``) -------------------------
# Journal APPEND-ONLY du dossier : une ligne par fait, jamais modifiée ni
# supprimée. Les valeurs sont des clés techniques stables (jamais affichées
# telles quelles : ``EVENT_LABELS`` fournit le libellé FR).

EVENT_CASE_CREATED = "case.created"
EVENT_CASE_UPDATED = "case.updated"
EVENT_ITEM_ADDED = "item.added"
EVENT_ITEM_REMOVED = "item.removed"
EVENT_STATUS_CHANGED = "status.changed"
EVENT_PRIORITY_CHANGED = "priority.changed"
EVENT_ASSIGNED = "case.assigned"
EVENT_ITEM_RECEIVED = "item.received"
EVENT_ITEM_DIAGNOSED = "item.diagnosed"
EVENT_COMMENT_ADDED = "comment.added"
EVENT_ATTACHMENT_ADDED = "attachment.added"
EVENT_ATTACHMENT_REMOVED = "attachment.removed"
EVENT_LABEL_PRINTED = "label.printed"
# Maîtrise du LIEN PUBLIC (lot S4). Ces deux faits sont journalisés SANS jamais
# consigner la valeur du jeton (ni l'ancienne ni la nouvelle) : le journal d'un
# dossier est lisible par tout porteur de ``rma.view``, il ne doit pas contenir
# la clé d'accès publique. Seuls le geste et son auteur y figurent.
EVENT_TOKEN_REGENERATED = "token.regenerated"
EVENT_TOKEN_REVOKED = "token.revoked"
EVENT_CASE_CLOSED = "case.closed"
EVENT_CASE_CANCELLED = "case.cancelled"
EVENT_CASE_REOPENED = "case.reopened"

EVENT_TYPES: tuple[str, ...] = (
    EVENT_CASE_CREATED,
    EVENT_CASE_UPDATED,
    EVENT_ITEM_ADDED,
    EVENT_ITEM_REMOVED,
    EVENT_STATUS_CHANGED,
    EVENT_PRIORITY_CHANGED,
    EVENT_ASSIGNED,
    EVENT_ITEM_RECEIVED,
    EVENT_ITEM_DIAGNOSED,
    EVENT_COMMENT_ADDED,
    EVENT_ATTACHMENT_ADDED,
    EVENT_ATTACHMENT_REMOVED,
    EVENT_LABEL_PRINTED,
    EVENT_TOKEN_REGENERATED,
    EVENT_TOKEN_REVOKED,
    EVENT_CASE_CLOSED,
    EVENT_CASE_CANCELLED,
    EVENT_CASE_REOPENED,
)

EVENT_LABELS: dict[str, str] = {
    EVENT_CASE_CREATED: "Dossier créé",
    EVENT_CASE_UPDATED: "Informations modifiées",
    EVENT_ITEM_ADDED: "Produit ajouté",
    EVENT_ITEM_REMOVED: "Produit retiré",
    EVENT_STATUS_CHANGED: "Statut modifié",
    EVENT_PRIORITY_CHANGED: "Priorité modifiée",
    EVENT_ASSIGNED: "Dossier affecté",
    EVENT_ITEM_RECEIVED: "Produit reçu",
    EVENT_ITEM_DIAGNOSED: "Diagnostic renseigné",
    EVENT_COMMENT_ADDED: "Commentaire ajouté",
    EVENT_ATTACHMENT_ADDED: "Pièce jointe ajoutée",
    EVENT_ATTACHMENT_REMOVED: "Pièce jointe supprimée",
    EVENT_LABEL_PRINTED: "Étiquette générée",
    EVENT_TOKEN_REGENERATED: "Lien public régénéré",
    EVENT_TOKEN_REVOKED: "Lien public révoqué",
    EVENT_CASE_CLOSED: "Dossier clôturé",
    EVENT_CASE_CANCELLED: "Dossier annulé",
    EVENT_CASE_REOPENED: "Dossier rouvert",
}


# --- Accès aux libellés (repli sur la valeur technique) ---------------------


def status_label(status: str) -> str:
    """Libellé français d'un statut (ou la valeur brute si inconnue)."""

    return STATUS_LABELS.get(status, status)


def priority_label(priority: str) -> str:
    """Libellé français d'une priorité (ou la valeur brute si inconnue)."""

    return PRIORITY_LABELS.get(priority, priority)


def origin_label(origin: str) -> str:
    """Libellé français d'une origine (ou la valeur brute si inconnue)."""

    return ORIGIN_LABELS.get(origin, origin)


def resolution_label(resolution: str) -> str:
    """Libellé français d'une résolution (ou la valeur brute si inconnue)."""

    return RESOLUTION_LABELS.get(resolution, resolution)


def event_label(event_type: str) -> str:
    """Libellé français d'un type d'événement (ou la valeur brute si inconnue)."""

    return EVENT_LABELS.get(event_type, event_type)
