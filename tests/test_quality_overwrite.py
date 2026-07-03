"""Tests unitaires purs de ``quality_overwrite_reason`` (v2.27.0).

Règle métier : dire si un rescan production écraserait des données déjà saisies
(contrôle qualité enregistré ou statut avancé), pour que l'APK avertisse sans
bloquer. Aucune dépendance base : fonction pure du domaine.
"""

from __future__ import annotations

from app.domain.quality_details import quality_overwrite_reason


def test_no_reason_when_pristine():
    assert quality_overwrite_reason("Contrôle qualité en cours", None) == ""
    assert quality_overwrite_reason("", {}) == ""


def test_reason_when_quality_ok_recorded():
    assert quality_overwrite_reason("Contrôle qualité en cours", {"resultat": "ok"})


def test_reason_when_quality_ko_recorded():
    assert quality_overwrite_reason("Contrôle qualité en cours", {"resultat": "ko"})


def test_no_reason_when_quality_pending():
    assert quality_overwrite_reason("Contrôle qualité en cours", {"resultat": "en_attente"}) == ""


def test_reason_when_status_advanced():
    for statut in ("Fiche de fin de fab", "Produit fabriqué", "Expédié", "Non conforme"):
        assert quality_overwrite_reason(statut, None), statut


def test_reason_when_location_stock_or_client():
    assert quality_overwrite_reason("Contrôle qualité en cours", None, "Stock")
    assert quality_overwrite_reason("Contrôle qualité en cours", None, "Client")
