"""Cutover anti-énumération du site public (LOT 4).

Vérifie le contrat du mini-site public ``app.public_main`` après bascule :
- la résolution d'une fiche PRODUIT par numéro de série est FERMÉE (410 Gone) ;
- la résolution d'un BUNDLE par numéro BDL est FERMÉE aussi (410 Gone) ;
- les nouvelles routes à jeton ``/p/{token}`` et ``/b/{token}`` valident le
  format puis lisent le miroir (404 si format invalide ou jeton introuvable) ;
- sur la fiche bundle, un produit membre sans jeton public (jamais backfillé)
  s'affiche en texte simple plutôt que de pointer vers l'ancien lien mort
  ``/product?sn=``.

Aucune base miroir n'est configurée dans l'environnement de test : la plupart
des chemins testés ici ne dépendent donc pas d'une fiche réellement présente.
Les tests de rendu du bundle (liens des membres) contournent le miroir via un
``monkeypatch`` de ``read_public_bundle_by_token`` — un jeu de données minimal
suffit à exercer le gabarit sans dépendre d'une base réelle.
"""

from __future__ import annotations

import importlib

import pytest


@pytest.fixture()
def public_client(test_env):
    from starlette.testclient import TestClient

    public_main = importlib.import_module("app.public_main")
    with TestClient(public_main.app) as client:
        yield client


def test_product_lookup_by_serial_is_gone(public_client):
    resp = public_client.get("/product", params={"sn": "AA0001"}, follow_redirects=False)
    assert resp.status_code == 410


def test_root_serial_lookup_is_gone(public_client):
    resp = public_client.get("/", params={"sn": "AA0001"}, follow_redirects=False)
    assert resp.status_code == 410


def test_lookup_serial_is_gone(public_client):
    resp = public_client.get("/lookup", params={"sn": "AA0001"}, follow_redirects=False)
    assert resp.status_code == 410


def test_bundle_serial_lookup_is_gone(public_client):
    # LOT 4b : la résolution bundle par numéro BDL est fermée elle aussi (410).
    resp = public_client.get("/bundle", params={"sn": "BDL000002"}, follow_redirects=False)
    assert resp.status_code == 410


def test_root_bundle_serial_is_gone(public_client):
    # LOT 4b : plus de redirection BDL → /bundle ; le cutover est complet (410).
    resp = public_client.get("/", params={"sn": "BDL000002"}, follow_redirects=False)
    assert resp.status_code == 410


def test_product_token_route_rejects_invalid_format(public_client):
    # Jeton trop court / malformé : rejeté AVANT toute requête (404).
    resp = public_client.get("/p/zzz", follow_redirects=False)
    assert resp.status_code == 404


def test_product_token_route_unknown_token_not_found(public_client):
    # Format valide mais miroir non configuré → fiche introuvable (404), jamais
    # une fuite ni une erreur 500.
    resp = public_client.get("/p/Xk7Qm2Lp9Rt4", follow_redirects=False)
    assert resp.status_code == 404


def test_bundle_token_route_rejects_invalid_format(public_client):
    resp = public_client.get("/b/zzz", follow_redirects=False)
    assert resp.status_code == 404


def test_bundle_token_route_unknown_token_not_found(public_client):
    resp = public_client.get("/b/Xk7Qm2Lp9Rt4", follow_redirects=False)
    assert resp.status_code == 404


def _fake_bundle(item_public_token: str) -> dict:
    return {
        "serial": "BDL000001",
        "label": "CMD-1",
        "items": [{"product_serial": "AA0001", "public_token": item_public_token}],
        "family_ids": [],
        "visible_fields": [{"key": "product_serial", "label": "Numero de serie"}],
        "synced_at": None,
    }


def test_bundle_member_link_uses_public_token_when_available(public_client, monkeypatch):
    """Le numero de serie d'un membre reste cliquable, mais route desormais vers
    /p/{public_token} (jamais l'ancien /product?sn=, ferme en 410 depuis LOT 4)."""
    import app.public_main as public_main

    monkeypatch.setattr(
        public_main, "read_public_bundle_by_token", lambda token: _fake_bundle("Xk7Qm2Lp9Rt4")
    )

    resp = public_client.get("/b/Zx9Qm2Lp9Rt4Zz", follow_redirects=False)

    assert resp.status_code == 200
    assert 'href="/p/Xk7Qm2Lp9Rt4"' in resp.text
    assert "/product?sn=" not in resp.text


def test_bundle_member_link_falls_back_to_plain_text_without_token(public_client, monkeypatch):
    """Membre herite non backfille (pas de jeton) : numero affiche en texte simple,
    jamais un lien mort vers l'ancien /product?sn=."""
    import app.public_main as public_main

    monkeypatch.setattr(
        public_main, "read_public_bundle_by_token", lambda token: _fake_bundle("")
    )

    resp = public_client.get("/b/Zx9Qm2Lp9Rt4Zz", follow_redirects=False)

    assert resp.status_code == 200
    assert "AA0001" in resp.text
    assert 'href="/p/' not in resp.text
    assert "/product?sn=" not in resp.text
