"""Tests de ProductSaveService.resolve_stock_transition (audit A09).

Caractérise la validation de passage en stock désormais partagée entre la route
web (/admin/save) et la route mobile (/api/mobile/product/save). Chaque branche
est verrouillée pour garantir que la mutualisation préserve le comportement.

SQLite suffit : la méthode ne fait que des lectures QC (find_by_serial) et
délègue la décision "prêt pour le stock" à QualityControlRuleRepository, ici
neutralisé par monkeypatch pour isoler l'orchestration.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.domain.constants import FINISHED_MANUFACTURING_STATUS, STOCK_STATUS
from app.domain.product_save import ProductSaveService, ProductStockTransitionError
from app.domain.repositories import QualityControlRuleRepository


@pytest.fixture()
def service(db_session):
    return ProductSaveService(db_session)


def _old(**kwargs):
    base = {
        "sous_ensemble_id": 1,
        "product_family_id": 1,
        "statut": FINISHED_MANUFACTURING_STATUS,
        "date_fab": "2026-06-01",
        "ordre_fabrication": "OF-1",
    }
    base.update(kwargs)
    return SimpleNamespace(**base)


def _ready(monkeypatch, value: bool):
    monkeypatch.setattr(
        QualityControlRuleRepository,
        "product_ready_for_stock_ids",
        lambda self, *a, **k: value,
    )


def _call(service, **overrides):
    params = {
        "serial": "AA0001",
        "product_name": "Caisson Muza",
        "status_value": "Controle qualite",
        "emplacement_input": "",
        "product_category_id": 1,
        "product_family_id": 1,
        "date_fab_value": "",
        "ordre_fabrication_value": "",
        "old": _old(),
    }
    params.update(overrides)
    return service.resolve_stock_transition(**params)


def test_no_stock_intent_returns_status_unchanged(service):
    # Ni statut Stock ni emplacement Stock : aucune validation, statut inchangé.
    result = _call(service, status_value="Controle qualite", emplacement_input="")
    assert result == "Controle qualite"


def test_stock_refused_when_quality_not_ready(service, monkeypatch):
    _ready(monkeypatch, False)
    with pytest.raises(ProductStockTransitionError) as exc:
        _call(service, status_value=STOCK_STATUS)
    assert "controles qualite" in exc.value.message.lower()


def test_stock_refused_when_finish_sheet_missing(service, monkeypatch):
    _ready(monkeypatch, True)
    with pytest.raises(ProductStockTransitionError) as exc:
        _call(service, status_value=STOCK_STATUS, old=_old(statut="Controle qualite"))
    assert "fin de fabrication" in exc.value.message.lower()


def test_stock_refused_when_date_or_order_missing(service, monkeypatch):
    _ready(monkeypatch, True)
    with pytest.raises(ProductStockTransitionError) as exc:
        _call(
            service,
            status_value=STOCK_STATUS,
            old=_old(date_fab="", ordre_fabrication=""),
            date_fab_value="",
            ordre_fabrication_value="",
        )
    assert "date de fabrication" in exc.value.message.lower()


def test_stock_status_downgraded_to_finished_when_valid(service, monkeypatch):
    _ready(monkeypatch, True)
    # old déjà Fin de fabrication + date/ordre présents → autorisé, statut ramené.
    result = _call(service, status_value=STOCK_STATUS, old=_old())
    assert result == FINISHED_MANUFACTURING_STATUS


def test_emplacement_stock_triggers_validation_but_keeps_status(service, monkeypatch):
    _ready(monkeypatch, True)
    # wants_stock via emplacement, mais le statut n'est pas Stock : il est conservé.
    result = _call(
        service,
        status_value=FINISHED_MANUFACTURING_STATUS,
        emplacement_input=STOCK_STATUS,
        old=_old(),
    )
    assert result == FINISHED_MANUFACTURING_STATUS
