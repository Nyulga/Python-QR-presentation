"""Parsing des corps de requete pour les routes API.

Couche presentation API. Le module accepte les formats historiques JSON, CSV et
formulaire utilises par l'application mobile et les routes d'administration.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import Request

from app.core.security import ApiError


async def _read_body_bounded(request: Request, max_bytes: int) -> bytes:
    """Lit le corps en s'arrêtant DÈS que ``max_bytes`` est dépassé (413).

    Contrairement à ``request.body()`` (tout ou rien), on itère le flux et on
    coupe au premier octet en trop — le corps trop gros n'est jamais chargé
    intégralement en mémoire. Utilisé pour les routes anonymes (login mobile)
    qui n'ont besoin que de quelques Ko et sont accessibles AVANT authentification.
    """
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > max_bytes:
            raise ApiError(413, "Requête trop volumineuse.")
        chunks.append(chunk)
    return b"".join(chunks)


async def request_data(request: Request, *, max_bytes: int | None = None) -> dict[str, Any]:
    """Décode le corps d'une requête API (JSON, CSV ou formulaire).

    ``max_bytes`` (optionnel) : plafond dédié appliqué EN AMONT aux corps JSON et
    CSV (lecture bornée). À utiliser pour les routes sensibles/anonymes ; laissé à
    ``None`` ailleurs, le plafond global du middleware ``BodyLimitMiddleware``
    s'appliquant alors.
    """
    content_type = request.headers.get("content-type", "")

    if "application/json" in content_type:
        body = (
            await _read_body_bounded(request, max_bytes)
            if max_bytes is not None
            else await request.body()
        )
        raw = body.decode("utf-8", errors="replace").strip()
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
        body = (
            await _read_body_bounded(request, max_bytes)
            if max_bytes is not None
            else await request.body()
        )
        return {"csv": body.decode("utf-8-sig", errors="replace")}

    form = await request.form()
    return dict(form)
