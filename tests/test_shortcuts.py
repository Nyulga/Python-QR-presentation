"""Tests du registre de raccourcis personnels (domaine pur, sans DB).

Couvre la sécurité (clé inconnue, URL libre, hors-droits), le filtrage par
rôle, la validation (doublons, bornes, libellé) et la résolution pour affichage.
Aucune base de données n'est requise : tout le cœur métier est pur.
"""

from __future__ import annotations

from app.domain import shortcuts as s


# --------------------------------------------------------------------------- #
# Intégrité du registre                                                       #
# --------------------------------------------------------------------------- #
def test_registry_keys_are_unique_and_indexed():
    assert len(s.SHORTCUT_REGISTRY) == len(s._REGISTRY_LIST)
    for key, definition in s.SHORTCUT_REGISTRY.items():
        assert definition.key == key


def test_registry_icons_are_in_allowed_set():
    for definition in s._REGISTRY_LIST:
        assert definition.icon in s.ALLOWED_ICONS


def test_registry_roles_are_known():
    known = {"superadmin", "admin", "operateur"}
    for definition in s._REGISTRY_LIST:
        assert definition.roles, f"{definition.key} sans rôle"
        assert set(definition.roles) <= known


def test_default_keys_exist_in_registry():
    for key in s.DEFAULT_SHORTCUT_KEYS:
        assert key in s.SHORTCUT_REGISTRY


# --------------------------------------------------------------------------- #
# Permissions / filtrage par rôle                                             #
# --------------------------------------------------------------------------- #
def test_is_allowed_rejects_unknown_key():
    assert s.is_allowed("does.not.exist", "superadmin") is False


def test_is_allowed_enforces_role():
    # users.list est réservé au superadmin.
    assert s.is_allowed("users.list", "superadmin") is True
    assert s.is_allowed("users.list", "operateur") is False


def test_available_shortcuts_filtered_by_role():
    operateur = {d.key for d in s.available_shortcuts("operateur")}
    superadmin = {d.key for d in s.available_shortcuts("superadmin")}
    # L'opérateur n'a pas accès aux écrans superadmin.
    assert "users.list" not in operateur
    assert "settings.interface" not in operateur
    # Le superadmin voit au moins tout ce que voit l'opérateur.
    assert operateur <= superadmin


def test_default_shortcuts_respect_role():
    keys = {item["key"] for item in s.default_shortcuts("operateur")}
    # serials.generate est ADMIN_ROLES => exclu pour l'opérateur.
    assert "serials.generate" not in keys
    assert "dashboard" in keys


# --------------------------------------------------------------------------- #
# Validation                                                                  #
# --------------------------------------------------------------------------- #
def test_validate_rejects_non_list():
    cleaned, errors = s.validate_preferences("pas une liste", "superadmin")
    assert errors
    assert cleaned == s.default_shortcuts("superadmin")


def test_validate_rejects_unknown_and_out_of_role_keys():
    raw = [
        {"key": "products.list", "visible": True},
        {"key": "inconnu", "visible": True},
        {"key": "users.list", "visible": True},  # interdit à l'opérateur
    ]
    cleaned, errors = s.validate_preferences(raw, "operateur")
    keys = [item["key"] for item in cleaned]
    assert keys == ["products.list"]
    assert len(errors) == 2


def test_validate_rejects_duplicates():
    raw = [{"key": "products.list"}, {"key": "products.list"}]
    cleaned, errors = s.validate_preferences(raw, "admin")
    assert [item["key"] for item in cleaned] == ["products.list"]
    assert any("doublon" in e for e in errors)


def test_validate_caps_count():
    raw = [{"key": "products.list"}] * (s.MAX_SHORTCUTS + 10)
    cleaned, _ = s.validate_preferences(raw, "admin")
    # Doublons retirés, mais surtout jamais plus que la borne d'éléments traités.
    assert len(cleaned) <= s.MAX_SHORTCUTS


def test_validate_bounds_label_length():
    raw = [{"key": "products.list", "label": "x" * 200}]
    cleaned, _ = s.validate_preferences(raw, "admin")
    assert len(cleaned[0]["label"]) == s.MAX_LABEL_LENGTH


def test_validate_never_keeps_free_url_or_html():
    # Même si le client injecte des champs parasites (url/html/route), ils sont
    # ignorés : seuls key/label/visible sont retenus.
    raw = [
        {
            "key": "products.list",
            "label": "<script>alert(1)</script>",
            "visible": True,
            "url": "https://evil.example",
            "route": "/admin/users",
            "html": "<b>x</b>",
        }
    ]
    cleaned, _ = s.validate_preferences(raw, "admin")
    item = cleaned[0]
    assert set(item.keys()) == {"key", "label", "visible"}
    assert "url" not in item and "route" not in item
    # Le libellé reste une donnée texte (échappée au rendu Jinja) ; aucune URL.


# --------------------------------------------------------------------------- #
# Résolution pour affichage                                                   #
# --------------------------------------------------------------------------- #
def test_resolve_uses_registry_route_and_default_label():
    raw = [{"key": "products.list", "label": "", "visible": True}]
    resolved = s.resolve_preferences(raw, "admin")
    item = resolved[0]
    assert item["route_name"] == "products"
    assert item["label"] == "Produits"  # défaut du registre
    assert item["icon"] in s.ALLOWED_ICONS


def test_resolve_prefers_custom_label():
    raw = [{"key": "products.list", "label": "Mon stock atelier", "visible": True}]
    resolved = s.resolve_preferences(raw, "admin")
    assert resolved[0]["label"] == "Mon stock atelier"
    assert resolved[0]["default_label"] == "Produits"


def test_visible_only_filters_hidden():
    raw = [
        {"key": "products.list", "visible": True},
        {"key": "quality.list", "visible": False},
    ]
    resolved = s.resolve_preferences(raw, "admin")
    visible = s.visible_only(resolved)
    assert [item["key"] for item in visible] == ["products.list"]


def test_resolve_drops_shortcut_that_became_inaccessible():
    # Un raccourci enregistré jadis, mais désormais hors droits du rôle, est
    # retiré automatiquement (mission §9 : retrait d'un raccourci inaccessible).
    raw = [{"key": "users.list", "visible": True}]
    resolved = s.resolve_preferences(raw, "operateur")
    assert resolved == []
