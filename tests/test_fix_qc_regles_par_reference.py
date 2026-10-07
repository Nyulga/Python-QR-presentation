"""Correctif « règles QC par référence ignorées / mélangées » (3 bugs).

Le résolveur unitaire (``active_for_product_ids``) était correct : famille +
sous-ensemble + règles PROPRES de la référence. Trois points de consommation
cassaient la portée référence :

- **Bug A** — files QC : ``active_by_product_ids`` calcule les règles PAR
  produit mais les rangeait sous des clés PARTAGÉES (sous-ensemble / nom de
  produit) — le dernier produit écrasait les autres. Deux produits du même
  sous-ensemble avec des références différentes recevaient la checklist d'UNE
  seule référence (file web ``/quality``, ``/api/mobile/quality``, payloads
  mobiles). Correctif : clé par numéro de SÉRIE en PLUS des clés historiques
  (contrat JSON conservé — l'APK lit ``qualityRulesByProduct[produit]`` en
  fallback), et les plans serveur lisent la clé série d'abord.
- **Bug B** — ``/api/mobile/scan/check`` appelait ``active_for_product_ids``
  SANS ``reference_id`` : contrôles propres à la référence absents au scan,
  drapeaux ``needs_quality_control``/``ready_for_stock`` calculés sur un plan
  incomplet.
- **Bug C** — ``product_ready_for_stock_ids`` (verrou de mise en stock)
  ignorait la référence : un produit pouvait passer en Stock avec un contrôle
  BLOQUANT de sa référence non fait ou KO.

SQLite (``create_all``) + TestClient pour les routes, comme
``tests/test_parcours_controle_qualite.py``.
"""

from __future__ import annotations

import json

import pytest

from app.domain.constants import (
    FINISHED_MANUFACTURING_STATUS,
    QUALITY_IN_PROGRESS_STATUS,
    QUALITY_OK,
    STOCK_LOCATION,
)
from app.domain.product_save import ProductSaveService, ProductStockTransitionError
from app.domain.repositories import QualityControlRuleRepository
from app.domain.repositories.product import ProductRepository

PASSWORD = "Sup3r-Secret-Pwd!"

SUBSET_RULE = "Controle socle commun"
R1_RULE = "Controle propre reference R1"
R2_RULE = "Controle propre reference R2"

SERIAL_R1 = "QCREF01"  # porte la référence R1
SERIAL_R2 = "QCREF02"  # porte la référence R2
SERIAL_NO_REF = "QCREF03"  # sans référence


def _seed_scenario(db) -> dict:
    """Famille + sous-ensemble + 2 références à règles propres + 3 produits.

    Règles : une règle de sous-ensemble (partagée) + une règle propre par
    référence, toutes bloquantes. Produits : même sous-ensemble, références
    R1 / R2 / aucune.
    """
    from app.core.security import hash_password
    from app.domain.models import Category, Product, ProductFamily, User
    from app.domain.repositories.reference import ReferenceRepository

    user = User(username="qc_ref_admin", password_hash=hash_password(PASSWORD), role="admin")
    family = ProductFamily(name="Famille QCREF")
    db.add_all([user, family])
    db.flush()
    cat = Category(nom="Caisson QCREF", family_id=family.id)
    db.add(cat)
    db.flush()
    refs = ReferenceRepository(db)
    r1 = refs.add(cat.id, "QCREF-R1", "Variante HF")
    r2 = refs.add(cat.id, "QCREF-R2", "Variante sans HF")

    rules = QualityControlRuleRepository(db)
    rules.add_rule(rules.subset_target_key(cat.id), SUBSET_RULE, 1, user)
    rules.add_rule(rules.reference_target_key(r1["id"]), R1_RULE, 1, user)
    rules.add_rule(rules.reference_target_key(r2["id"]), R2_RULE, 1, user)
    db.flush()

    for serial, reference_id in (
        (SERIAL_R1, r1["id"]),
        (SERIAL_R2, r2["id"]),
        (SERIAL_NO_REF, None),
    ):
        db.add(
            Product(
                serial=serial,
                produit=cat.nom,
                sous_ensemble_id=cat.id,
                product_family_id=family.id,
                reference_id=reference_id,
                statut=QUALITY_IN_PROGRESS_STATUS,
                date_fab="2026-06-01",
                ordre_fabrication="OF-QCREF",
            )
        )
    db.commit()
    return {
        "family_id": family.id,
        "category_id": cat.id,
        "category_nom": cat.nom,
        "r1_id": r1["id"],
        "r2_id": r2["id"],
    }


def _labels(rules: list[dict]) -> set[str]:
    return {str(rule.get("label") or "") for rule in rules}


def _check(label: str, value: str = QUALITY_OK) -> dict:
    return {"label": label, "value": value, "step_order": 1}


def _set_quality_checks(db, serial: str, checks: list[dict]) -> None:
    """Crée/écrase le contrôle qualité d'une série avec ces détails."""
    from sqlalchemy import select

    from app.domain.models import QualityControl

    row = db.scalar(select(QualityControl).where(QualityControl.serial == serial).limit(1))
    if row is None:
        row = QualityControl(serial=serial)
        db.add(row)
    row.details_json = json.dumps(checks)
    db.commit()


def _login(client):
    response = client.post(
        "/api/mobile/login", json={"username": "qc_ref_admin", "password": PASSWORD}
    )
    assert response.status_code == 200, response.text


# ── Bug A — files QC : un plan PAR produit, clés historiques conservées ─────


def test_active_by_product_ids_resout_chaque_serie_avec_sa_reference(db_session):
    """Deux produits du même sous-ensemble, références différentes : chacun SA
    checklist via sa clé série ; sans référence, règles du sous-ensemble seul."""
    _seed_scenario(db_session)
    rows = ProductRepository(db_session).active_by_serials(
        [SERIAL_R1, SERIAL_R2, SERIAL_NO_REF]
    )
    mapping = QualityControlRuleRepository(db_session).active_by_product_ids(rows)

    assert _labels(mapping[SERIAL_R1]) == {SUBSET_RULE, R1_RULE}
    assert _labels(mapping[SERIAL_R2]) == {SUBSET_RULE, R2_RULE}
    assert _labels(mapping[SERIAL_NO_REF]) == {SUBSET_RULE}


def test_active_by_product_ids_conserve_les_cles_historiques(db_session):
    """Compat contrat JSON (APK : fallback ``qualityRulesByProduct[produit]``) :
    les clés sous-ensemble et nom de produit restent présentes."""
    ids = _seed_scenario(db_session)
    rows = ProductRepository(db_session).active_by_serials([SERIAL_R1, SERIAL_R2])
    mapping = QualityControlRuleRepository(db_session).active_by_product_ids(rows)

    assert ids["category_id"] in mapping
    assert ids["category_nom"] in mapping
    # La clé partagée reste un plan valide du sous-ensemble (celui du dernier
    # produit traité) : le socle commun y figure toujours.
    assert SUBSET_RULE in _labels(mapping[ids["category_nom"]])


def test_file_qc_web_affiche_le_plan_de_chaque_reference(client, sqlite_session_factory):
    """``/quality`` : les deux contrôles propres (R1 ET R2) sont rendus — avant
    correctif, le dict écrasé n'affichait que la checklist d'UNE référence."""
    db = sqlite_session_factory()
    try:
        _seed_scenario(db)
    finally:
        db.close()
    _login(client)

    page = client.get("/quality")

    assert page.status_code == 200, page.text
    assert R1_RULE in page.text
    assert R2_RULE in page.text


def test_api_mobile_quality_plans_par_serie(client, sqlite_session_factory):
    """``/api/mobile/quality`` : ``quality_plan_by_serial`` donne à chaque série
    SON plan ; ``quality_rules_by_product`` sert le superset (séries + clés
    historiques)."""
    ids = _seed_scenario_factory(sqlite_session_factory)
    _login(client)

    payload = client.get(
        "/api/mobile/quality", params={"sns": f"{SERIAL_R1},{SERIAL_R2},{SERIAL_NO_REF}"}
    ).json()

    plans = payload["quality_plan_by_serial"]
    assert _labels(plans[SERIAL_R1]["current_rules"]) == {SUBSET_RULE, R1_RULE}
    assert _labels(plans[SERIAL_R2]["current_rules"]) == {SUBSET_RULE, R2_RULE}
    assert _labels(plans[SERIAL_NO_REF]["current_rules"]) == {SUBSET_RULE}
    # Superset : nouvelles clés par série + clés historiques (contrat APK).
    by_product = payload["quality_rules_by_product"]
    assert _labels(by_product[SERIAL_R1]) == {SUBSET_RULE, R1_RULE}
    assert ids["category_nom"] in by_product


def test_payload_mobile_produit_plan_par_serie(client, sqlite_session_factory):
    """Payload produit mobile (``mobile_product_payload``) : ``quality_plan``
    du produit scanné lit la clé série — plus le plan d'une autre référence."""
    _seed_scenario_factory(sqlite_session_factory)
    _login(client)

    payload = client.get("/api/mobile/dashboard", params={"sn": SERIAL_R1}).json()

    assert _labels(payload["quality_plan"]["current_rules"]) == {SUBSET_RULE, R1_RULE}


def _seed_scenario_factory(factory) -> dict:
    db = factory()
    try:
        return _seed_scenario(db)
    finally:
        db.close()


# ── Bug B — scan mobile : la règle de la référence apparaît au scan ─────────


def test_scan_check_inclut_la_regle_de_la_reference(client, sqlite_session_factory):
    """``/api/mobile/scan/check`` : la règle propre à la référence apparaît dans
    ``quality_rules``/``quality_steps`` et ``needs_quality_control`` reste vrai
    tant qu'elle n'est pas OK."""
    _seed_scenario_factory(sqlite_session_factory)
    _login(client)

    payload = client.get("/api/mobile/scan/check", params={"sn": SERIAL_R1}).json()

    assert _labels(payload["quality_rules"]) == {SUBSET_RULE, R1_RULE}
    step_labels = {
        str(rule.get("label") or "")
        for step in payload["quality_steps"]
        for rule in step["rules"]
    }
    assert R1_RULE in step_labels
    assert payload["needs_quality_control"] is True

    # Socle OK mais règle de la référence toujours en attente → encore à contrôler.
    db = sqlite_session_factory()
    try:
        _set_quality_checks(db, SERIAL_R1, [_check(SUBSET_RULE)])
    finally:
        db.close()
    payload = client.get("/api/mobile/scan/check", params={"sn": SERIAL_R1}).json()
    assert payload["needs_quality_control"] is True

    # Règle de la référence OK → plus rien à contrôler.
    db = sqlite_session_factory()
    try:
        _set_quality_checks(db, SERIAL_R1, [_check(SUBSET_RULE), _check(R1_RULE)])
    finally:
        db.close()
    payload = client.get("/api/mobile/scan/check", params={"sn": SERIAL_R1}).json()
    assert payload["needs_quality_control"] is False


# ── Bug C — verrou de mise en stock : la règle bloquante de la référence compte ──


def test_verrou_stock_compte_la_regle_bloquante_de_la_reference(db_session):
    """``product_ready_for_stock_ids`` : socle OK ne suffit plus quand la
    référence a une règle bloquante non faite ; sans référence, inchangé."""
    ids = _seed_scenario(db_session)
    repo = QualityControlRuleRepository(db_session)
    quality_socle_ok = {"checks": [_check(SUBSET_RULE)]}

    # Référence R1 : règle propre en attente → PAS prêt pour le stock.
    assert (
        repo.product_ready_for_stock_ids(
            ids["category_id"],
            ids["family_id"],
            quality_socle_ok,
            ids["category_nom"],
            reference_id=ids["r1_id"],
        )
        is False
    )
    # Règle de la référence OK → prêt.
    quality_tout_ok = {"checks": [_check(SUBSET_RULE), _check(R1_RULE)]}
    assert (
        repo.product_ready_for_stock_ids(
            ids["category_id"],
            ids["family_id"],
            quality_tout_ok,
            ids["category_nom"],
            reference_id=ids["r1_id"],
        )
        is True
    )
    # Sans référence : comportement actuel inchangé (socle OK suffit).
    assert (
        repo.product_ready_for_stock_ids(
            ids["category_id"],
            ids["family_id"],
            quality_socle_ok,
            ids["category_nom"],
        )
        is True
    )


def test_resolve_stock_transition_refuse_puis_accepte_selon_la_reference(db_session):
    """Transition stock complète : la référence EFFECTIVE vient de ``old`` quand
    le flux ne la porte pas — refus tant que la règle de la référence n'est pas
    OK, passage ensuite ; produit sans règle de référence : inchangé."""
    from sqlalchemy import select

    from app.domain.models import Product

    ids = _seed_scenario(db_session)
    # Préalables hors QC remplis (fiche fin de fabrication, date, OF).
    for serial in (SERIAL_R1, SERIAL_NO_REF):
        product = db_session.scalar(select(Product).where(Product.serial == serial))
        product.statut = FINISHED_MANUFACTURING_STATUS
    _set_quality_checks(db_session, SERIAL_R1, [_check(SUBSET_RULE)])
    _set_quality_checks(db_session, SERIAL_NO_REF, [_check(SUBSET_RULE)])
    service = ProductSaveService(db_session)

    def _transition(serial: str) -> str:
        old = db_session.scalar(select(Product).where(Product.serial == serial))
        return service.resolve_stock_transition(
            serial=serial,
            product_name=ids["category_nom"],
            status_value=FINISHED_MANUFACTURING_STATUS,
            emplacement_input=STOCK_LOCATION,
            product_category_id=ids["category_id"],
            product_family_id=ids["family_id"],
            date_fab_value="2026-06-01",
            ordre_fabrication_value="OF-QCREF",
            old=old,
        )

    # R1 : règle bloquante de la référence en attente → REFUS.
    with pytest.raises(ProductStockTransitionError) as exc:
        _transition(SERIAL_R1)
    assert "controles qualite" in exc.value.message.lower()

    # Règle de la référence OK → la transition passe.
    _set_quality_checks(db_session, SERIAL_R1, [_check(SUBSET_RULE), _check(R1_RULE)])
    assert _transition(SERIAL_R1) == FINISHED_MANUFACTURING_STATUS

    # Produit sans référence : socle OK suffit, comme avant.
    assert _transition(SERIAL_NO_REF) == FINISHED_MANUFACTURING_STATUS
