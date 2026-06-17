"""Helpers de dates pour stockage UTC et affichage local."""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.config import get_settings


def app_timezone() -> ZoneInfo:
    timezone_name = get_settings().timezone.strip() or "Europe/Paris"
    try:
        return ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        return ZoneInfo("Europe/Paris")


def localize_datetime(value: datetime | str | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return None
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        value = parsed
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(app_timezone())


def format_local_datetime(value: datetime | str | None, fmt: str = "%d/%m/%Y %H:%M:%S") -> str:
    local_value = localize_datetime(value)
    if local_value is None:
        return "" if value is None else str(value)
    return local_value.strftime(fmt)
