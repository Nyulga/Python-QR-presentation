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
