"""Cas d'usage LOGISTIQUE liés aux bundles (regroupements) en stock.

Couche : application. Module métier : logistique.
Regroupe les cas d'usage bundle qui portent une transaction : suppression d'un
bundle et traçage d'un export d'étiquette. La génération du PDF d'étiquette et le
rendu restent en présentation (route) ; ici on ne fait que l'effet BD + commit.

Effets de bord : écritures BD (journal d'audit, suppression du regroupement) + commit.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.security import normalize_serial
from app.domain.models import User
from app.domain.repositories import BundleRepository, ProductLogger


def supprimer_bundle(db: Session, user: User, serial: str) -> dict[str, Any] | None:
    """Supprime un bundle (regroupement) et journalise l'action.

    Retour : les infos du bundle supprimé (``serial``, ``label``, ``item_count``),
    ou ``None`` si le bundle est introuvable (la route rend alors le message idoine).

    Règle métier : seul le REGROUPEMENT est défait — les produits gardent leur
    statut/emplacement courant. La fiche publique du bundle disparaît à la
    prochaine synchronisation miroir. Réservé aux rôles admin (contrôlé en route).
    Effets de bord : suppression BD du bundle, ligne de journal, commit.
    """
    info = BundleRepository(db).delete_bundle(normalize_serial(serial))
    if info is None:
        return None
    ProductLogger(db).log(
        user,
        info["serial"],
        "bundle_deleted",
        {"label": info["label"], "item_count": info["item_count"]},
        None,
    )
    db.commit()
    return info


def tracer_export_etiquette_bundle(
    db: Session, user: User, bundle_serial: str, copies: int
) -> None:
    """Journalise l'export d'une planche d'étiquettes bundle (audit) puis commit.

    Le PDF lui-même est généré côté présentation (route) : ce cas d'usage ne porte
    que la trace d'audit de l'export et sa transaction.
    Effets de bord : ligne de journal ``bundle_label_exported``, commit.
    """
    ProductLogger(db).log(
        user,
        bundle_serial,
        "bundle_label_exported",
        None,
        {"format": "Avery J8165", "copies": copies},
    )
    db.commit()
