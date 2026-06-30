"""Repository des alertes d'exploitation produit.

Couche : infrastructure (acces MySQL). Alertes admins (product_alerts), p. ex.
« article manquant ». Re-exporte par le package.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.repositories.base import (
    AbstractProductAlertRepository,
)
from app.domain.constants import (
    MISSING_ARTICLE_CHOICE,
)
from app.domain.models import (
    ProductAlert,
    User,
    utc_now,
)


class ProductAlertRepository(AbstractProductAlertRepository):
    """Alertes d'exploitation visibles par les admins."""

    MISSING_ARTICLE = "missing_article"

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_missing_article(
        self,
        serial: str,
        user: User,
        requested_value: str = "",
        message: str = "",
    ) -> ProductAlert:
        clean_serial = str(serial or "").strip()[:100]
        existing = self.db.scalar(
            select(ProductAlert)
            .where(
                ProductAlert.serial == clean_serial,
                ProductAlert.alert_type == self.MISSING_ARTICLE,
                ProductAlert.status == "open",
            )
            .limit(1)
        )
        if existing:
            return existing
        alert = ProductAlert(
            serial=clean_serial,
            alert_type=self.MISSING_ARTICLE,
            requested_value=(requested_value or MISSING_ARTICLE_CHOICE)[:150],
            message=message[:1000] if message else None,
            status="open",
            created_by_user_id=user.id,
            created_by_username=user.username,
            created_at=utc_now(),
        )
        self.db.add(alert)
        return alert

    def open_missing_article_alerts(self, limit: int = 20) -> list[dict[str, Any]]:
        rows = self.db.scalars(
            select(ProductAlert)
            .where(
                ProductAlert.alert_type == self.MISSING_ARTICLE,
                ProductAlert.status == "open",
            )
            .order_by(ProductAlert.created_at.desc(), ProductAlert.id.desc())
            .limit(max(1, min(int(limit or 20), 100)))
        ).all()
        return [
            {
                "id": row.id,
                "serial": row.serial,
                "requested_value": row.requested_value,
                "message": row.message,
                "created_by_username": row.created_by_username,
                "created_at": row.created_at,
            }
            for row in rows
        ]

    def resolve(self, alert_id: int, user: User) -> tuple[bool, str]:
        alert = self.db.get(ProductAlert, int(alert_id))
        if alert is None or alert.status != "open":
            return False, ""
        alert.status = "resolved"
        alert.resolved_by_user_id = user.id
        alert.resolved_at = utc_now()
        return True, alert.serial
