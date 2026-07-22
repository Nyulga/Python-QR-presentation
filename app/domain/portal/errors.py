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
