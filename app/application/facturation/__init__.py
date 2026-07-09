"""Cas d'usage : facturation des produits (#4).

Couche : application. Module métier : facturation.
Regroupe les produits par n° de commande / ordre de fabrication et porte
l'attribution en masse du statut « Facturé » (indépendant du parcours physique).
"""

from __future__ import annotations

from app.application.facturation.marquer_facture import marquer_facture

__all__ = ["marquer_facture"]
