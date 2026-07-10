"""Diff lisible d'un log produit pour l'affichage de la traçabilité (recette prod BUG-6).

Les logs stockent l'état AVANT/APRÈS du produit en JSON (``product_dict``). Les
afficher bruts est illisible pour l'opérateur. Ce module transforme les deux
instantanés en une liste de **champs réellement modifiés**, avec des libellés en
clair et en masquant les champs techniques (ids, horodatages, colonnes d'audit).

Fonction pure (aucune dépendance BD) → testable et réutilisable en filtre Jinja.
"""

from __future__ import annotations

import json
from typing import Any

# Champs techniques jamais montrés à l'opérateur.
_HIDDEN_FIELDS = frozenset(
    {
        "id",
        "created_at",
        "updated_at",
        "deleted_at",
        "created_by_user_id",
        "updated_by_user_id",
        "updated_by",
        # Contrôle qualité : détails techniques bruts (illisibles pour l'opérateur).
        # On ne garde que « Résultat contrôle » (``resultat``, ci-dessous).
        "checks",
        "controle_visuel",
        "controle_fonctionnel",
        "controle_etiquette",
        "completed_steps",
        "total_steps",
        "current_step",
    }
)

# Libellés lisibles + ORDRE d'affichage des champs produit.
_FIELD_LABELS: dict[str, str] = {
    "serial": "N° de série",
    "statut": "Statut",
    "resultat": "Résultat contrôle",
    "produit": "Sous-ensemble",
    "reference_id": "Référence",
    "emplacement": "Emplacement",
    "client": "Client",
    "order_number": "N° de commande",
    "ordre_fabrication": "Ordre de fabrication",
    "date_fab": "Date de fabrication",
    "facture": "Facturé",
    "date_facturation": "Date de facturation",
    "commentaire": "Commentaire",
    "sous_ensemble_id": "Sous-ensemble (id)",
    "product_family_id": "Famille (id)",
}


def _parse(value: Any) -> dict[str, Any] | None:
    """Parse une valeur de log en dict, ou None si ce n'est pas un objet JSON."""
    if value in (None, ""):
        return {}
    if isinstance(value, dict):
        return value
    try:
        data = json.loads(value)
    except (TypeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


# Valeurs codées → libellés lisibles, par champ.
_VALUE_LABELS: dict[str, dict[str, str]] = {
    "resultat": {"en_attente": "en attente", "ok": "conforme", "ko": "non conforme"},
    "facture": {"1": "oui", "0": "non", "True": "oui", "False": "non"},
}


def _fmt(value: Any) -> str:
    """Rend une valeur lisible (vide → « — », booléens en français)."""
    if value is None or value == "":
        return "—"
    if value is True:
        return "oui"
    if value is False:
        return "non"
    return str(value)


def _fmt_value(key: str, value: Any) -> str:
    """Comme ``_fmt`` mais applique un libellé de valeur codée si le champ en a un."""
    mapping = _VALUE_LABELS.get(key)
    if mapping is not None:
        candidate = mapping.get(value)
        if candidate is None and value is not None:
            candidate = mapping.get(str(value))
        if candidate is not None:
            return candidate
    return _fmt(value)


def readable_log_changes(before: Any, after: Any) -> list[dict[str, str]] | None:
    """Liste des champs modifiés entre deux instantanés de log.

    Retourne ``[{"label", "before", "after"}, ...]`` pour les seuls champs qui
    changent (champs techniques exclus), dans un ordre lisible. Retourne ``None``
    si aucune des deux valeurs n'est un objet JSON exploitable (le gabarit retombe
    alors sur l'affichage brut). Liste vide = pas de changement significatif.
    """
    parsed_before = _parse(before)
    parsed_after = _parse(after)
    if parsed_before is None and parsed_after is None:
        return None
    old = parsed_before or {}
    new = parsed_after or {}

    changes: list[dict[str, str]] = []
    seen: set[str] = set()
    # 1) champs connus, dans l'ordre défini.
    for key, label in _FIELD_LABELS.items():
        seen.add(key)
        if key in _HIDDEN_FIELDS:
            continue
        if (key in old or key in new) and old.get(key) != new.get(key):
            changes.append(
                {"label": label, "before": _fmt_value(key, old.get(key)), "after": _fmt_value(key, new.get(key))}
            )
    # 2) autres champs modifiés (hors techniques), best-effort.
    for key in sorted(set(old) | set(new)):
        if key in seen or key in _HIDDEN_FIELDS:
            continue
        if old.get(key) != new.get(key):
            changes.append(
                {"label": key, "before": _fmt_value(key, old.get(key)), "after": _fmt_value(key, new.get(key))}
            )
    return changes
