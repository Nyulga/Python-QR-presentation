"""Mise en forme des details de controle qualite (domaine pur).

Role du fichier :
    Fonctions pures partagees par la presentation web (``app/web/routes/quality.py``)
    et l'API mobile (``app/api/routes/quality.py``). Elles normalisent une valeur de
    controle et projettent une liste de details sur les trois colonnes « heritees »
    (visuel / fonctionnel / etiquette).

Couche : domaine — AUCUNE dependance ORM/HTTP/Jinja (donc testable sans base).
Historique : ces helpers etaient dupliques a l'identique dans les deux couches de
    presentation ; ils sont desormais mutualises ici (source unique). Le calcul du
    resultat global vit, lui, dans ``QualityControlRuleRepository.result_from_plan``.
"""

from __future__ import annotations

from typing import Any

from app.domain.constants import QUALITY_PENDING, QUALITY_RESULT_LABELS


def quality_value(value: object) -> str:
    """Normalise une valeur de controle saisie.

    Toute valeur inconnue (hors libelles de resultat valides) retombe sur
    « en attente », ce qui evite d'enregistrer un statut arbitraire.
    """
    candidate = str(value or "").strip()
    return candidate if candidate in QUALITY_RESULT_LABELS else QUALITY_PENDING


def legacy_quality_columns(details: list[dict[str, Any]]) -> tuple[str, str, str]:
    """Projette les details sur les trois colonnes heritees (visuel, fonctionnel,
    etiquette), completees par « en attente » quand il y a moins de trois details.

    Conserve la compatibilite d'export/affichage avec l'ancien modele a trois
    controles fixes.
    """
    values = [detail.get("value", QUALITY_PENDING) for detail in details]
    while len(values) < 3:
        values.append(QUALITY_PENDING)
    return values[0], values[1], values[2]
