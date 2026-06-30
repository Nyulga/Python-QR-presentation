"""Parametres de synchronisation du miroir public (etat et resultats)."""

from __future__ import annotations

import json
from typing import Any


from app.domain.models import (
    User,
    utc_now,
)


class MirrorSyncSettingsMixin:
    """Parametres de synchronisation du miroir public (etat et resultats)."""

    MIRROR_SYNC_SETTINGS = "mirror_sync_settings"

    DEFAULT_MIRROR_SYNC_SETTINGS = {
        "enabled": False,
        "datasets": ["public_product_sheet"],
        "last_run_at": "",
        "last_status": "",
        "last_message": "",
        "last_counts": {},
    }

    def mirror_sync_settings(self) -> dict[str, Any]:
        settings = dict(self.DEFAULT_MIRROR_SYNC_SETTINGS)
        raw = self.get(self.MIRROR_SYNC_SETTINGS, "")
        if raw:
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = {}
            if isinstance(parsed, dict):
                settings.update(parsed)
        datasets = settings.get("datasets", [])
        if not isinstance(datasets, list):
            datasets = []
        settings["datasets"] = [str(value) for value in datasets if str(value).strip()]
        settings["enabled"] = bool(settings.get("enabled"))
        counts = settings.get("last_counts", {})
        settings["last_counts"] = counts if isinstance(counts, dict) else {}
        return settings

    def set_mirror_sync_settings(
        self,
        enabled: bool,
        datasets: list[str],
        user: User,
    ) -> dict[str, Any]:
        current = self.mirror_sync_settings()
        current["enabled"] = bool(enabled)
        current["datasets"] = datasets
        self.set(self.MIRROR_SYNC_SETTINGS, json.dumps(current, ensure_ascii=False), user)
        return current

    def set_mirror_sync_result(
        self,
        status: str,
        message: str,
        counts: dict[str, int] | None = None,
        user: User | None = None,
    ) -> None:
        current = self.mirror_sync_settings()
        current["last_run_at"] = utc_now().isoformat()
        current["last_status"] = status[:40]
        current["last_message"] = message[:500]
        current["last_counts"] = counts or {}
        self.set(self.MIRROR_SYNC_SETTINGS, json.dumps(current, ensure_ascii=False), user)
