"""Cas d'usage : photos d'emballage des bons de livraison (#9).

Couche : application. Module métier : logistique.
Portent la transaction de l'ajout / suppression d'une photo d'emballage attachée
à un bon de livraison (traçabilité interne). Le contenu du fichier est déjà lu
par la route/endpoint appelant ; la validation (type/taille/quota) vit dans le
repository. Effets : écriture BD (photo, journal) + commit/rollback.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.domain.models import User
from app.domain.repositories import DeliveryNoteRepository, ProductLogger


def ajouter_photo_bon_livraison(
    db: Session,
    user: User,
    delivery_note_id: int,
    image: bytes,
    content_type: str,
    filename: str,
) -> tuple[bool, str, int | None]:
    """Attache une photo d'emballage à un bon de livraison ; commit si ok.

    Retour : ``(ok, message, photo_id)``. Rollback si le repo refuse (format,
    taille, quota).
    """
    ok, message, photo_id = DeliveryNoteRepository(db).add_photo(
        delivery_note_id, image, content_type, filename, user
    )
    if ok:
        ProductLogger(db).log(
            user,
            "*",
            "delivery_note_photo_added",
            None,
            {"delivery_note_id": delivery_note_id, "photo_id": photo_id},
        )
        db.commit()
    else:
        db.rollback()
    return ok, message, photo_id


def supprimer_photo_bon_livraison(db: Session, user: User, photo_id: int) -> bool:
    """Supprime une photo d'emballage ; commit si supprimée, rollback sinon."""
    if DeliveryNoteRepository(db).delete_photo(photo_id):
        ProductLogger(db).log(user, "*", "delivery_note_photo_deleted", {"photo_id": photo_id}, None)
        db.commit()
        return True
    db.rollback()
    return False
