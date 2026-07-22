"""Préparation des fiches portail : sanitisation A9 et assets par famille.

Couche : présentation (filtrage AVANT rendu — aucune règle métier).

La fiche portail réutilise les données de la fiche QR publique (spec §9.5 :
« peut reprendre les données déjà visibles ») MAIS ne doit jamais afficher le
token QR complet ni l'URL du QR (arbitrage A9). Les lecteurs miroir actuels
n'exposent pas ces clés au premier niveau — ce filtrage est une CEINTURE :
si une synchronisation future (ou un champ public mal nommé) les introduit
dans ``values``/``payload``/``items``, elles ne sortiront pas du portail.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

# Clés interdites d'affichage côté portail (spec §9.5 / arbitrage A9).
_SENSITIVE_KEYS = frozenset({"public_token", "qr_url"})


def sanitize_public_product(fiche: dict[str, Any]) -> dict[str, Any]:
    """Copie de la fiche produit miroir expurgée des clés sensibles (A9)."""

    clean = dict(fiche)
    for key in _SENSITIVE_KEYS:
        clean.pop(key, None)
    clean["values"] = {
        key: value
        for key, value in dict(clean.get("values") or {}).items()
        if key not in _SENSITIVE_KEYS
    }
    clean["payload"] = [
        item
        for item in (clean.get("payload") or [])
        if str(item.get("key") or "") not in _SENSITIVE_KEYS
    ]
    # Descripteurs de colonnes (Lot 4, catalogue) : même ceinture que le
    # payload — une colonne pointant sur une clé sensible ne doit même pas
    # apparaître dans la liste.
    clean["visible_fields"] = [
        field
        for field in (clean.get("visible_fields") or [])
        if str(field.get("key") or "") not in _SENSITIVE_KEYS
    ]
    return clean


def sanitize_public_bundle(fiche: dict[str, Any]) -> dict[str, Any]:
    """Copie du bundle miroir expurgée des clés sensibles, items compris (A9)."""

    clean = dict(fiche)
    for key in _SENSITIVE_KEYS:
        clean.pop(key, None)
    clean["items"] = [
        {key: value for key, value in dict(item).items() if key not in _SENSITIVE_KEYS}
        for item in (clean.get("items") or [])
    ]
    # Un champ visible pointant sur une clé sensible ne doit même pas créer de colonne.
    clean["visible_fields"] = [
        field
        for field in (clean.get("visible_fields") or [])
        if str(field.get("key") or "") not in _SENSITIVE_KEYS
    ]
    return clean


def bundle_assets_by_family(
    read_assets: Callable[..., dict[str, Any]], bundle: dict[str, Any]
) -> dict[int, dict[str, Any]]:
    """Assets publics (docs/vidéos) par famille des produits du bundle.

    Même assemblage que la fiche bundle QR (``app.public_main``) : une entrée
    par famille ayant au moins un asset.
    """

    assets_by_family: dict[int, dict[str, Any]] = {}
    for family_id in bundle.get("family_ids") or []:
        assets = read_assets(int(family_id))
        if assets:
            assets_by_family[int(family_id)] = assets
    return assets_by_family
