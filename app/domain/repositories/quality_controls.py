"""Contrôles qualité par numéro de série + historique (accès MySQL).

Couche : domaine (infrastructure d'accès données). Module métier : contrôle qualité.
Contient la sérialisation des contrôles/historique et le repository
``QualityControlRepository`` (upsert du contrôle courant, statistiques, historique
append-only A27, réinitialisation, purge). Le repository des RÈGLES QC vit dans
``quality_rules.py`` ; ``quality.py`` reste une façade de ré-export.

Extrait de l'ancien ``quality.py`` (955 L) — déplacement pur, comportement inchangé.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import case, delete, func, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.orm import Session

from app.domain.constants import (
    QUALITY_KO,
    QUALITY_OK,
    QUALITY_PENDING,
    QUALITY_RESULT_LABELS,
    UNASSIGNED_PRODUCT,
)
from app.domain.models import (
    Product,
    QualityControl,
    QualityControlHistory,
    User,
    utc_now,
)


def quality_control_dict(quality: QualityControl | None) -> dict[str, Any] | None:
    if quality is None:
        return None
    details: list[dict[str, Any]] = []
    if quality.details_json:
        try:
            parsed = json.loads(quality.details_json)
        except json.JSONDecodeError:
            parsed = []
        if isinstance(parsed, list):
            details = [item for item in parsed if isinstance(item, dict)]
    return {
        "id": quality.id,
        "serial": quality.serial,
        "resultat": quality.resultat,
        "controle_visuel": quality.controle_visuel,
        "controle_fonctionnel": quality.controle_fonctionnel,
        "controle_etiquette": quality.controle_etiquette,
        "checks": details,
        "current_step": quality.current_step,
        "total_steps": quality.total_steps,
        "completed_steps": quality.completed_steps,
        "commentaire": quality.commentaire,
        "updated_by": quality.updated_by,
        "created_at": quality.created_at,
        "updated_at": quality.updated_at,
    }


def quality_history_dict(row: QualityControlHistory) -> dict[str, Any]:
    """Instantané d'historique QC pour l'affichage (A27)."""
    details: list[dict[str, Any]] = []
    if row.details_json:
        try:
            parsed = json.loads(row.details_json)
        except json.JSONDecodeError:
            parsed = []
        if isinstance(parsed, list):
            details = [item for item in parsed if isinstance(item, dict)]
    return {
        "id": row.id,
        "serial": row.serial,
        "event": row.event,
        "resultat": row.resultat,
        "resultat_label": QUALITY_RESULT_LABELS.get(row.resultat, row.resultat),
        "controle_visuel": row.controle_visuel,
        "controle_fonctionnel": row.controle_fonctionnel,
        "controle_etiquette": row.controle_etiquette,
        "checks": details,
        "current_step": row.current_step,
        "total_steps": row.total_steps,
        "completed_steps": row.completed_steps,
        "commentaire": row.commentaire,
        "updated_by": row.updated_by,
        "recorded_at": row.recorded_at,
    }


class QualityControlRepository:
    """Controle qualite associe a chaque numero de serie."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def find_by_serial(self, serial: str) -> dict[str, Any] | None:
        row = self.db.scalar(
            select(QualityControl).where(QualityControl.serial == serial).limit(1)
        )
        return quality_control_dict(row)

    def find_by_serials(self, serials: list[str]) -> dict[str, dict[str, Any]]:
        if not serials:
            return {}
        rows = self.db.scalars(
            select(QualityControl).where(QualityControl.serial.in_(serials))
        ).all()
        return {row.serial: quality_control_dict(row) or {} for row in rows}

    def stats(self) -> dict[str, int]:
        base_product = (
            Product.deleted_at.is_(None)
            & (Product.produit != UNASSIGNED_PRODUCT)
            & Product.produit.notlike("Article non cr%")
        )
        row = self.db.execute(
            select(
                func.coalesce(
                    func.sum(case((base_product & (QualityControl.resultat == QUALITY_OK), 1), else_=0)),
                    0,
                ).label("ok"),
                func.coalesce(
                    func.sum(case((base_product & (QualityControl.resultat == QUALITY_KO), 1), else_=0)),
                    0,
                ).label("ko"),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                base_product
                                & (
                                    QualityControl.id.is_(None)
                                    | (QualityControl.resultat != QUALITY_OK)
                                ),
                                1,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ).label("a_traiter"),
            )
            .select_from(Product)
            .outerjoin(QualityControl, Product.serial == QualityControl.serial)
        ).one()
        return {
            "ok": int(row.ok or 0),
            "ko": int(row.ko or 0),
            "a_traiter": int(row.a_traiter or 0),
        }

    def upsert(self, data: dict[str, Any]) -> None:
        details = data.get("checks")
        details_json = json.dumps(details, ensure_ascii=False) if isinstance(details, list) else None
        stmt = mysql_insert(QualityControl).values(
            serial=data["serial"],
            resultat=data["resultat"],
            controle_visuel=data["controle_visuel"],
            controle_fonctionnel=data["controle_fonctionnel"],
            controle_etiquette=data["controle_etiquette"],
            details_json=details_json,
            current_step=int(data.get("current_step") or 1),
            total_steps=int(data.get("total_steps") or 1),
            completed_steps=int(data.get("completed_steps") or 0),
            commentaire=data.get("commentaire") or None,
            updated_by=data.get("updated_by"),
            created_at=func.now(),
            updated_at=func.now(),
        )
        stmt = stmt.on_duplicate_key_update(
            resultat=stmt.inserted.resultat,
            controle_visuel=stmt.inserted.controle_visuel,
            controle_fonctionnel=stmt.inserted.controle_fonctionnel,
            controle_etiquette=stmt.inserted.controle_etiquette,
            details_json=stmt.inserted.details_json,
            current_step=stmt.inserted.current_step,
            total_steps=stmt.inserted.total_steps,
            completed_steps=stmt.inserted.completed_steps,
            commentaire=stmt.inserted.commentaire,
            updated_by=stmt.inserted.updated_by,
            updated_at=func.now(),
        )
        self.db.execute(stmt)
        # A27 : trace l'enregistrement dans l'historique (append-only).
        self._record_history(
            serial=data["serial"],
            event="saved",
            resultat=data["resultat"],
            controle_visuel=data["controle_visuel"],
            controle_fonctionnel=data["controle_fonctionnel"],
            controle_etiquette=data["controle_etiquette"],
            details_json=details_json,
            current_step=int(data.get("current_step") or 1),
            total_steps=int(data.get("total_steps") or 1),
            completed_steps=int(data.get("completed_steps") or 0),
            commentaire=data.get("commentaire") or None,
            updated_by=data.get("updated_by"),
        )

    def _record_history(
        self,
        *,
        serial: str,
        event: str,
        resultat: str,
        controle_visuel: str,
        controle_fonctionnel: str,
        controle_etiquette: str,
        details_json: str | None,
        current_step: int,
        total_steps: int,
        completed_steps: int,
        commentaire: str | None,
        updated_by: str | None,
    ) -> None:
        """A27 : ajoute un instantané QC dans controles_qualite_historique.

        Append-only (INSERT simple) : conserve chaque contrôle successif que la
        table ``controles_qualite`` (1 ligne par serial) écraserait sinon.
        """
        self.db.add(
            QualityControlHistory(
                serial=serial,
                event=event,
                resultat=resultat,
                controle_visuel=controle_visuel,
                controle_fonctionnel=controle_fonctionnel,
                controle_etiquette=controle_etiquette,
                details_json=details_json,
                current_step=int(current_step or 1),
                total_steps=int(total_steps or 1),
                completed_steps=int(completed_steps or 0),
                commentaire=commentaire or None,
                updated_by=updated_by,
                recorded_at=utc_now(),
            )
        )

    def history_for_serial(self, serial: str, limit: int = 100) -> list[dict[str, Any]]:
        """Historique QC d'un numéro de série, du plus récent au plus ancien (A27)."""
        rows = self.db.scalars(
            select(QualityControlHistory)
            .where(QualityControlHistory.serial == serial)
            .order_by(
                QualityControlHistory.recorded_at.desc(),
                QualityControlHistory.id.desc(),
            )
            .limit(max(1, int(limit or 100)))
        ).all()
        return [quality_history_dict(row) for row in rows]

    def reset_for_serial(self, serial: str, user: User | None = None) -> None:
        # A27 : avant d'écraser, fige l'état courant (le contrôle qu'on réinitialise).
        existing = self.db.scalar(
            select(QualityControl).where(QualityControl.serial == serial).limit(1)
        )
        if existing is not None:
            self._record_history(
                serial=serial,
                event="reset",
                resultat=existing.resultat,
                controle_visuel=existing.controle_visuel,
                controle_fonctionnel=existing.controle_fonctionnel,
                controle_etiquette=existing.controle_etiquette,
                details_json=existing.details_json,
                current_step=existing.current_step,
                total_steps=existing.total_steps,
                completed_steps=existing.completed_steps,
                commentaire=existing.commentaire,
                updated_by=user.username if user else existing.updated_by,
            )
        self.db.execute(
            mysql_insert(QualityControl).values(
                serial=serial,
                resultat=QUALITY_PENDING,
                controle_visuel=QUALITY_PENDING,
                controle_fonctionnel=QUALITY_PENDING,
                controle_etiquette=QUALITY_PENDING,
                details_json=None,
                current_step=1,
                total_steps=1,
                completed_steps=0,
                updated_by=user.username if user else None,
                created_at=func.now(),
                updated_at=func.now(),
            ).on_duplicate_key_update(
                resultat=QUALITY_PENDING,
                controle_visuel=QUALITY_PENDING,
                controle_fonctionnel=QUALITY_PENDING,
                controle_etiquette=QUALITY_PENDING,
                details_json=None,
                current_step=1,
                total_steps=1,
                completed_steps=0,
                updated_by=user.username if user else None,
                updated_at=func.now(),
            )
        )

    def delete_history(self, serials: list[str]) -> int:
        clean_serials = sorted({str(serial or "").strip() for serial in serials if str(serial or "").strip()})
        if not clean_serials:
            return 0
        # A27 : le nettoyage "reset test" efface aussi l'historique de ces numéros.
        self.db.execute(
            delete(QualityControlHistory).where(QualityControlHistory.serial.in_(clean_serials))
        )
        result = self.db.execute(
            delete(QualityControl).where(QualityControl.serial.in_(clean_serials))
        )
        return int(result.rowcount or 0)

    def delete_all_history(self) -> int:
        self.db.execute(delete(QualityControlHistory))
        result = self.db.execute(delete(QualityControl))
        return int(result.rowcount or 0)
