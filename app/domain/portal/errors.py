"""Exceptions métier du portail client.

Couche : domaine pur. Levées par les services d'ADMINISTRATION du portail
(``app/application/portal/administration.py`` / ``asset_access.py``) et
traduites en messages UI par les routes intranet (Lot 5).

⚠️ Côté PUBLIC (login, recherche, fiche), les services ne lèvent PAS ces
exceptions : ils renvoient des résultats génériques (``None`` / outcomes)
pour ne jamais révéler l'existence d'un compte ou d'un asset (anti-énumération).
"""

from __future__ import annotations


class PortalDomainError(Exception):
    """Base des erreurs métier du portail."""


class OrganizationNotFoundError(PortalDomainError):
    """L'entreprise portail visée n'existe pas."""


class AccountNotFoundError(PortalDomainError):
    """Le compte portail visé n'existe pas."""


class UsernameInvalidError(PortalDomainError):
    """Identifiant refusé à la création (format invalide après normalisation)."""


class UsernameAlreadyExistsError(PortalDomainError):
    """Identifiant déjà pris (unicité GLOBALE, arbitrage A12)."""


class AssetAlreadyGrantedError(PortalDomainError):
    """Asset déjà attribué ACTIVEMENT à une AUTRE entreprise (arbitrage A8).

    Le message reste INTERNE (intranet) : il ne doit jamais transiter vers le
    portail public.
    """


class AccessNotFoundError(PortalDomainError):
    """Le droit d'accès visé n'existe pas (révocation d'un id inconnu)."""


class ClientMappingNotFoundError(PortalDomainError):
    """Le rattachement client visé n'existe pas, est déjà inactif, ou
    appartient à une AUTRE entreprise (retrait d'un id inconnu)."""


class SavRequestRejectedError(PortalDomainError):
    """Dépôt d'une demande SAV client REFUSÉ (lot S8).

    ⚠️ Exception à la note ci-dessus : ce refus-là EST rendu au client, parce
    qu'un formulaire doit dire pourquoi il n'a pas abouti. Le message reste
    donc GÉNÉRIQUE et n'apprend rien de l'organisation interne du SAV (décision
    PO P-2) : « produit non rattaché à votre entreprise » et « produit inconnu »
    portent volontairement le MÊME texte (anti-énumération, comme la recherche).
    Le motif technique voyage à part, pour l'audit seulement.
    """

    def __init__(self, message: str, *, reason: str = "invalid") -> None:
        #: motif TECHNIQUE, pour l'audit portail uniquement — jamais affiché.
        self.reason = reason
        super().__init__(message)
