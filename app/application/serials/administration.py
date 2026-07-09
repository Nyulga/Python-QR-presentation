"""Cas d'usage : actions d'administration des numéros de série (API mobile).

Couche : application. Module métier : numéros de série.
Porte la transaction des actions de corbeille/restauration déclenchées depuis
l'écran « Gérer » de l'application mobile (suppression par numéro / préfixe /
catégorie / plage, restauration, vidage de corbeille). Extrait de la route
``POST /api/mobile/serials/action`` (SKILL §10/§15).

Effets de bord : soft-delete / restauration / suppression définitive de produits,
journaux d'audit, puis ``commit`` unique. Erreurs de saisie (préfixe/plage
invalides) levées via ``ApiError`` — traduites en HTTP par la route (contrat API).
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.security import ApiError, is_valid_serial_prefix, normalize_serial
from app.domain.repositories import ProductLogger, ProductRepository, product_dict


def executer_action_serials_mobile(db: Session, user, data) -> str:  # type: ignore[no-untyped-def]
    """Exécute l'action d'administration demandée puis commit ; retourne le message.

    ``data["action"]`` sélectionne l'opération. Le message retourné (compte de
    produits touchés) est affiché tel quel par la route. Une action inconnue ne
    modifie rien et renvoie « Action inconnue. ». Préconditions : CSRF/permissions
    (rôle admin) vérifiés par la route.
    """
    products = ProductRepository(db)
    logger = ProductLogger(db)
    action = str(data.get("action", ""))
    message = "Action inconnue."

    if action == "delete_serial":
        serial = normalize_serial(data.get("serial", ""))
        old = products.find_active_by_serial(serial) if serial else None
        count = products.soft_delete_by_serial(serial, user) if serial else 0
        if old:
            logger.log(user, serial, "deleted", product_dict(old), {"source": "mobile_serials"})
        message = f"{count} produit deplace dans la corbeille."

    elif action == "delete_prefixe":
        prefix = normalize_serial(data.get("delete_prefixe", ""))
        if not prefix or not is_valid_serial_prefix(prefix):
            raise ApiError(400, "Prefixe invalide.")
        count = products.soft_delete_by_prefix(prefix, user)
        logger.log(user, prefix, "bulk_deleted", None, {"type": "prefix", "prefix": prefix, "count": count})
        message = f"{count} produit(s) avec le prefixe {prefix} deplace(s) dans la corbeille."

    elif action == "delete_categorie":
        category = str(data.get("delete_categorie", "")).strip()
        count = products.soft_delete_by_category(category, user) if category else 0
        logger.log(
            user,
            category[:100] or "*",
            "bulk_deleted",
            None,
            {"type": "category", "category": category, "count": count},
        )
        message = f"{count} produit(s) de la categorie {category} deplace(s) dans la corbeille."

    elif action == "delete_plage":
        prefix = normalize_serial(data.get("plage_prefixe", ""))
        start_raw = str(data.get("plage_debut", "")).strip()
        end_raw = str(data.get("plage_fin", "")).strip()
        if not prefix or not is_valid_serial_prefix(prefix) or not start_raw.isdigit() or not end_raw.isdigit():
            raise ApiError(400, "Plage invalide.")
        start = int(start_raw)
        end = int(end_raw)
        if start <= 0 or end < start or (end - start) > 10000:
            raise ApiError(400, "Plage invalide ou trop grande. Maximum 10 000 numeros par action.")
        width = max(len(start_raw), len(end_raw))
        serials = [f"{prefix}{str(number).zfill(width)}" for number in range(start, end + 1)]
        count = products.soft_delete_by_serials(serials, user)
        logger.log(
            user,
            prefix,
            "bulk_deleted",
            None,
            {"type": "range", "prefix": prefix, "start": start_raw, "end": end_raw, "count": count},
        )
        message = f"{count} produit(s) deplace(s) dans la corbeille pour la plage."

    elif action == "restore_serial":
        serial = normalize_serial(data.get("serial", ""))
        old = products.find_any_by_serial(serial) if serial else None
        count = products.restore_serial(serial, user)
        if old:
            logger.log(user, serial, "restored", product_dict(old), {"restored": count})
        message = f"{count} produit restaure."

    elif action == "restore_all":
        count = products.restore_all(user)
        logger.log(user, "*", "bulk_restored", None, {"count": count})
        message = f"{count} produit(s) restaure(s)."

    elif action == "empty_trash":
        count = products.empty_trash()
        logger.log(user, "*", "deleted", None, {"permanent": True, "count": count})
        message = f"{count} produit(s) supprime(s) definitivement."

    db.commit()
    return message
