"""Primitives de routage HTTP partagées par les routes HTML.

Couche : présentation. Deux utilitaires transverses de construction de réponse /
lecture de requête : redirection (``redirect_to``) et normalisation d'un paramètre
de filtre entier (``filter_int``). Extrait de l'ancien ``common.py`` (nom vague, §14).
"""

from __future__ import annotations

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
