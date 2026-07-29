"""Cas d'usage LOGISTIQUE : bons de livraison (création, suppression).

Couche : application. Module métier : logistique.
Porte les transactions liées aux bons de livraison. La création complète
(expédition produits + bundles + snapshot) est ajoutée au Lot 2 ; ce module
commence par la suppression, qui journalise et valide la transaction.

Effets de bord : écritures BD (suppression du bon, journal d'audit) + commit.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.security import normalize_serial
from app.domain.models import User
from app.domain.repositories import (
    DeliveryNoteRepository,
    ProductLogger,
    ProductRepository,
)


def finaliser_bon_livraison(
    db: Session,
    user: User,
    all_serials: list[str],
    order_number: str,
    note_fields: list[dict[str, Any]],
    entries: list[dict[str, Any]],
    bundles_meta: list[dict[str, Any]],
    shipped_bundles: list[str],
) -> tuple[str, int] | None:
    """Expédie les produits d'un bon de livraison, crée le bon persisté et valide.

    Cas d'usage de l'action « Créer un bon de livraison » : porte la transaction
    finale (SKILL §10). La route lui fournit l'instantané déjà construit (``entries``,
    ``note_fields``, ``bundles_meta``) — capturé AVANT expédition — ; ici on expédie,
    on crée le bon, on journalise puis on commit.

    Préconditions : ``all_serials`` non vide et champs logistique déjà validés
    (``appliquer_et_valider_champs_logistique``).

    Retour : ``(serial_du_bon, nombre_de_produits_expedies)`` ; ``None`` si aucun
    produit n'a pu être expédié (bon non créé → ``rollback``).

    Effets de bord : écritures BD (expédition produits, bon de livraison, journal),
    ``commit`` en cas de succès, ``rollback`` si le bon n'est pas créé.
    """
    products = ProductRepository(db)
    # Le NOM DU CLIENT figure en tête de la packing list : on le fige dans
    # l'instantané, comme le reste du document. Enrichi ICI et non dans les
    # routes, pour que les deux surfaces qui créent un document (web et mobile)
    # en bénéficient sans se dupliquer. Lecture AVANT expédition, dans l'esprit
    # « instantané pris avant l'action ». Produit sans client renseigné → chaîne
    # vide, et l'en-tête n'affiche simplement pas la ligne.
    client_by_serial = {
        str(row.get("serial") or ""): str(row.get("client") or "")
        for row in products.active_by_serials(all_serials)
    }
    for entry in entries:
        entry.setdefault("client", client_by_serial.get(str(entry.get("serial") or ""), ""))
    # v2.66.0 (#4) : recopie du n° de commande sur les produits expédiés.
    count = products.ship(all_serials, user, order_number=order_number)
    note = DeliveryNoteRepository(db).create_from_entries(
        fields=[{"id": int(f["id"]), "label": str(f.get("label") or "")} for f in note_fields],
        entries=entries,
        bundles=bundles_meta,
        user=user,
        order_number=order_number,
    )
    if note is None:
        db.rollback()
        return None
    ProductLogger(db).log(
        user,
        note.serial,
        "delivery_note_created",
        None,
        {
            "products": all_serials,
            "count": count,
            "bundles": shipped_bundles,
            "order_number": order_number,
        },
    )
    db.commit()
    return note.serial, count


def supprimer_bon_livraison(db: Session, user: User, serial: str) -> dict[str, Any] | None:
    """Supprime un bon de livraison et journalise l'action.

    Retour : les infos du bon supprimé (dont ``serial``), ou ``None`` si introuvable
    (la route rend alors le message idoine). Réservé aux rôles admin (contrôlé en route).
    Effets de bord : suppression BD du bon, ligne de journal ``delivery_note_deleted``, commit.
    """
    info = DeliveryNoteRepository(db).delete(normalize_serial(serial))
    if info is None:
        return None
    ProductLogger(db).log(user, info["serial"], "delivery_note_deleted", info, None)
    db.commit()
    return info
