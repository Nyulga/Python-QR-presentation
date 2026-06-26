"""Repository des fiches de fin de fabrication persistees.

Une fiche = instantane fige d'un lot valide (1..N produits) cree au moment de
la validation (web ou mobile). On stocke les metadonnees + un snapshot JSON
(``rows_json``) plutot que le PDF : la regeneration relit l'instantane, ce qui
garde la fiche fidele meme si la configuration des champs evolue.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.domain.constants import MANUFACTURING_SHEET_SERIAL_PREFIX
from app.domain.models import ManufacturingSheet, utc_now


class ManufacturingSheetRepository:
    SERIAL_PREFIX = MANUFACTURING_SHEET_SERIAL_PREFIX

    def __init__(self, db: Session) -> None:
        self.db = db

    def _next_serial(self) -> str:
        count = int(self.db.scalar(select(func.count()).select_from(ManufacturingSheet)) or 0)
        number = count + 1
        serial = f"{self.SERIAL_PREFIX}{number:06d}"
        while self.db.scalar(
            select(ManufacturingSheet.id).where(ManufacturingSheet.serial == serial).limit(1)
        ):
            number += 1
            serial = f"{self.SERIAL_PREFIX}{number:06d}"
        return serial

    @staticmethod
    def _derive_header(
        entries: list[dict[str, Any]], key: str, provided: str = ""
    ) -> str:
        """Valeur d'en-tete de fiche : la valeur fournie (lot) sinon la valeur
        commune aux lignes, sinon les valeurs distinctes jointes."""
        clean = str(provided or "").strip()
        if clean:
            return clean[:255]
        distinct = list(
            dict.fromkeys(str(entry.get(key) or "").strip() for entry in entries if entry.get(key))
        )
        if len(distinct) == 1:
            return distinct[0][:255]
        return ", ".join(distinct)[:255]

    def create_from_entries(
        self,
        *,
        fields: list[dict[str, Any]],
        entries: list[dict[str, Any]],
        user,
        ordre_fabrication: str = "",
        date_fab: str = "",
    ) -> ManufacturingSheet | None:
        """Cree une fiche a partir des produits effectivement valides.

        ``fields`` : champs production actifs (ordre des colonnes), chacun
        ``{"id": int, "label": str}``. ``entries`` : une ligne par produit
        valide, ``{"serial", "product_family", "sous_ensemble", "date_fab",
        "ordre_fabrication", "values": {str(field_id): valeur}}``.
        """

        if not entries:
            return None
        fields_meta = [{"id": int(f["id"]), "label": str(f.get("label") or "")} for f in fields]
        snapshot = {"fields": fields_meta, "rows": entries}
        sheet = ManufacturingSheet(
            serial=self._next_serial(),
            ordre_fabrication=self._derive_header(entries, "ordre_fabrication", ordre_fabrication),
            date_fab=self._derive_header(entries, "date_fab", date_fab),
            product_count=len(entries),
            rows_json=json.dumps(snapshot, ensure_ascii=False),
            created_by_user_id=user.id,
            created_by_username=user.username,
            created_at=utc_now(),
        )
        self.db.add(sheet)
        self.db.flush()
        return sheet

    def search(self, query: str = "", limit: int = 200) -> list[dict[str, Any]]:
        safe_limit = max(1, min(int(limit or 200), 500))
        statement = select(ManufacturingSheet)
        clean = str(query or "").strip()
        if clean:
            like = f"%{clean}%"
            statement = statement.where(
                or_(
                    ManufacturingSheet.serial.like(like),
                    ManufacturingSheet.ordre_fabrication.like(like),
                    ManufacturingSheet.date_fab.like(like),
                    ManufacturingSheet.created_by_username.like(like),
                    # le snapshot contient les series produits + familles
                    ManufacturingSheet.rows_json.like(like),
                )
            )
        rows = self.db.scalars(
            statement.order_by(ManufacturingSheet.id.desc()).limit(safe_limit)
        ).all()
        return [
            {
                "id": sheet.id,
                "serial": sheet.serial,
                "ordre_fabrication": sheet.ordre_fabrication or "",
                "date_fab": sheet.date_fab or "",
                "product_count": int(sheet.product_count or 0),
                "created_by": sheet.created_by_username or "",
                "created_at": sheet.created_at,
            }
            for sheet in rows
        ]

    @staticmethod
    def _parse_snapshot(sheet: ManufacturingSheet) -> dict[str, Any]:
        try:
            data = json.loads(sheet.rows_json or "{}")
        except (ValueError, TypeError):
            data = {}
        fields = data.get("fields") if isinstance(data.get("fields"), list) else []
        rows = data.get("rows") if isinstance(data.get("rows"), list) else []
        return {"fields": fields, "rows": rows}

    def find_by_serial(self, serial: str) -> dict[str, Any] | None:
        sheet = self.db.scalar(
            select(ManufacturingSheet).where(
                ManufacturingSheet.serial == str(serial or "").strip()
            )
        )
        if sheet is None:
            return None
        snapshot = self._parse_snapshot(sheet)
        return {
            "id": sheet.id,
            "serial": sheet.serial,
            "ordre_fabrication": sheet.ordre_fabrication or "",
            "date_fab": sheet.date_fab or "",
            "product_count": int(sheet.product_count or 0),
            "created_by": sheet.created_by_username or "",
            "created_at": sheet.created_at,
            "fields": snapshot["fields"],
            "rows": snapshot["rows"],
        }

    def delete(self, serial: str) -> dict[str, Any] | None:
        sheet = self.db.scalar(
            select(ManufacturingSheet).where(
                ManufacturingSheet.serial == str(serial or "").strip()
            )
        )
        if sheet is None:
            return None
        info = {"serial": sheet.serial, "product_count": int(sheet.product_count or 0)}
        self.db.delete(sheet)
        self.db.flush()
        return info
