"""Repository des bons de livraison persistes.

Un bon de livraison = instantane fige d'une expedition (1..N produits, dont
eventuellement des bundles entiers) cree au moment de l'expedition (web ou
mobile) depuis la Logistique. Meme principe que la fiche de fin de fabrication :
on stocke les metadonnees + un snapshot JSON (``rows_json``) plutot que le PDF,
ce qui permet de regenerer le document fidele meme si la configuration des
champs evolue. Document interne : pas de page publique/QR.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.file_signatures import sniff_image_type
from app.domain.constants import DELIVERY_NOTE_SERIAL_PREFIX
from app.domain.models import DeliveryNote, DeliveryNotePhoto, utc_now
from app.domain.repositories.document_counter import DocumentCounterRepository


class DeliveryNoteRepository:
    SERIAL_PREFIX = DELIVERY_NOTE_SERIAL_PREFIX

    def __init__(self, db: Session) -> None:
        self.db = db

    def _next_serial(self) -> str:
        # Durcissement C1 : numero reserve par compteur monotone verrouille
        # (``SELECT ... FOR UPDATE``), plus de ``COUNT(*)+1`` reutilisable.
        return DocumentCounterRepository(self.db).reserve_next_serial("delivery_note")

    def create_from_entries(
        self,
        *,
        fields: list[dict[str, Any]],
        entries: list[dict[str, Any]],
        bundles: list[dict[str, Any]] | None = None,
        user,
        order_number: str = "",
    ) -> DeliveryNote | None:
        """Cree un bon de livraison a partir des produits effectivement expedies.

        ``fields`` : champs « logistique » actifs (ordre des colonnes), chacun
        ``{"id": int, "label": str}``. ``entries`` : une ligne par produit
        expedie, ``{"serial", "product_family", "sous_ensemble",
        "reference_code", "reference_designation", "bundle_serial",
        "values": {str(field_id): valeur}}``. ``bundles`` : bundles entiers
        expedies, ``{"serial", "label", "count"}``.
        """
        if not entries:
            return None
        bundles = bundles or []
        fields_meta = [{"id": int(f["id"]), "label": str(f.get("label") or "")} for f in fields]
        snapshot = {"fields": fields_meta, "rows": entries, "bundles": bundles}
        note = DeliveryNote(
            serial=self._next_serial(),
            order_number=str(order_number or "").strip()[:255] or None,
            product_count=len(entries),
            bundle_count=len(bundles),
            rows_json=json.dumps(snapshot, ensure_ascii=False),
            created_by_user_id=user.id,
            created_by_username=user.username,
            created_at=utc_now(),
        )
        self.db.add(note)
        self.db.flush()
        return note

    def search(self, query: str = "", limit: int = 200) -> list[dict[str, Any]]:
        safe_limit = max(1, min(int(limit or 200), 500))
        statement = select(DeliveryNote)
        clean = str(query or "").strip()
        if clean:
            like = f"%{clean}%"
            statement = statement.where(
                or_(
                    DeliveryNote.serial.like(like),
                    DeliveryNote.order_number.like(like),
                    DeliveryNote.created_by_username.like(like),
                    # le snapshot contient les series produits + bundles + familles
                    DeliveryNote.rows_json.like(like),
                )
            )
        rows = self.db.scalars(
            statement.order_by(DeliveryNote.id.desc()).limit(safe_limit)
        ).all()
        return [
            {
                "id": note.id,
                "serial": note.serial,
                "order_number": note.order_number or "",
                "product_count": int(note.product_count or 0),
                "bundle_count": int(note.bundle_count or 0),
                "created_by": note.created_by_username or "",
                "created_at": note.created_at,
            }
            for note in rows
        ]

    @staticmethod
    def _parse_snapshot(note: DeliveryNote) -> dict[str, Any]:
        try:
            data = json.loads(note.rows_json or "{}")
        except (ValueError, TypeError):
            data = {}
        fields = data.get("fields") if isinstance(data.get("fields"), list) else []
        rows = data.get("rows") if isinstance(data.get("rows"), list) else []
        bundles = data.get("bundles") if isinstance(data.get("bundles"), list) else []
        return {"fields": fields, "rows": rows, "bundles": bundles}

    def find_by_serial(self, serial: str) -> dict[str, Any] | None:
        note = self.db.scalar(
            select(DeliveryNote).where(DeliveryNote.serial == str(serial or "").strip())
        )
        if note is None:
            return None
        snapshot = self._parse_snapshot(note)
        return {
            "id": note.id,
            "serial": note.serial,
            "order_number": note.order_number or "",
            "product_count": int(note.product_count or 0),
            "bundle_count": int(note.bundle_count or 0),
            "created_by": note.created_by_username or "",
            "created_at": note.created_at,
            "fields": snapshot["fields"],
            "rows": snapshot["rows"],
            "bundles": snapshot["bundles"],
        }

    # ── Photos d'emballage (#9) — traçabilité interne, contenu en base ──────
    _ALLOWED_PHOTO_TYPES = {"image/jpeg", "image/png", "image/webp", "image/heic"}
    MAX_PHOTO_BYTES = 8 * 1024 * 1024  # 8 Mo / photo
    MAX_PHOTOS_PER_NOTE = 30

    def add_photo(
        self,
        delivery_note_id: int,
        image: bytes,
        content_type: str,
        filename: str,
        user: Any,
    ) -> tuple[bool, str, int | None]:
        """Ajoute une photo d'emballage à un bon de livraison. Sans commit.

        Retour : ``(ok, message, photo_id)``. Refuse un type non-image, une photo
        vide/trop lourde, ou au-delà du quota par bon.
        """
        ctype = str(content_type or "").split(";")[0].strip().lower()
        if ctype not in self._ALLOWED_PHOTO_TYPES:
            return False, "Format non supporté (JPEG, PNG, WEBP ou HEIC).", None
        if not image:
            return False, "Photo vide.", None
        if len(image) > self.MAX_PHOTO_BYTES:
            return False, "Photo trop lourde (max 8 Mo).", None
        # Durcissement C2 : le Content-Type déclaré est falsifiable. On vérifie les
        # *magic bytes* réels — un fichier dont la signature n'est pas une image
        # (ou ne correspond pas au type annoncé) est refusé avant stockage.
        sniffed = sniff_image_type(bytes(image[:16]))
        if sniffed is None or sniffed not in self._ALLOWED_PHOTO_TYPES:
            return False, "Le fichier n'est pas une image valide (signature invalide).", None
        if self.count_photos(delivery_note_id) >= self.MAX_PHOTOS_PER_NOTE:
            return False, f"Maximum {self.MAX_PHOTOS_PER_NOTE} photos par bon de livraison.", None
        photo = DeliveryNotePhoto(
            delivery_note_id=delivery_note_id,
            image=image,
            content_type=ctype,
            filename=str(filename or "")[:200] or None,
            uploaded_by_user_id=getattr(user, "id", None),
            uploaded_by_username=getattr(user, "username", None),
        )
        self.db.add(photo)
        self.db.flush()
        return True, "Photo ajoutée.", photo.id

    def count_photos(self, delivery_note_id: int) -> int:
        return int(
            self.db.scalar(
                select(func.count())
                .select_from(DeliveryNotePhoto)
                .where(DeliveryNotePhoto.delivery_note_id == delivery_note_id)
            )
            or 0
        )

    def photos_for_note(self, delivery_note_id: int) -> list[dict[str, Any]]:
        """Métadonnées des photos (SANS le binaire) pour l'affichage/traçabilité."""
        rows = self.db.scalars(
            select(DeliveryNotePhoto)
            .where(DeliveryNotePhoto.delivery_note_id == delivery_note_id)
            .order_by(DeliveryNotePhoto.id)
        ).all()
        return [
            {
                "id": p.id,
                "content_type": p.content_type or "image/jpeg",
                "filename": p.filename or "",
                "uploaded_by": p.uploaded_by_username or "",
                "created_at": p.created_at,
            }
            for p in rows
        ]

    def get_photo(self, photo_id: int) -> tuple[bytes, str] | None:
        """Contenu binaire + type d'une photo (service du fichier), ou None."""
        photo = self.db.get(DeliveryNotePhoto, photo_id)
        if photo is None or not photo.image:
            return None
        return bytes(photo.image), (photo.content_type or "image/jpeg")

    def delete_photo(self, photo_id: int) -> bool:
        """Supprime une photo. Sans commit. Retour : supprimée ?"""
        photo = self.db.get(DeliveryNotePhoto, photo_id)
        if photo is None:
            return False
        self.db.delete(photo)
        self.db.flush()
        return True

    def delete(self, serial: str) -> dict[str, Any] | None:
        note = self.db.scalar(
            select(DeliveryNote).where(DeliveryNote.serial == str(serial or "").strip())
        )
        if note is None:
            return None
        info = {
            "serial": note.serial,
            "product_count": int(note.product_count or 0),
            "bundle_count": int(note.bundle_count or 0),
        }
        self.db.delete(note)
        self.db.flush()
        return info
