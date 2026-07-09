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

from app.domain.constants import MISSING_ARTICLE_CHOICE
from app.domain.repositories import (
    ProductAlertRepository,
    ProductLogger,
    ProductRepository,
    product_dict,
)


def mettre_produit_corbeille(
    db: Session,
    user,  # type: ignore[no-untyped-def]
    serial: str,
    source: str = "products_list",
) -> tuple[int, bool]:
    """Déplace un produit en corbeille (soft delete) et journalise, puis commit.

    ``source`` identifie l'origine de l'action dans le journal d'audit
    (``"products_list"`` pour la liste web par défaut ; ``"mobile_products"`` pour
    l'API mobile) — le comportement historique de chaque appelant est ainsi
    préservé à l'identique.

    Retour : ``(count, existait)`` — ``count`` produits déplacés, ``existait`` vrai
    si le produit était actif (pour cohérence du journal). ``serial`` déjà normalisé.
    """
    products = ProductRepository(db)
    old = products.find_active_by_serial(serial)
    old_snapshot = product_dict(old) if old else None
    count = products.soft_delete_by_serial(serial, user)
    if old:
        ProductLogger(db).log(user, serial, "deleted", old_snapshot, {"source": source})
    db.commit()
    return count, old is not None


def enregistrer_scans_mobiles(db: Session, service, items: list[Any], user) -> tuple[int, list[Any]]:  # type: ignore[no-untyped-def]
    """Enregistre un lot de scans mobiles via ``service`` (ProductImportService), puis commit.

    Chaque élément déjà validé comme ``dict`` est traité par ``save_scan_item`` en
    mode « created / assigned » ; les éléments non-dict sont ignorés (comportement
    historique de la route ``/api/mobile/scan/save``). La transaction est unique
    (commit du lot entier), comme avant.

    Retour : ``(saved, results)`` — nombre d'items effectivement enregistrés et la
    liste des résultats par item (pour la réponse JSON construite par la route).
    """
    results: list[Any] = []
    saved = 0
    for item in items:
        if not isinstance(item, dict):
            continue
        result = service.save_scan_item(item, user, "created", "assigned")
        results.append(result)
        if result.get("status") == "saved":
            saved += 1
    db.commit()
    return saved, results


def signaler_article_manquant(db: Session, user, serial: str, commentaire: str, old_snapshot: Any) -> None:  # type: ignore[no-untyped-def]
    """Crée une alerte « article manquant » pour les administrateurs et journalise, puis commit.

    Effets de bord : insertion d'une alerte (ProductAlertRepository), entrée de
    journal ``missing_article_alert`` (avec l'état ``old_snapshot`` du produit
    avant), puis commit. Aucun contrôle qualité n'est déclenché — c'est le choix
    ``MISSING_ARTICLE_CHOICE`` posé côté opérateur. ``serial`` déjà normalisé.
    """
    ProductAlertRepository(db).create_missing_article(
        serial,
        user,
        MISSING_ARTICLE_CHOICE,
        commentaire,
    )
    ProductLogger(db).log(
        user,
        serial,
        "missing_article_alert",
        old_snapshot,
        {"requested": MISSING_ARTICLE_CHOICE},
    )
    db.commit()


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
