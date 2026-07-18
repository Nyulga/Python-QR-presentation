"""Curseur OPAQUE de pagination de ``/api/mobile/products`` (durcissement C4).

Couche : domaine (service sans etat). Module metier : API mobile.

Decision figee avec Codex (docs/api/MOBILE_API_1_2.md) : la pagination expose un
``next_cursor`` OPAQUE que l'APK renvoie tel quel. Le serveur y encode l'``id``
pivot (tri stable ``id DESC``, page suivante = ``id < pivot``) ET une empreinte
des FILTRES actifs (recherche / type / famille / reference). Si les filtres
changent entre deux pages, l'empreinte ne correspond plus → ``400
cursor_invalid`` (l'APK repart de la premiere page). Le curseur est SIGNE
(``itsdangerous``, cle secrete de l'app) : une valeur falsifiee ou tronquee est
rejetee de la meme facon, sans jamais interpreter un ``id`` arbitraire.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from itsdangerous import BadData, URLSafeSerializer

from app.core.config import get_settings
from app.core.security import ApiError

_SALT = "mobile-products-cursor-v1"


def _serializer() -> URLSafeSerializer:
    # Signe avec la cle secrete de l'app : le curseur est inviolable (toute
    # alteration casse la signature → cursor_invalid).
    return URLSafeSerializer(get_settings().secret_key, salt=_SALT)


def filters_fingerprint(filters: dict[str, Any]) -> str:
    """Empreinte courte et stable de l'ensemble des filtres actifs.

    Insensible a l'ordre des cles (``sort_keys``). Deux requetes aux memes
    filtres produisent la meme empreinte ; un filtre modifie la change → le
    curseur emis sous les anciens filtres devient invalide.
    """
    canonical = json.dumps(filters, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def encode_products_cursor(after_id: int, filters: dict[str, Any]) -> str:
    """Encode le curseur opaque de la page suivante (pivot ``after_id`` + filtres)."""
    return _serializer().dumps({"a": int(after_id), "f": filters_fingerprint(filters)})


def decode_products_cursor(token: str, filters: dict[str, Any]) -> int:
    """Decode le curseur → ``id`` pivot. Leve ``ApiError(400, cursor_invalid)``.

    Rejet si : signature invalide/tronquee, structure inattendue, ``id`` non
    entier, ou empreinte de filtres differente (les filtres ont change depuis
    l'emission du curseur).
    """
    clean = str(token or "").strip()
    try:
        data = _serializer().loads(clean)
    except BadData:
        raise ApiError(400, "Curseur de pagination invalide.", "cursor_invalid") from None
    if (
        not isinstance(data, dict)
        or "a" not in data
        or data.get("f") != filters_fingerprint(filters)
    ):
        raise ApiError(400, "Curseur de pagination invalide.", "cursor_invalid")
    try:
        after_id = int(data["a"])
    except (TypeError, ValueError):
        raise ApiError(400, "Curseur de pagination invalide.", "cursor_invalid") from None
    if after_id < 0:
        raise ApiError(400, "Curseur de pagination invalide.", "cursor_invalid")
    return after_id
