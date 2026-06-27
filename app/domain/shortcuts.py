"""Registre officiel des raccourcis de tableau de bord (domaine pur).

Rôle du fichier :
    Définir la **liste blanche** des raccourcis qu'un utilisateur peut épingler
    sur son tableau de bord, et **valider** une préférence utilisateur. C'est la
    brique « raccourcis personnels » du CMS natif (remplacement de Directus).

Couche architecturale :
    Domaine pur. AUCUNE dépendance FastAPI, ORM, HTTP ni I/O → entièrement
    testable sans base de données (cf. tests/test_shortcuts.py). La persistance
    vit dans ``app/domain/repositories/shortcuts.py`` ; la présentation dans
    ``app/web/routes/shortcuts.py``.

Règle de sécurité centrale (mission CMS natif §7) :
    Une préférence utilisateur ne contient JAMAIS d'URL libre. Elle référence
    uniquement une **clé** du registre ci-dessous ; la route réelle, l'icône et
    les rôles autorisés sont définis ici, côté serveur. Tout ce qui vient de
    l'utilisateur (clé, libellé personnalisé, visibilité, ordre) est validé :
    clé inconnue refusée, raccourci hors droits refusé, libellé borné.

Repère « clé technique stable » :
    La clé (``products.list``) et le ``route_name`` ne changent jamais ; seul le
    **libellé affiché** peut être personnalisé. Le texte affiché ne devient
    jamais une donnée technique.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.constants import ADMIN_ROLES, SCAN_ROLES

SUPERADMIN_ONLY: tuple[str, ...] = ("superadmin",)

# Bornes de sécurité (anti-abus / anti-injection).
MAX_SHORTCUTS: int = 24
MAX_LABEL_LENGTH: int = 40


@dataclass(frozen=True)
class ShortcutDef:
    """Définition immuable d'un raccourci autorisé (entrée du registre officiel).

    Attributs :
        key : clé technique stable (jamais affichée comme donnée métier).
        route_name : nom de route FastAPI, résolu via ``url_for`` côté template.
            Garantit qu'aucune URL libre n'est jamais stockée ni rendue.
        default_label : libellé par défaut (français), affiché si l'utilisateur
            n'a pas saisi de libellé personnalisé.
        icon : jeton d'icône issu d'un ensemble fermé (cf. ``ALLOWED_ICONS``),
            défini par le registre et non modifiable par l'utilisateur.
        roles : rôles autorisés à voir/utiliser ce raccourci. DOIT rester
            cohérent avec le contrôle d'accès réel de la route cible.
    """

    key: str
    route_name: str
    default_label: str
    icon: str
    roles: tuple[str, ...]


# Ensemble fermé d'icônes autorisées (le rendu mappe ces jetons vers un style).
ALLOWED_ICONS: frozenset[str] = frozenset(
    {
        "home",
        "box",
        "tag",
        "check",
        "factory",
        "truck",
        "users",
        "settings",
        "sliders",
        "globe",
        "clock",
    }
)


# --- Registre officiel des raccourcis ---
# Les rôles repris ici reflètent le gating réel des routes cibles (vérifié dans
# app/web/routes/*.py au moment de l'écriture). Modifier ce registre est le SEUL
# moyen d'ajouter un raccourci : aucune route arbitraire ne peut être épinglée.
_REGISTRY_LIST: tuple[ShortcutDef, ...] = (
    ShortcutDef("dashboard", "admin", "Tableau de bord", "home", SCAN_ROLES),
    ShortcutDef("products.list", "products", "Produits", "box", SCAN_ROLES),
    ShortcutDef("products.history", "product_history", "Historique produits", "clock", SCAN_ROLES),
    ShortcutDef("products.attributes", "product_attributes", "Attributs produits", "sliders", ADMIN_ROLES),
    ShortcutDef("products.import", "products_import", "Import produits", "box", ADMIN_ROLES),
    ShortcutDef("serials.generate", "serials_generate", "Générer des numéros", "tag", ADMIN_ROLES),
    ShortcutDef("serials.manage", "serials_manage", "Gérer les numéros", "tag", ADMIN_ROLES),
    ShortcutDef("quality.list", "quality", "Contrôle qualité", "check", SCAN_ROLES),
    ShortcutDef("manufacturing.finish", "manufacturing_finish", "Fin de fabrication", "factory", SCAN_ROLES),
    ShortcutDef("manufacturing.sheets", "manufacturing_sheets", "Fiches fin de fabrication", "factory", SCAN_ROLES),
    ShortcutDef("logistique.list", "logistique", "Logistique", "truck", SCAN_ROLES),
    ShortcutDef("users.list", "users", "Utilisateurs", "users", SUPERADMIN_ONLY),
    ShortcutDef("settings.interface", "settings_interface", "Personnalisation interface", "settings", SUPERADMIN_ONLY),
    ShortcutDef("cms.intranet", "cms_intranet", "CMS intranet", "globe", SUPERADMIN_ONLY),
    ShortcutDef("cms.public", "cms_public", "CMS site public", "globe", SUPERADMIN_ONLY),
)

# Index clé -> définition (accès O(1) et garantie d'unicité des clés).
SHORTCUT_REGISTRY: dict[str, ShortcutDef] = {item.key: item for item in _REGISTRY_LIST}

# Raccourcis proposés par défaut à un utilisateur sans préférence (ordre = barre).
# Sous-ensemble volontairement court ; filtré ensuite selon le rôle.
DEFAULT_SHORTCUT_KEYS: tuple[str, ...] = (
    "dashboard",
    "products.list",
    "serials.generate",
    "quality.list",
    "manufacturing.finish",
    "logistique.list",
)


def is_allowed(key: str, role: str) -> bool:
    """Indique si le raccourci ``key`` est autorisé pour le rôle donné.

    Renvoie ``False`` pour toute clé inconnue (hors registre) : c'est le filet
    de sécurité contre une clé forgée côté client.
    """

    definition = SHORTCUT_REGISTRY.get(key)
    return bool(definition and role in definition.roles)


def available_shortcuts(role: str) -> list[ShortcutDef]:
    """Liste des raccourcis du registre réellement autorisés pour ce rôle.

    Sert à peupler le sélecteur « ajouter un raccourci » : l'utilisateur ne peut
    voir/ajouter qu'un raccourci compatible avec ses droits effectifs.
    """

    return [item for item in _REGISTRY_LIST if role in item.roles]


def default_shortcuts(role: str) -> list[dict[str, object]]:
    """Préférence par défaut (liste ordonnée) pour un utilisateur sans réglage.

    Reprend ``DEFAULT_SHORTCUT_KEYS`` filtré par rôle, tous visibles, sans
    libellé personnalisé. Forme identique à une préférence validée.
    """

    return [
        {"key": key, "label": "", "visible": True}
        for key in DEFAULT_SHORTCUT_KEYS
        if is_allowed(key, role)
    ]


def _clean_label(raw: object) -> str:
    """Normalise un libellé personnalisé : chaîne, sans espaces superflus, bornée.

    Ne contient que du texte (le rendu Jinja l'échappe) ; une chaîne vide
    signifie « hériter du libellé par défaut du registre ».
    """

    return str(raw or "").strip()[:MAX_LABEL_LENGTH]


def validate_preferences(raw: object, role: str) -> tuple[list[dict[str, object]], list[str]]:
    """Valide une préférence brute (issue d'un JSON ou d'un formulaire).

    Paramètres :
        raw : liste attendue d'éléments ``{"key", "label", "visible"}``.
        role : rôle de l'utilisateur, pour le filtrage par droits.

    Retour :
        (préférence nettoyée, liste de messages d'erreur). En cas de format
        invalide, retourne la préférence par défaut du rôle.

    Règles appliquées (sécurité mission §7/§9) :
        - clé inconnue OU hors droits du rôle => élément refusé (jamais conservé) ;
        - doublon de clé refusé ;
        - au plus ``MAX_SHORTCUTS`` éléments ;
        - libellé borné à ``MAX_LABEL_LENGTH`` ; vide => libellé par défaut ;
        - aucune URL, aucun HTML : seules clé/libellé/visibilité sont retenus.
    """

    if not isinstance(raw, list):
        return default_shortcuts(role), ["Format de raccourcis invalide."]

    errors: list[str] = []
    cleaned: list[dict[str, object]] = []
    seen: set[str] = set()
    for item in raw[:MAX_SHORTCUTS]:
        if not isinstance(item, dict):
            errors.append("Un raccourci est invalide.")
            continue
        key = str(item.get("key", "")).strip()
        if not is_allowed(key, role):
            errors.append(f"Raccourci refusé : {key or 'vide'}.")
            continue
        if key in seen:
            errors.append(f"Raccourci en doublon refusé : {key}.")
            continue
        seen.add(key)
        cleaned.append(
            {
                "key": key,
                "label": _clean_label(item.get("label")),
                "visible": bool(item.get("visible", True)),
            }
        )
    return cleaned, errors


def resolve_preferences(raw: object, role: str) -> list[dict[str, object]]:
    """Transforme une préférence (brute) en raccourcis prêts à afficher.

    Valide d'abord (cf. ``validate_preferences``), puis enrichit chaque élément
    avec les données du registre (route, icône, libellé effectif). Les éléments
    masqués sont conservés (``visible=False``) pour la page de personnalisation ;
    le tableau de bord, lui, n'affiche que les visibles (cf. ``visible_only``).
    """

    cleaned, _ = validate_preferences(raw, role)
    resolved: list[dict[str, object]] = []
    for item in cleaned:
        definition = SHORTCUT_REGISTRY[str(item["key"])]
        custom_label = str(item["label"])
        resolved.append(
            {
                "key": definition.key,
                "route_name": definition.route_name,
                "label": custom_label or definition.default_label,
                "default_label": definition.default_label,
                "custom_label": custom_label,
                "icon": definition.icon,
                "visible": bool(item["visible"]),
            }
        )
    return resolved


def visible_only(resolved: list[dict[str, object]]) -> list[dict[str, object]]:
    """Ne garde que les raccourcis visibles (pour la barre du tableau de bord)."""

    return [item for item in resolved if item.get("visible")]
