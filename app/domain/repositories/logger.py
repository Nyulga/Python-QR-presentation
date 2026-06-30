"""Journalisation des actions produit."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.domain.repositories.base import AbstractProductLogger
from app.domain.models import (
    Product,
    ProductLog,
    User,
    utc_now,
)
from app.domain.repositories.product_mapper import product_dict

class ProductLogger(AbstractProductLogger):
    """Journalise chaque changement produit dans logs_produits."""

    SENSITIVE_KEYS = ("password", "hash", "token", "cookie", "secret", "session", "csrf")
    MAX_VALUE_LENGTH = 8000

    def __init__(self, db: Session) -> None:
        self.db = db
        self._product_id_cache: dict[str, int | None] = {}

    def log(
        self,
        user: User | dict[str, Any] | None,
        serial: str,
        action: str,
        old: Any,
        new: Any,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> ProductLog:
        user_id, username, role = self._user_parts(user)
        log = ProductLog(
            serial=serial[:100],
            product_id=self._product_id(serial, old, new),
            user_id=user_id,
            username=username,
            role=role,
            action=action,
            ancienne_valeur=self._serialize(old),
            nouvelle_valeur=self._serialize(new),
            ip_address=(ip_address or "")[:64] or None,
            user_agent=(user_agent or "")[:255] or None,
            created_at=utc_now(),
        )
        self.db.add(log)
        return log

    def recent_for_serial(self, serial: str, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.db.scalars(
            select(ProductLog)
            .where(ProductLog.serial == serial)
            .order_by(ProductLog.created_at.desc(), ProductLog.id.desc())
            .limit(limit)
        ).all()
        return [self._log_dict(row) for row in rows]

    def recent(self, limit: int = 12) -> list[dict[str, Any]]:
        rows = self.db.scalars(
            select(ProductLog)
            .order_by(ProductLog.created_at.desc(), ProductLog.id.desc())
            .limit(max(1, min(limit, 50)))
        ).all()
        return [self._log_dict(row) for row in rows]

    def latest_by_serials(self, serials: list[str]) -> dict[str, dict[str, Any]]:
        if not serials:
            return {}
        rows = self.db.scalars(
            select(ProductLog)
            .where(ProductLog.serial.in_(serials))
            .order_by(ProductLog.created_at.desc(), ProductLog.id.desc())
        ).all()
        latest: dict[str, dict[str, Any]] = {}
        for row in rows:
            latest.setdefault(row.serial, self._log_dict(row))
        return latest

    def delete_quality_logs(self, serials: list[str]) -> int:
        clean_serials = sorted({str(serial or "").strip() for serial in serials if str(serial or "").strip()})
        if not clean_serials:
            return 0
        result = self.db.execute(
            delete(ProductLog).where(
                ProductLog.serial.in_(clean_serials),
                ProductLog.action == "controle_qualite",
            )
        )
        return int(result.rowcount or 0)

    def delete_all_quality_logs(self) -> int:
        result = self.db.execute(delete(ProductLog).where(ProductLog.action == "controle_qualite"))
        return int(result.rowcount or 0)

    @staticmethod
    def _user_parts(user: User | dict[str, Any] | None) -> tuple[int | None, str, str]:
        if isinstance(user, User):
            return user.id, user.username, user.role
        if isinstance(user, dict):
            return (
                user.get("id"),
                str(user.get("username") or "system"),
                str(user.get("role") or "system"),
            )
        return None, "system", "system"

    def _product_id(self, serial: str, old: Any, new: Any) -> int | None:
        if serial and serial != "*":
            cached_product_id = self._product_id_cache.get(serial)
            if cached_product_id is not None:
                return cached_product_id
            product_id = self.db.scalar(select(Product.id).where(Product.serial == serial).limit(1))
            if product_id:
                self._product_id_cache[serial] = int(product_id)
                return self._product_id_cache[serial]
        for value in (new, old):
            if isinstance(value, Product):
                return value.id
            if isinstance(value, dict) and isinstance(value.get("id"), int):
                if {"serial", "produit", "statut"}.issubset(value):
                    return value["id"]
            if isinstance(value, dict) and isinstance(value.get("product_id"), int):
                return value["product_id"]
        return None

    @staticmethod
    def _log_dict(log: ProductLog) -> dict[str, Any]:
        return {
            "id": log.id,
            "serial": log.serial,
            "product_id": log.product_id,
            "username": log.username,
            "role": log.role,
            "action": log.action,
            "ancienne_valeur": log.ancienne_valeur,
            "nouvelle_valeur": log.nouvelle_valeur,
            "created_at": log.created_at,
        }

    def _scrub(self, value: Any) -> Any:
        if isinstance(value, dict):
            clean: dict[str, Any] = {}
            for key, item in value.items():
                key_text = str(key).lower()
                if any(sensitive in key_text for sensitive in self.SENSITIVE_KEYS):
                    clean[key] = "[redacted]"
                else:
                    clean[key] = self._scrub(item)
            return clean
        if isinstance(value, list):
            return [self._scrub(item) for item in value]
        return value

    def _serialize(self, value: Any) -> str | None:
        if value is None:
            return None
        if isinstance(value, Product):
            value = product_dict(value)
        value = self._scrub(value)
        if isinstance(value, str):
            serialized = value
        else:
            serialized = json.dumps(value, ensure_ascii=False, default=str)
        if len(serialized) > self.MAX_VALUE_LENGTH:
            return serialized[: self.MAX_VALUE_LENGTH] + "...[truncated]"
        return serialized
