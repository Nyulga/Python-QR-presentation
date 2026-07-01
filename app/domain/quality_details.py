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

from app.domain.constants import (
    FINISHED_MANUFACTURING_STATUS,
    MANUFACTURING_SHEET_STATUS,
    NON_CONFORMING_STATUS,
    QUALITY_KO,
    QUALITY_OK,
    QUALITY_PENDING,
    QUALITY_RESULT_LABELS,
    SHIPPED_STATUS,
    STOCK_LOCATION,
)

# Statuts « avancés » : le produit a dépassé le contrôle qualité initial. Un
# rescan production qui rouvre le contrôle qualité écraserait alors des données
# déjà validées → l'APK doit avertir l'opérateur avant de le laisser modifier.
_ADVANCED_STATUSES = frozenset(
    {
        MANUFACTURING_SHEET_STATUS,
        FINISHED_MANUFACTURING_STATUS,
        SHIPPED_STATUS,
        NON_CONFORMING_STATUS,
    }
)
_CLIENT_LOCATION = "Client"


def quality_overwrite_reason(
    statut: object,
    quality: dict[str, Any] | None,
    emplacement: object = "",
) -> str:
    """Raison pour laquelle un rescan production écraserait des données existantes.

    Source unique partagée par ``scan/check`` (affichage de l'avertissement APK)
    et ``quality/save`` (journalisation de la réécriture). On NE bloque jamais la
    modification : cette fonction ne fait que dire *si* et *pourquoi* prévenir.

    Renvoie un libellé court à afficher, ou ``""`` si le produit est vierge de tout
    contrôle et n'a pas dépassé le contrôle qualité (aucun avertissement).
    """
    resultat = str((quality or {}).get("resultat") or "").strip()
    if resultat in (QUALITY_OK, QUALITY_KO):
        return "Contrôle qualité déjà enregistré"
    clean_statut = str(statut or "").strip()
    if clean_statut in _ADVANCED_STATUSES:
        return f"Statut « {clean_statut} »"
    clean_emplacement = str(emplacement or "").strip()
    if clean_emplacement in (STOCK_LOCATION, _CLIENT_LOCATION):
        return f"Produit en {clean_emplacement.lower()}"
    return ""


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
