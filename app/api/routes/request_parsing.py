"""Parsing des corps de requete pour les routes API.

Couche presentation API. Le module accepte les formats historiques JSON, CSV et
formulaire utilises par l'application mobile et les routes d'administration.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import Request

from app.core.security import ApiError

async def request_data(request: Request) -> dict[str, Any]:
    content_type = request.headers.get("content-type", "")

    if "application/json" in content_type:
        raw = (await request.body()).decode("utf-8", errors="replace").strip()
        if raw.startswith("(") and raw.endswith(")"):
            raw = raw[1:-1].strip()
        if not raw:
            return {}
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            raise ApiError(400, "JSON invalide.") from None
        return data if isinstance(data, dict) else {}

    if "text/csv" in content_type:
        return {"csv": (await request.body()).decode("utf-8-sig", errors="replace")}

    form = await request.form()
    return dict(form)
