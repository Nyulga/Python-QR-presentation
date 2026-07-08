"""Cas d'usage : cycle de vie produit (corbeille, import CSV, alertes article).

Couche : application. Module métier : produits.
Portent la transaction de la mise en corbeille, de l'import CSV et de la résolution
d'alerte « article manquant ». La lecture/analyse du fichier CSV reste en
présentation (route) : ici on reçoit les ``items`` déjà analysés + le service.

Effets de bord : écritures BD (produits, journal, alertes) + commit/rollback.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.domain.repositories import (
    ProductAlertRepository,
    ProductLogger,
    ProductRepository,
    product_dict,
)


def mettre_produit_corbeille(db: Session, user, serial: str) -> tuple[int, bool]:  # type: ignore[no-untyped-def]
    """Déplace un produit en corbeille (soft delete) et journalise, puis commit.

    Retour : ``(count, existait)`` — ``count`` produits déplacés, ``existait`` vrai
    si le produit était actif (pour cohérence du journal). ``serial`` déjà normalisé.
    """
    products = ProductRepository(db)
    old = products.find_active_by_serial(serial)
    old_snapshot = product_dict(old) if old else None
    count = products.soft_delete_by_serial(serial, user)
    if old:
        ProductLogger(db).log(user, serial, "deleted", old_snapshot, {"source": "products_list"})
    db.commit()
    return count, old is not None


def importer_produits(db: Session, service, items: list[Any], user) -> Any:  # type: ignore[no-untyped-def]
    """Importe les lignes CSV déjà analysées via ``service`` (ProductImportService), puis commit.

    Retour : le résumé d'import du service (créés / affectés / erreurs).
    """
    summary = service.import_items(items, user, "created", "assigned")
    db.commit()
    return summary


def resoudre_alerte_produit(db: Session, user, alert_id: int) -> tuple[bool, str]:  # type: ignore[no-untyped-def]
    """Marque une alerte « article manquant » comme traitée ; commit si résolue, rollback sinon.

    Retour : ``(resolved, serial)`` pour le message de la route.
    """
    resolved, serial = ProductAlertRepository(db).resolve(alert_id, user)
    if resolved:
        ProductLogger(db).log(user, serial, "article_alert_resolved", None, {"alert_id": alert_id})
        db.commit()
    else:
        db.rollback()
    return resolved, serial
