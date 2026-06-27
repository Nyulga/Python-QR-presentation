"""Tests purs — filtrage de widgets par rôle (PageModuleLayoutRepository).

Aucune dépendance base de données : uniquement les classmethods du repo.
"""

from __future__ import annotations

from app.domain.repositories.layout import PageModuleLayoutRepository as Repo


# ---------------------------------------------------------------------------
# allowed_for_role
# ---------------------------------------------------------------------------

def test_allowed_for_role_none_returns_all_modules():
    """role=None = pas de filtrage (rétrocompatibilité)."""
    result = Repo.allowed_for_role("catalog", None)
    assert result == Repo.allowed_for_page("catalog")
    assert "catalog_products" in result


def test_allowed_for_role_admin_sees_catalog():
    result = Repo.allowed_for_role("catalog", "admin")
    assert "catalog_products" in result
    assert "catalog_system_attributes" in result
    assert "catalog_attribute_classes" in result


def test_allowed_for_role_superadmin_sees_catalog():
    result = Repo.allowed_for_role("catalog", "superadmin")
    assert set(result) == set(Repo.allowed_for_page("catalog"))


def test_allowed_for_role_operateur_blocked_from_catalog():
    result = Repo.allowed_for_role("catalog", "operateur")
    assert result == {}


def test_allowed_for_role_operateur_blocked_from_users():
    result = Repo.allowed_for_role("users", "operateur")
    assert result == {}


def test_allowed_for_role_admin_blocked_from_users():
    """users = superadmin uniquement."""
    result = Repo.allowed_for_role("users", "admin")
    assert result == {}


def test_allowed_for_role_superadmin_sees_users():
    result = Repo.allowed_for_role("users", "superadmin")
    assert "users_form" in result
    assert "users_list" in result


def test_allowed_for_role_unrestricted_page_passes_through():
    """Page sans restriction dans MODULE_REQUIRED_ROLES : tous les rôles autorisés."""
    result_op = Repo.allowed_for_role("dashboard", "operateur")
    result_sa = Repo.allowed_for_role("dashboard", "superadmin")
    assert result_op == Repo.allowed_for_page("dashboard")
    assert result_sa == Repo.allowed_for_page("dashboard")


# ---------------------------------------------------------------------------
# default_layout avec rôle
# ---------------------------------------------------------------------------

def test_default_layout_operateur_catalog_is_empty():
    layout = Repo.default_layout("catalog", "operateur")
    assert layout == []


def test_default_layout_admin_catalog_is_complete():
    layout = Repo.default_layout("catalog", "admin")
    ids = {item["id"] for item in layout}
    assert "catalog_products" in ids
    assert "catalog_attribute_classes" in ids


def test_default_layout_role_none_backward_compat():
    assert Repo.default_layout("catalog") == Repo.default_layout("catalog", None)


# ---------------------------------------------------------------------------
# validate_layout — skip silencieux des modules inconnus / inaccessibles
# ---------------------------------------------------------------------------

def test_validate_layout_unknown_module_silently_dropped():
    """Un module inconnu ne génère plus d'erreur et ne remet pas à zéro le layout."""
    raw = [
        {"id": "catalog_products", "x": 0, "y": 0, "w": 5, "h": 6, "visible": True},
        {"id": "module_inexistant", "x": 0, "y": 6, "w": 5, "h": 4, "visible": True},
    ]
    layout, errors = Repo.validate_layout("catalog", raw, role="admin")
    assert errors == []
    ids = {item["id"] for item in layout}
    assert "catalog_products" in ids
    assert "module_inexistant" not in ids


def test_validate_layout_inaccessible_module_silently_dropped():
    """Un module de la page catalog soumis par un opérateur est ignoré sans erreur."""
    raw = [{"id": "catalog_products", "x": 0, "y": 0, "w": 5, "h": 6, "visible": True}]
    layout, errors = Repo.validate_layout("catalog", raw, role="operateur")
    # La page existe mais aucun module n'est accessible pour ce rôle → silence total.
    assert errors == []
    assert layout == []


def test_validate_layout_role_none_permissive():
    """Sans rôle, tous les modules de la page sont autorisés."""
    raw = [{"id": "catalog_products", "x": 0, "y": 0, "w": 5, "h": 6, "visible": True}]
    layout, errors = Repo.validate_layout("catalog", raw, role=None)
    assert errors == []
    ids = {item["id"] for item in layout}
    assert "catalog_products" in ids


def test_validate_layout_format_error_still_fatal():
    """Le seul cas d'erreur restant : raw_layout n'est pas une liste."""
    defaults = Repo.default_layout("catalog", "admin")
    layout, errors = Repo.validate_layout("catalog", "pas_une_liste", role="admin")
    assert errors != []
    assert layout == defaults


def test_validate_layout_duplicate_module_silently_dropped():
    """Un doublon est ignoré sans erreur."""
    raw = [
        {"id": "catalog_products", "x": 0, "y": 0, "w": 5, "h": 6, "visible": True},
        {"id": "catalog_products", "x": 0, "y": 7, "w": 5, "h": 4, "visible": True},
    ]
    layout, errors = Repo.validate_layout("catalog", raw, role="admin")
    assert errors == []
    ids = [item["id"] for item in layout]
    assert ids.count("catalog_products") == 1
