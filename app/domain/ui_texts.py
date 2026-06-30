"""Résolution en cascade des libellés d'interface (domaine pur).

Rôle du fichier :
    Fusionner les couches de libellés personnalisables selon la priorité
    métier (mission CMS natif §5) :

        défaut Innled  <  global (admin)  <  rôle  <  utilisateur

    et valider chaque surcouche. C'est la brique « hiérarchie de libellés » du
    CMS natif (remplacement de Directus).

Couche : domaine pur. AUCUNE dépendance ORM/HTTP/Jinja → testable sans base
    (cf. tests/test_ui_texts.py). Le stockage et le cache vivent dans
    ``app/domain/repositories/settings.py`` ; le rendu dans ``app/core/templating.py``.

Repère « clé technique stable » :
    Une surcouche ne peut redéfinir que la **valeur affichée** d'une clé déjà
    connue (présente dans le registre ``DEFAULT_UI_TEXT_GROUPS``). Une clé
    inconnue est ignorée : on ne crée jamais de clé via une personnalisation,
    et le texte affiché ne devient jamais une donnée technique.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

# Longueur maximale d'un libellé (cohérent avec settings.MAX_UI_TEXT_LENGTH).
MAX_UI_TEXT_LENGTH: int = 180


def clean_overlay(raw: object, allowed_keys: Iterable[str]) -> dict[str, str]:
    """Nettoie une surcouche brute (rôle ou utilisateur) avant fusion.

    Règles de sécurité :
        - seules les clés présentes dans ``allowed_keys`` (registre officiel)
          sont conservées : une clé inconnue/forgée est ignorée ;
        - la valeur est convertie en texte, rognée, bornée à ``MAX_UI_TEXT_LENGTH`` ;
        - une valeur vide est écartée (=> la clé hérite de la couche inférieure).

    Le texte reste une donnée de présentation, échappée au rendu par Jinja ;
    aucune URL/HTML n'a de signification ici.
    """

    allowed = set(allowed_keys)
    cleaned: dict[str, str] = {}
    if not isinstance(raw, Mapping):
        return cleaned
    for key, value in raw.items():
        clean_key = str(key).strip()
        if clean_key not in allowed:
            continue
        clean_value = str(value or "").strip()[:MAX_UI_TEXT_LENGTH]
        if clean_value:
            cleaned[clean_key] = clean_value
    return cleaned


def resolve(base: Mapping[str, str], *overlays: Mapping[str, str]) -> dict[str, str]:
    """Applique les surcouches sur la base, dans l'ordre de priorité croissante.

    Paramètres :
        base : libellés de référence déjà fusionnés (défaut + global). Doit
            contenir toutes les clés connues (sert aussi de liste blanche).
        overlays : surcouches déjà nettoyées, de la moins prioritaire à la plus
            prioritaire (typiquement : rôle, puis utilisateur).

    Une surcouche ne peut écraser qu'une clé déjà présente dans ``base`` : aucune
    clé nouvelle n'apparaît jamais via une personnalisation.
    """

    texts = dict(base)
    for overlay in overlays:
        for key, value in overlay.items():
            if key in texts:
                texts[key] = value
    return texts
