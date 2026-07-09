"""Cas d'usage : suppression de l'historique des contrôles qualité.

Couche : application. Module métier : contrôle qualité.
Portent la transaction des deux actions « Supprimer l'historique QC » : pour tous
les produits, ou pour une sélection de numéros. Les statuts des produits concernés
sont remis en « contrôle en cours » et l'action est journalisée. Extrait de la
route ``POST /quality/history/delete`` (SKILL §10/§15) ; la route conserve le
parsing du formulaire et la redirection/messages.

Effets de bord : suppression BD (contrôles + logs QC), remise à zéro des statuts,
journaux d'audit + ``commit``.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.domain.constants import (
    QUALITY_IN_PROGRESS_STATUS,
    UNASSIGNED_PRODUCT,
    is_missing_article_choice,
)
from app.domain.models import User
from app.domain.repositories import (
    ProductLogger,
    ProductRepository,
    QualityControlRepository,
    product_dict,
)


def supprimer_tout_historique_qualite(db: Session, user: User) -> tuple[int, int, int]:
    """Supprime l'historique QC de TOUS les produits et remet les statuts, puis commit.

    Retour : ``(controles_supprimes, logs_supprimes, statuts_remis)`` pour le
    message de la route. Réservé aux rôles admin (contrôlé en présentation).
    """
    products = ProductRepository(db)
    quality_controls = QualityControlRepository(db)
    logger = ProductLogger(db)
    reset_status = products.reset_all_quality_statuses(user)
    deleted_controls = quality_controls.delete_all_history()
    deleted_logs = logger.delete_all_quality_logs()
    logger.log(
        user,
        "*",
        "quality_history_deleted_all",
        {
            "scope": "all_products",
            "deleted_quality_controls": deleted_controls,
            "deleted_quality_logs": deleted_logs,
        },
        {
            "status_reset_to": QUALITY_IN_PROGRESS_STATUS,
            "reset_status_count": reset_status,
        },
    )
    db.commit()
    return deleted_controls, deleted_logs, reset_status


def supprimer_historique_qualite_serials(
    db: Session, user: User, serials: list[str]
) -> tuple[int, int, int]:
    """Supprime l'historique QC des ``serials`` fournis et remet leurs statuts, puis commit.

    Un produit affecté (hors « article manquant ») est remis en « contrôle en
    cours ». Retour : ``(controles_supprimes, logs_supprimes, statuts_remis)``.
    Préconditions : ``serials`` déjà normalisés et non vides ; admin (contrôlé en route).
    """
    products = ProductRepository(db)
    quality_controls = QualityControlRepository(db)
    logger = ProductLogger(db)
    old_quality = quality_controls.find_by_serials(serials)
    deleted_controls = quality_controls.delete_history(serials)
    deleted_logs = logger.delete_quality_logs(serials)
    reset_status = 0

    for serial in serials:
        product = products.find_active_by_serial(serial)
        old_product_snapshot = product_dict(product) if product else None
        if product and product.produit != UNASSIGNED_PRODUCT and not is_missing_article_choice(product.produit):
            reset_status += products.update_status(serial, QUALITY_IN_PROGRESS_STATUS, user)
            db.flush()
        logger.log(
            user,
            serial,
            "quality_history_deleted",
            {
                "quality_control": old_quality.get(serial),
                "deleted_quality_logs": deleted_logs,
                "product": old_product_snapshot,
            },
            {
                "status_reset_to": QUALITY_IN_PROGRESS_STATUS if product else None,
            },
        )

    db.commit()
    return deleted_controls, deleted_logs, reset_status
