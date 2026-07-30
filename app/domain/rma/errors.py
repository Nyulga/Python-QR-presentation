"""Exceptions métier du module SAV / RMA.

Couche : domaine PUR. Ces erreurs signalent une violation de RÈGLE MÉTIER
(transition interdite, valeur hors vocabulaire, numéro malformé) — jamais un
problème technique ni un défaut d'autorisation : les permissions sont vérifiées
par les cas d'usage (S2), qui traduiront ces exceptions en messages UI / codes
d'erreur d'API.
"""

from __future__ import annotations


class RmaDomainError(Exception):
    """Base des erreurs métier du module SAV / RMA."""


class UnknownStatusError(RmaDomainError):
    """Statut absent du vocabulaire figé (``constants.STATUSES``).

    Toujours un défaut de programmation ou une donnée corrompue : un statut
    inconnu ne doit JAMAIS être traité comme « transition simplement refusée »,
    sous peine de masquer silencieusement une faute de frappe.
    """


class TransitionNotAllowedError(RmaDomainError):
    """Transition de statut refusée par la machine à états.

    Porte les deux statuts pour permettre à l'appelant de composer un message
    lisible sans re-deviner le contexte.
    """

    def __init__(self, current: str, target: str, reason: str = "") -> None:
        self.current = current
        self.target = target
        self.reason = reason
        detail = f" ({reason})" if reason else ""
        super().__init__(f"Transition {current} → {target} interdite{detail}.")


class ResolutionRequiredError(TransitionNotAllowedError):
    """Clôture demandée sans résolution.

    Sous-classe de ``TransitionNotAllowedError`` : la clôture EST une transition,
    et un appelant qui ne veut pas distinguer les deux cas n'a rien à changer.
    """

    def __init__(self, current: str, target: str) -> None:
        super().__init__(current, target, "une résolution est obligatoire pour clôturer")


class InvalidRmaNumberError(RmaDomainError):
    """Numéro de dossier malformé (format attendu ``RMA-AAAA-XXXXXX``)."""


# --- Erreurs des CAS D'USAGE (lot S2) --------------------------------------
# Ajouts ADDITIFS (le brief S2 autorise explicitement d'étendre ce fichier, et
# seulement lui, dans le domaine). Elles restent PURES (stdlib, aucun import
# framework) : le garde-fou AST de ``tests/test_rma_domain.py`` continue de
# passer. Les cas d'usage lèvent ces erreurs métier ; ce sont les routes S3/S6
# qui les traduiront en réponses HTTP — jamais le domaine ni l'application.


class InvalidRmaValueError(RmaDomainError):
    """Valeur hors du vocabulaire figé (statut, priorité, origine, résolution,
    visibilité, nature de pièce jointe).

    Le repository ne valide PAS le vocabulaire (il suppose ses entrées déjà
    normalisées) : c'est chaque cas d'usage qui rejette une valeur inconnue
    AVANT persistance, avec cette erreur, pour ne jamais écrire une chaîne
    fantaisiste en base.
    """

    def __init__(self, champ: str, valeur: object, autorisees: object = None) -> None:
        self.champ = champ
        self.valeur = valeur
        self.autorisees = tuple(autorisees) if autorisees is not None else ()
        detail = f" (attendu : {', '.join(map(str, self.autorisees))})" if self.autorisees else ""
        super().__init__(f"Valeur {champ} invalide : {valeur!r}{detail}.")


class CaseNotEditableError(RmaDomainError):
    """Modification refusée sur un dossier TERMINAL (``CLOSED``/``CANCELLED``).

    Un dossier sorti du flux ne se modifie plus (ni édition, ni ajout/retrait de
    produit, ni réception/diagnostic) : la seule sortie d'un dossier ``CLOSED``
    est la RÉOUVERTURE explicite (``reopen_case``), ``CANCELLED`` est définitif.
    """

    def __init__(self, rma_number: str, status: str) -> None:
        self.rma_number = rma_number
        self.status = status
        super().__init__(
            f"Dossier {rma_number} au statut terminal {status!r} : modification refusée."
        )


class ItemIdentifierRequiredError(RmaDomainError):
    """Ajout d'un produit sans AUCUN identifiant (ni ``product_id`` ni série).

    Contrainte APPLICATIVE (pas SQL) : un item doit porter au moins un
    identifiant. Une pièce détachée non identifiée reste possible en fournissant
    une série libre ; le refus ne vise que l'item totalement anonyme.
    """


class DuplicateItemSerialError(RmaDomainError):
    """Même numéro de série ajouté DEUX FOIS au même dossier.

    Pré-vérification métier AVANT le ``flush`` : on lève cette erreur lisible
    plutôt que de laisser remonter l'``IntegrityError`` brute de la contrainte
    ``UNIQUE(rma_case_id, serial_normalized)`` (qui reste le filet anti-course).
    """

    def __init__(self, serial: str) -> None:
        self.serial = serial
        super().__init__(f"Le numéro de série {serial!r} est déjà présent dans ce dossier.")


class AttachmentValidationError(RmaDomainError):
    """Pièce jointe refusée AVANT stockage (contenu, type, taille ou quota).

    La validation (magic bytes image / signature ``%PDF-``, plafond de taille,
    quota par dossier) est faite par le cas d'usage ``add_attachment`` avant tout
    appel au repository, qui, lui, stocke le binaire sans contrôle.
    """


class DemandeNotFoundError(RmaDomainError):
    """Conversion demandée sur une ``demandes_sav`` introuvable."""

    def __init__(self, demande_id: object) -> None:
        self.demande_id = demande_id
        super().__init__(f"Demande SAV introuvable : {demande_id!r}.")


class DemandeAlreadyConvertedError(RmaDomainError):
    """Cette demande a DÉJÀ produit un dossier SAV (garde anti-double-conversion).

    Une même demande ne doit jamais produire DEUX dossiers — y compris sur
    double-clic ou double soumission (lot S8, garde reportée de S7). La
    vérification a lieu SOUS LE VERROU de la ligne ``demandes_sav``
    (``SavRepository.get_for_update``), dans la transaction de conversion : la
    seconde tentative constate le dossier existant et lève cette erreur, que la
    route traduit en message — jamais un second dossier, jamais un 500.

    Porte le numéro du dossier existant : l'opérateur doit pouvoir y aller
    directement plutôt que de chercher ce qui s'est passé.
    """

    def __init__(self, demande_id: object, rma_number: str) -> None:
        self.demande_id = demande_id
        self.rma_number = rma_number
        super().__init__(f"Cette demande a déjà été convertie en dossier {rma_number}.")
