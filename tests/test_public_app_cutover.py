"""Cutover anti-énumération du site public (LOT 4).

Vérifie le contrat du mini-site public ``app.public_main`` après bascule :
- la résolution d'une fiche PRODUIT par numéro de série est FERMÉE (410 Gone) ;
- la nouvelle route à jeton ``/p/{token}`` valide le format puis lit le miroir
  (404 si format invalide ou jeton introuvable) ;
- les bundles restent résolus par numéro (tokenisation bundle = lot suivant).

Aucune base miroir n'est configurée dans l'environnement de test : les chemins
testés ici ne dépendent donc pas d'une fiche réellement présente.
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
