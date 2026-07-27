"""Tests purs — filtrage de widgets par PERMISSION (PageModuleLayoutRepository).

Aucune dépendance base de données : uniquement les classmethods du repo.

Depuis 1.42.0 la carte de visibilité ne liste plus des NOMS DE RÔLE
(``MODULE_REQUIRED_ROLES`` construit sur ``ADMIN_ROLES``) mais des PERMISSIONS
(``MODULE_REQUIRED_PERMISSIONS``) : un rôle sur mesure correctement habilité voit
enfin ses widgets. Les jeux de permissions ci-dessous sont ceux des 3 rôles
système (``SYSTEM_ROLE_DEFAULT_PERMISSIONS``), afin que ces tests prouvent aussi
la NON-RÉGRESSION du verdict d'origine, et non seulement le nouveau câblage.
"""

from __future__ import annotations

from app.domain.permissions import ALL_PERMISSIONS, SYSTEM_ROLE_DEFAULT_PERMISSIONS
from app.domain.repositories.layout import PageModuleLayoutRepository as Repo

# Permissions effectives des 3 rôles système (le superadmin détient tout par code,
# le résolveur le court-circuite — ici on lui donne donc ALL_PERMISSIONS).
SUPERADMIN = ALL_PERMISSIONS
ADMIN = SYSTEM_ROLE_DEFAULT_PERMISSIONS["admin"]
OPERATEUR = SYSTEM_ROLE_DEFAULT_PERMISSIONS["operateur"]


# ---------------------------------------------------------------------------
# allowed_for_permissions
# ---------------------------------------------------------------------------

def test_allowed_for_permissions_none_returns_all_modules():
    """permissions=None = pas de filtrage (appel interne sans contexte)."""
    result = Repo.allowed_for_permissions("catalog", None)
    assert result == Repo.allowed_for_page("catalog")
    assert "catalog_products" in result


def test_allowed_for_permissions_empty_set_filters_everything():
    """Le piège à ne pas confondre : ensemble VIDE ≠ None — il filtre bien tout."""
    assert Repo.allowed_for_permissions("catalog", frozenset()) == {}


def test_allowed_for_permissions_admin_sees_catalog():
    result = Repo.allowed_for_permissions("catalog", ADMIN)
    assert "catalog_products" in result
    assert "catalog_system_attributes" in result
    assert "catalog_attribute_classes" in result


def test_allowed_for_permissions_superadmin_sees_catalog():
    result = Repo.allowed_for_permissions("catalog", SUPERADMIN)
    assert set(result) == set(Repo.allowed_for_page("catalog"))


def test_allowed_for_permissions_operateur_blocked_from_catalog():
    assert Repo.allowed_for_permissions("catalog", OPERATEUR) == {}


def test_allowed_for_permissions_operateur_blocked_from_users():
    assert Repo.allowed_for_permissions("users", OPERATEUR) == {}


def test_allowed_for_permissions_admin_blocked_from_users():
    """``utilisateurs.gerer`` n'est semée à aucun rôle : superadmin uniquement.

    Non-régression exacte de l'ancien tuple ``("superadmin",)``.
    """
    assert Repo.allowed_for_permissions("users", ADMIN) == {}


def test_allowed_for_permissions_superadmin_sees_users():
    result = Repo.allowed_for_permissions("users", SUPERADMIN)
    assert "users_form" in result
    assert "users_list" in result


def test_allowed_for_permissions_unrestricted_page_passes_through():
    """Page hors MODULE_REQUIRED_PERMISSIONS : accessible à tout le monde."""
    result_op = Repo.allowed_for_permissions("dashboard", OPERATEUR)
    result_sa = Repo.allowed_for_permissions("dashboard", SUPERADMIN)
    assert result_op == Repo.allowed_for_page("dashboard")
    assert result_sa == Repo.allowed_for_page("dashboard")


# ---------------------------------------------------------------------------
# Rôle SUR MESURE : le défaut que ce lot corrige
# ---------------------------------------------------------------------------

def test_custom_role_with_only_the_right_permission_sees_the_widget():
    """Le cœur du lot : avant, un rôle sur mesure ne voyait AUCUN widget restreint,
    quelles que soient ses cases cochées — la carte comparait le nom du rôle."""
    permissions = frozenset({"scan.utiliser", "produits.creer"})
    result = Repo.allowed_for_permissions("catalog", permissions)
    assert "catalog_products" in result
    # ...mais pas les widgets d'attributs, qui relèvent de ``produits.modifier``.
    assert "catalog_system_attributes" not in result
    assert "catalog_attribute_classes" not in result


def test_custom_role_with_corbeille_sees_serial_manage_widgets():
    """Corbeille (1.42.0) : les widgets de ``/serials/manage`` suivent
    ``produits.corbeille``, plus ``series.generer`` via ``ADMIN_ROLES``."""
    result = Repo.allowed_for_permissions("serial_manage", frozenset({"produits.corbeille"}))
    assert set(result) == set(Repo.allowed_for_page("serial_manage"))


def test_serial_manage_widgets_hidden_without_corbeille_permission():
    """``series.generer`` seule ne donne plus accès aux widgets de la corbeille."""
    assert Repo.allowed_for_permissions("serial_manage", frozenset({"series.generer"})) == {}


def test_serial_generate_widgets_follow_series_generer():
    result = Repo.allowed_for_permissions("serial_generate", frozenset({"series.generer"}))
    assert set(result) == set(Repo.allowed_for_page("serial_generate"))


# ---------------------------------------------------------------------------
# default_layout avec permissions
# ---------------------------------------------------------------------------

def test_default_layout_operateur_catalog_is_empty():
    assert Repo.default_layout("catalog", OPERATEUR) == []


def test_default_layout_admin_catalog_is_complete():
    layout = Repo.default_layout("catalog", ADMIN)
    ids = {item["id"] for item in layout}
    assert "catalog_products" in ids
    assert "catalog_attribute_classes" in ids


def test_default_layout_permissions_none_backward_compat():
    assert Repo.default_layout("catalog") == Repo.default_layout("catalog", None)


# ---------------------------------------------------------------------------
# validate_layout — skip silencieux des modules inconnus / non permis
# ---------------------------------------------------------------------------

def test_validate_layout_unknown_module_silently_dropped():
    """Un module inconnu ne génère plus d'erreur et ne remet pas à zéro le layout."""
    raw = [
        {"id": "catalog_products", "x": 0, "y": 0, "w": 5, "h": 6, "visible": True},
        {"id": "module_inexistant", "x": 0, "y": 6, "w": 5, "h": 4, "visible": True},
    ]
    layout, errors = Repo.validate_layout("catalog", raw, permissions=ADMIN)
    assert errors == []
    ids = {item["id"] for item in layout}
    assert "catalog_products" in ids
    assert "module_inexistant" not in ids


def test_validate_layout_unpermitted_module_silently_dropped():
    """Un module de la page catalog soumis par un opérateur est ignoré sans erreur."""
    raw = [{"id": "catalog_products", "x": 0, "y": 0, "w": 5, "h": 6, "visible": True}]
    layout, errors = Repo.validate_layout("catalog", raw, permissions=OPERATEUR)
    # La page existe mais aucun module n'est permis → silence total.
    assert errors == []
    assert layout == []


def test_validate_layout_permissions_none_permissive():
    """Sans permissions fournies, tous les modules de la page sont autorisés."""
    raw = [{"id": "catalog_products", "x": 0, "y": 0, "w": 5, "h": 6, "visible": True}]
    layout, errors = Repo.validate_layout("catalog", raw, permissions=None)
    assert errors == []
    ids = {item["id"] for item in layout}
    assert "catalog_products" in ids


def test_validate_layout_format_error_still_fatal():
    """Le seul cas d'erreur restant : raw_layout n'est pas une liste."""
    defaults = Repo.default_layout("catalog", ADMIN)
    layout, errors = Repo.validate_layout("catalog", "pas_une_liste", permissions=ADMIN)
    assert errors != []
    assert layout == defaults


def test_validate_layout_duplicate_module_silently_dropped():
    """Un doublon est ignoré sans erreur."""
    raw = [
        {"id": "catalog_products", "x": 0, "y": 0, "w": 5, "h": 6, "visible": True},
        {"id": "catalog_products", "x": 0, "y": 7, "w": 5, "h": 4, "visible": True},
    ]
    layout, errors = Repo.validate_layout("catalog", raw, permissions=ADMIN)
    assert errors == []
    ids = [item["id"] for item in layout]
    assert ids.count("catalog_products") == 1


# ---------------------------------------------------------------------------
# Garde-fou : la carte ne référence que des permissions du registre
# ---------------------------------------------------------------------------

def test_module_required_permissions_are_all_declared():
    """Une faute de frappe rendrait le widget invisible pour tout le monde SAUF le
    superadmin (le résolveur refuse une clé inconnue) — défaut silencieux."""
    for page, modules in Repo.MODULE_REQUIRED_PERMISSIONS.items():
        for module_id, permission in modules.items():
            assert permission in ALL_PERMISSIONS, (
                f"{page}.{module_id} exige la permission inconnue {permission!r}."
            )
