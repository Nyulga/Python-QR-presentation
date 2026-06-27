"""Tests de la résolution en cascade des libellés (domaine pur, sans DB).

Couvre la priorité défaut < global < rôle < utilisateur, le nettoyage des
surcouches (clé inconnue, valeur vide/bornée) et le retour à la valeur héritée.
"""

from __future__ import annotations

from app.domain import ui_texts as t

# Base de référence minimale (= défaut + global déjà fusionnés).
BASE = {"nav.products": "Produits", "nav.home": "Accueil", "nav.quality": "Qualité"}
ALLOWED = set(BASE)


# --------------------------------------------------------------------------- #
# clean_overlay                                                               #
# --------------------------------------------------------------------------- #
def test_clean_overlay_keeps_only_known_keys():
    raw = {"nav.products": "Stock", "inconnue": "x", "nav.home": "Atelier"}
    cleaned = t.clean_overlay(raw, ALLOWED)
    assert cleaned == {"nav.products": "Stock", "nav.home": "Atelier"}


def test_clean_overlay_drops_empty_values():
    cleaned = t.clean_overlay({"nav.products": "   ", "nav.home": "X"}, ALLOWED)
    assert cleaned == {"nav.home": "X"}


def test_clean_overlay_bounds_length():
    cleaned = t.clean_overlay({"nav.products": "y" * 500}, ALLOWED)
    assert len(cleaned["nav.products"]) == t.MAX_UI_TEXT_LENGTH


def test_clean_overlay_handles_non_mapping():
    assert t.clean_overlay("pas un dict", ALLOWED) == {}
    assert t.clean_overlay(None, ALLOWED) == {}


# --------------------------------------------------------------------------- #
# resolve (cascade)                                                           #
# --------------------------------------------------------------------------- #
def test_resolve_without_overlays_returns_base_copy():
    out = t.resolve(BASE)
    assert out == BASE
    out["nav.home"] = "modifié"
    assert BASE["nav.home"] == "Accueil"  # pas de mutation de la base


def test_resolve_user_overrides_role_overrides_global():
    role = {"nav.products": "Stock et expéditions", "nav.quality": "QC"}
    user = {"nav.products": "Mon stock atelier"}
    out = t.resolve(BASE, role, user)
    # utilisateur prime sur rôle
    assert out["nav.products"] == "Mon stock atelier"
    # rôle prime sur global là où l'utilisateur n'a rien mis
    assert out["nav.quality"] == "QC"
    # valeur héritée du global là où ni rôle ni user
    assert out["nav.home"] == "Accueil"


def test_resolve_never_adds_unknown_key():
    # Même si une surcouche contenait une clé hors base (ne devrait pas après
    # clean_overlay), resolve ne l'introduit jamais.
    out = t.resolve(BASE, {"nav.products": "X", "intrus": "Y"})
    assert "intrus" not in out


def test_resolve_inherited_value_when_overlay_absent():
    # L'utilisateur retire sa personnalisation (surcouche vide) => valeur héritée.
    out = t.resolve(BASE, {"nav.products": "Rôle"}, {})
    assert out["nav.products"] == "Rôle"
