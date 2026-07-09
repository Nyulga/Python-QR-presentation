"""Primitives de routage HTTP partagées par les routes HTML.

Couche : présentation. Deux utilitaires transverses de construction de réponse /
lecture de requête : redirection (``redirect_to``) et normalisation d'un paramètre
de filtre entier (``filter_int``). Extrait de l'ancien ``common.py`` (nom vague, §14).
"""

from __future__ import annotations

from starlette.requests import Request
from starlette.responses import RedirectResponse

from app.core.templating import route_path


def redirect_to(path: str, **params: object) -> RedirectResponse:
    """Construit une redirection 303 (See Other) vers ``path`` avec paramètres."""
    return RedirectResponse(route_path(path, **params), status_code=303)


def filter_int(value: object, default: int = 0) -> int:
    """Convertit un parametre de filtre en entier >= 0, tolerant au vide.

    Les selects HTML envoient une chaine vide pour l'option "Tous", ce qu'un
    parametre FastAPI type ``int`` refuse (erreur 422). On accepte donc une
    chaine et on convertit ici sans jamais lever d'exception, URL forgee comprise.
    """
    try:
        return max(0, int(str(value).strip() or default))
    except (TypeError, ValueError):
        return default


def is_live_fragment(request: Request) -> bool:
    """Vrai si la requête vient du module « sans refresh » (live-forms.js).

    Dans ce cas, une route renvoie le PARTIEL HTML à échanger dans le DOM au lieu
    d'une redirection. Sans cet en-tête (JS absent), le comportement historique
    (POST → redirect) est conservé — repli intégral, zéro fonctionnalité perdue.
    """
    return request.headers.get("X-Live-Fragment") == "1"
