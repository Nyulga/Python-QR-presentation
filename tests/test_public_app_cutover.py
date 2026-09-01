"""Contrat du site public ``app.public_main`` après la refonte v1.31.0.

Vérifie :
- les anciennes URL ``?sn=`` (fermées en 410 par le LOT 4) ne renvoient PLUS
  410 : sans miroir configuré la série ne résout pas → **404 générique** (le
  chemin 303 → ``/p/{token}`` est couvert, miroir monkeypatché, dans
  ``test_public_serial_lookup``) ;
- les routes à jeton ``/p/{token}`` et ``/b/{token}`` valident le format puis
  lisent le miroir (404 si format invalide ou jeton introuvable) — INCHANGÉES ;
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

from app.core.rate_limit import RateLimiter


@pytest.fixture()
def public_client(test_env, monkeypatch):
    from starlette.testclient import TestClient

    public_main = importlib.import_module("app.public_main")
    # Limiteur global de module remis à neuf (permissif) pour isoler ce fichier.
    monkeypatch.setattr(public_main, "serial_lookup_limiter", RateLimiter(10_000, 60))
    with TestClient(public_main.app) as client:
        yield client


def test_product_lookup_by_serial_no_longer_410(public_client):
    # Miroir non configuré → série non résolue → 404 générique (plus de 410).
    resp = public_client.get("/product", params={"sn": "AA0001"}, follow_redirects=False)
    assert resp.status_code == 404


def test_root_serial_lookup_no_longer_410(public_client):
    resp = public_client.get("/", params={"sn": "AA0001"}, follow_redirects=False)
    assert resp.status_code == 404


def test_lookup_serial_no_longer_410(public_client):
    resp = public_client.get("/lookup", params={"sn": "AA0001"}, follow_redirects=False)
    assert resp.status_code == 404


def test_legacy_sn_routes_share_one_generic_body(public_client):
    # Même corps 404 quel que soit le motif/chemin (anti-distinction).
    bodies = set()
    for path in ("/product", "/lookup", "/bundle"):
        resp = public_client.get(path, params={"sn": "AA0001"}, follow_redirects=False)
        assert resp.status_code == 404, path
        bodies.add(resp.text)
    assert len(bodies) == 1


def test_bundle_serial_lookup_no_longer_410(public_client):
    # Un numéro BDL n'est pas une série produit → 404 générique (hors scope refonte).
    resp = public_client.get("/bundle", params={"sn": "BDL000002"}, follow_redirects=False)
    assert resp.status_code == 404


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


def test_bundle_item_incomplet_affiche_un_tiret_sans_erreur(public_client, monkeypatch):
    """Lot P3 : une colonne publiée par une référence mais pas par une autre est
    ABSENTE de l'item du second membre — la cellule s'affiche « - » (aucune
    erreur 500, aucune valeur inventée, jamais de lien vide vers /p/)."""
    import app.public_main as public_main

    bundle = {
        "serial": "BDL000001",
        "label": "",
        "items": [
            {"product_serial": "AA0001", "statut": "Expédié", "public_token": "Xk7Qm2Lp9Rt4"},
            # Sa référence ne publie NI la série NI le statut : clés absentes.
            {"product_serial": "", "public_token": "Yk7Qm2Lp9Rt4"},
        ],
        "family_ids": [],
        "visible_fields": [
            {"key": "product_serial", "label": "Numero de serie"},
            {"key": "statut", "label": "Statut"},
        ],
        "synced_at": None,
    }
    monkeypatch.setattr(public_main, "read_public_bundle_by_token", lambda token: bundle)

    resp = public_client.get("/b/Zx9Qm2Lp9Rt4Zz", follow_redirects=False)

    assert resp.status_code == 200
    assert "AA0001" in resp.text
    assert 'href="/p/Xk7Qm2Lp9Rt4"' in resp.text
    # Le membre sans série publiée : « - » en cellule, pas un lien vide.
    assert 'href="/p/Yk7Qm2Lp9Rt4"' not in resp.text
    import re

    cells = [
        re.sub(r"\s+", " ", cell).strip()
        for cell in re.findall(r"<td>(.*?)</td>", resp.text, flags=re.S)
    ]
    # Deux cellules « - » : la série ET le statut du membre incomplet.
    assert cells.count("-") == 2, cells
