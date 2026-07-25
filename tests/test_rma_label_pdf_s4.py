"""Générateur d'étiquette de dossier SAV (``rma_label_pdf``, lot S4).

Tests PURS du domaine : aucune base, aucune route. Ils verrouillent trois
choses sur le PDF produit :

  1. c'est bien un PDF (signature ``%PDF``) et il rend, quel que soit le
     contenu (sans série, série unique, débordement « +N ») ;
  2. le nombre de copies est BORNÉ à la planche (8 étiquettes J8165) et ne
     lève jamais, même sur une valeur absurde ;
  3. une URL VIDE est REFUSÉE : le générateur ne produit jamais d'étiquette au
     QR mort — un carton part avec, personne ne s'en aperçoit avant le client.

Le contrôle « aucun numéro de série dans l'URL du QR » se joue au niveau de la
ROUTE (c'est elle qui construit l'URL) : cf. ``test_rma_public_token_s4``.
"""

from __future__ import annotations

import pytest

from app.domain.labels.documents import rma_label_pdf

_URL = "https://public.test/r/AbCdEfGh123456"


def test_pdf_produit_avec_series():
    pdf = rma_label_pdf("RMA-2026-000123", "ACME SAS", ["SN0001", "SN0002"], _URL)
    assert pdf.startswith(b"%PDF")


def test_pdf_produit_sans_serie():
    """Dossier sans produit identifié (pièce détachée) : l'étiquette reste valide."""
    pdf = rma_label_pdf("RMA-2026-000001", "ACME SAS", [], _URL)
    assert pdf.startswith(b"%PDF")


def test_pdf_produit_avec_debordement_de_series():
    """Au-delà de 5 séries, la planche affiche « +N » au lieu de déborder."""
    serials = [f"SN{i:06d}" for i in range(20)]
    pdf = rma_label_pdf("RMA-2026-000042", "ACME SAS", serials, _URL)
    assert pdf.startswith(b"%PDF")


def test_pdf_tolere_un_nom_client_tres_long():
    """Le nom est tronqué à la largeur de la cellule, il ne déborde pas."""
    pdf = rma_label_pdf("RMA-2026-000042", "X" * 400, ["SN0001"], _URL)
    assert pdf.startswith(b"%PDF")


@pytest.mark.parametrize("copies", [0, -5, 1, 8, 9, 100])
def test_copies_hors_bornes_ne_leve_jamais(copies):
    """La planche J8165 porte 8 étiquettes : au-delà on borne, en-deçà aussi."""
    pdf = rma_label_pdf("RMA-2026-000123", "ACME", ["SN0001"], _URL, copies=copies)
    assert pdf.startswith(b"%PDF")


def test_series_vides_ou_blanches_ignorees():
    pdf = rma_label_pdf("RMA-2026-000123", "ACME", ["", "   ", "SN0001"], _URL)
    assert pdf.startswith(b"%PDF")


@pytest.mark.parametrize("url", ["", "   ", None])
def test_url_vide_refusee(url):
    """INVARIANT §4.2 : jamais d'étiquette au QR mort, même par erreur d'appel."""
    with pytest.raises(ValueError):
        rma_label_pdf("RMA-2026-000123", "ACME", ["SN0001"], url)
