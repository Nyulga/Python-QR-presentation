"""Contrat serveur mobile SAV / RMA du lot S6."""

from __future__ import annotations

import importlib
import pytest

from app.api.routes.mobile_payloads import MOBILE_API_CAPABILITIES
from app.domain.rma.constants import (
    ORIGIN_MOBILE_APP,
    STATUS_CANCELLED,
    STATUS_CLOSED,
    STATUS_OPEN,
)

PASSWORD = "Sup3r-Secret-Pwd!"
IDEMPOTENCY_KEY = "66666666-6666-4666-8666-666666666666"
PNG = b"\x89PNG\r\n\x1a\n" + b"photo-s6"


@pytest.fixture()
def mobile_client(test_env, sqlite_session_factory):
    from starlette.testclient import TestClient

    from app.core.database import get_db

    main = importlib.import_module("app.main")

    def override_get_db():
        db = sqlite_session_factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    client = TestClient(main.app, client=("127.0.0.1", 50000))
    try:
        yield client, sqlite_session_factory
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        client.close()


def _seed_user(factory, username: str, role: str = "admin", permissions=()):
    from app.core.security import hash_password
    from app.domain.models import Role, RolePermission, User

    db = factory()
    try:
        if role not in {"admin", "operateur", "superadmin"}:
            custom_role = Role(name=role)
            db.add(custom_role)
            db.flush()
            db.add_all(
                RolePermission(role_id=custom_role.id, permission=permission)
                for permission in permissions
            )
        db.add(User(username=username, password_hash=hash_password(PASSWORD), role=role))
        db.commit()
    finally:
        db.close()


def _login(client, factory, username="s6_admin", role="admin", permissions=()):
    _seed_user(factory, username, role, permissions)
    response = client.post(
        "/api/mobile/login",
        json={"username": username, "password": PASSWORD},
    )
    assert response.status_code == 200
    return response.json()


def _login_existing(client, username: str):
    response = client.post(
        "/api/mobile/login",
        json={"username": username, "password": PASSWORD},
    )
    assert response.status_code == 200
    return response.json()


def _seed_client_product(factory, serial="S6PROD001", *, status="Expédié"):
    from app.domain.models import Client, Product

    db = factory()
    try:
        client = Client(nom=f"Client {serial}", actif=True)
        product = Product(serial=serial, produit="Luminaire", statut=status)
        db.add_all([client, product])
        db.commit()
        return client.id, product.id
    finally:
        db.close()


def _create_case(client, factory, csrf, serial="S6PROD001", *, key=None):
    client_id, _ = _seed_client_product(factory, serial)
    headers = {"Idempotency-Key": key} if key else {}
    response = client.post(
        "/api/mobile/rma/cases",
        json={
            "csrf_token": csrf,
            "client_id": client_id,
            "serial": serial,
            "declared_fault": "Ne s'allume plus",
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response


def _post_write(client, path, payload, *, multipart):
    if multipart:
        return client.post(
            path,
            data=payload,
            files={"photo": ("preuve.png", PNG, "image/png")},
        )
    return client.post(path, json=payload)


WRITE_ROUTES = (
    ("/api/mobile/rma/cases", False),
    ("/api/mobile/rma/cases/999/items", False),
    ("/api/mobile/rma/cases/999/items/999/receive", False),
    ("/api/mobile/rma/cases/999/attachments", True),
)


@pytest.mark.parametrize(("path", "multipart"), WRITE_ROUTES)
@pytest.mark.parametrize(("csrf_mode", "expected"), (("absent", 419), ("invalid", 419)))
def test_each_write_checks_csrf_before_permission(
    mobile_client, path, multipart, csrf_mode, expected
):
    client, factory = mobile_client
    _login(client, factory, username=f"csrf_{multipart}_{csrf_mode}")
    payload = {} if csrf_mode == "absent" else {"csrf_token": "invalide"}
    response = _post_write(client, path, payload, multipart=multipart)
    assert response.status_code == expected


@pytest.mark.parametrize(("path", "multipart"), WRITE_ROUTES)
def test_each_write_rejects_missing_permission_after_valid_csrf(
    mobile_client, path, multipart
):
    client, factory = mobile_client
    session = _login(
        client,
        factory,
        username=f"readonly_{multipart}_{path.count('/')}",
        role=f"readonly_s6_{multipart}_{path.count('/')}",
        permissions=("mobile.acces",),
    )
    response = _post_write(
        client,
        path,
        {"csrf_token": session["csrf_token"]},
        multipart=multipart,
    )
    assert response.status_code == 403


def test_create_case_from_scan_is_atomic_and_moves_product_to_sav(mobile_client):
    from app.domain.models import Product, RmaCase, RmaItem

    client, factory = mobile_client
    csrf = _login(client, factory)["csrf_token"]
    response = _create_case(client, factory, csrf)
    body = response.json()

    assert body["case"]["rma_number"].startswith("RMA-")
    assert body["case"]["status"] == STATUS_OPEN
    assert body["item"]["serial"] == "S6PROD001"
    assert "csrf_token" not in body

    db = factory()
    try:
        case = db.query(RmaCase).one()
        item = db.query(RmaItem).one()
        product = db.query(Product).filter_by(serial="S6PROD001").one()
        assert case.origin == ORIGIN_MOBILE_APP
        assert item.rma_case_id == case.id
        assert item.product_id == product.id
        assert product.statut == "SAV"
    finally:
        db.close()


def test_create_case_rolls_back_if_first_item_is_invalid(mobile_client):
    from app.domain.models import RmaCase, RmaItem

    client, factory = mobile_client
    csrf = _login(client, factory)["csrf_token"]
    client_id, _ = _seed_client_product(factory, "S6ATOMIC")
    response = client.post(
        "/api/mobile/rma/cases",
        json={"csrf_token": csrf, "client_id": client_id},
    )
    assert response.status_code == 400

    db = factory()
    try:
        assert db.query(RmaCase).count() == 0
        assert db.query(RmaItem).count() == 0
    finally:
        db.close()


def test_create_case_idempotence_replays_without_duplicate(mobile_client):
    from app.domain.models import Client, RmaCase, RmaItem

    client, factory = mobile_client
    csrf = _login(client, factory)["csrf_token"]
    client_id, _ = _seed_client_product(factory, "S6IDEM01")
    payload = {
        "csrf_token": csrf,
        "client_id": client_id,
        "serial": "S6IDEM01",
    }
    headers = {"Idempotency-Key": IDEMPOTENCY_KEY}
    first = client.post("/api/mobile/rma/cases", json=payload, headers=headers)

    # Un rejeu renvoie la preuve persistée sans réévaluer un état métier devenu
    # mutable depuis l'exécution initiale.
    db = factory()
    customer = db.get(Client, client_id)
    customer.actif = False
    db.commit()
    db.close()

    replay = client.post("/api/mobile/rma/cases", json=payload, headers=headers)

    assert first.status_code == replay.status_code == 201
    assert first.text == replay.text
    assert first.headers["X-Idempotent-Replayed"] == "false"
    assert replay.headers["X-Idempotent-Replayed"] == "true"
    db = factory()
    try:
        assert db.query(RmaCase).count() == 1
        assert db.query(RmaItem).count() == 1
    finally:
        db.close()


def test_idempotent_replay_after_session_rotation_has_no_stale_csrf(mobile_client):
    client, factory = mobile_client
    username = "idem_relogin"
    first_session = _login(client, factory, username=username)
    client_id, _ = _seed_client_product(factory, "S6IDEMLOGIN1")
    payload = {
        "csrf_token": first_session["csrf_token"],
        "client_id": client_id,
        "serial": "S6IDEMLOGIN1",
    }
    headers = {"Idempotency-Key": IDEMPOTENCY_KEY}

    first = client.post("/api/mobile/rma/cases", json=payload, headers=headers)
    assert first.status_code == 201
    assert "csrf_token" not in first.json()

    assert client.post("/api/mobile/logout").status_code == 200
    second_session = _login_existing(client, username)
    assert second_session["csrf_token"] != first_session["csrf_token"]

    replay = client.post(
        "/api/mobile/rma/cases",
        json={**payload, "csrf_token": second_session["csrf_token"]},
        headers=headers,
    )
    assert replay.status_code == 201
    assert replay.headers["X-Idempotent-Replayed"] == "true"
    assert replay.text == first.text
    assert "csrf_token" not in replay.json()

    _seed_client_product(factory, "S6IDEMLOGIN2")
    followup = client.post(
        f"/api/mobile/rma/cases/{first.json()['case']['id']}/items",
        json={
            "csrf_token": second_session["csrf_token"],
            "serial": "S6IDEMLOGIN2",
        },
    )
    assert followup.status_code == 201


def test_create_case_same_key_different_payload_is_409(mobile_client):
    client, factory = mobile_client
    csrf = _login(client, factory)["csrf_token"]
    client_id, _ = _seed_client_product(factory, "S6IDEM02")
    _seed_client_product(factory, "S6IDEM03")
    headers = {"Idempotency-Key": IDEMPOTENCY_KEY}
    base = {"csrf_token": csrf, "client_id": client_id}
    assert client.post(
        "/api/mobile/rma/cases",
        json={**base, "serial": "S6IDEM02"},
        headers=headers,
    ).status_code == 201
    conflict = client.post(
        "/api/mobile/rma/cases",
        json={**base, "serial": "S6IDEM03"},
        headers=headers,
    )
    assert conflict.status_code == 409
    assert conflict.json()["error_code"] == "idempotency_payload_mismatch"


def test_create_case_without_key_executes_normally_each_time(mobile_client):
    from app.domain.models import RmaCase

    client, factory = mobile_client
    csrf = _login(client, factory)["csrf_token"]
    client_id, _ = _seed_client_product(factory, "S6NOIDEM")
    payload = {"csrf_token": csrf, "client_id": client_id, "serial": "S6NOIDEM"}
    assert client.post("/api/mobile/rma/cases", json=payload).status_code == 201
    assert client.post("/api/mobile/rma/cases", json=payload).status_code == 201
    db = factory()
    try:
        assert db.query(RmaCase).count() == 2
    finally:
        db.close()


def test_add_item_is_idempotent_and_rejects_payload_mismatch(mobile_client):
    from app.domain.models import RmaItem

    client, factory = mobile_client
    csrf = _login(client, factory)["csrf_token"]
    created = _create_case(client, factory, csrf, "S6BASE01").json()
    _seed_client_product(factory, "S6ADD001")
    _seed_client_product(factory, "S6ADD002")
    path = f"/api/mobile/rma/cases/{created['case']['id']}/items"
    headers = {"Idempotency-Key": IDEMPOTENCY_KEY}
    payload = {"csrf_token": csrf, "serial": "S6ADD001"}
    first = client.post(path, json=payload, headers=headers)
    replay = client.post(path, json=payload, headers=headers)
    mismatch = client.post(
        path,
        json={"csrf_token": csrf, "serial": "S6ADD002"},
        headers=headers,
    )
    assert first.status_code == replay.status_code == 201
    assert first.text == replay.text
    assert "csrf_token" not in first.json()
    assert "csrf_token" not in replay.json()
    assert replay.headers["X-Idempotent-Replayed"] == "true"
    assert mismatch.status_code == 409
    db = factory()
    try:
        assert db.query(RmaItem).count() == 2
    finally:
        db.close()


def test_receive_writes_details_on_item(mobile_client):
    from app.domain.models import RmaItem

    client, factory = mobile_client
    csrf = _login(client, factory)["csrf_token"]
    created = _create_case(client, factory, csrf, "S6RECV01").json()
    case_id = created["case"]["id"]
    item_id = created["item"]["id"]
    response = client.post(
        f"/api/mobile/rma/cases/{case_id}/items/{item_id}/receive",
        json={
            "csrf_token": csrf,
            "received_at": "2026-07-27T10:30:00Z",
            "cosmetic_state": "Rayure légère",
            "accessories": "Câble et support",
        },
    )
    assert response.status_code == 200
    assert response.json()["item"]["cosmetic_state"] == "Rayure légère"
    db = factory()
    try:
        item = db.get(RmaItem, item_id)
        assert item.cosmetic_state == "Rayure légère"
        assert item.accessories == "Câble et support"
        assert item.received_at is not None
    finally:
        db.close()


def test_receive_rejects_item_from_another_case(mobile_client):
    client, factory = mobile_client
    csrf = _login(client, factory)["csrf_token"]
    first = _create_case(client, factory, csrf, "S6IDOR01").json()
    second = _create_case(client, factory, csrf, "S6IDOR02").json()
    response = client.post(
        f"/api/mobile/rma/cases/{first['case']['id']}/items/{second['item']['id']}/receive",
        json={"csrf_token": csrf},
    )
    assert response.status_code == 404


def test_valid_photo_is_stored_internal(mobile_client):
    from app.domain.models import RmaAttachment

    client, factory = mobile_client
    csrf = _login(client, factory)["csrf_token"]
    created = _create_case(client, factory, csrf, "S6PHOTO1").json()
    response = client.post(
        f"/api/mobile/rma/cases/{created['case']['id']}/attachments",
        data={"csrf_token": csrf, "rma_item_id": str(created["item"]["id"])},
        files={"photo": ("preuve.png", PNG, "application/octet-stream")},
    )
    assert response.status_code == 200
    assert response.json()["attachment"]["content_type"] == "image/png"
    db = factory()
    try:
        attachment = db.query(RmaAttachment).one()
        assert attachment.visibility == "internal"
        assert attachment.content == PNG
    finally:
        db.close()


def test_bogus_photo_is_rejected_by_application_use_case(mobile_client, monkeypatch):
    route = importlib.import_module("app.api.routes.mobile.rma")
    original = route.add_attachment
    called = False

    def observed(*args, **kwargs):
        nonlocal called
        called = True
        return original(*args, **kwargs)

    monkeypatch.setattr(route, "add_attachment", observed)
    client, factory = mobile_client
    csrf = _login(client, factory)["csrf_token"]
    created = _create_case(client, factory, csrf, "S6PHOTO2").json()
    response = client.post(
        f"/api/mobile/rma/cases/{created['case']['id']}/attachments",
        data={"csrf_token": csrf},
        files={"photo": ("faux.png", b"pas une image", "image/png")},
    )
    assert response.status_code == 400
    assert called is True


def test_oversized_photo_is_read_at_limit_plus_one(
    mobile_client, monkeypatch
):
    from app.core.config import get_settings

    monkeypatch.setenv("APSYS_RMA_ATTACHMENT_MAX_BYTES", "8")
    get_settings.cache_clear()
    route = importlib.import_module("app.api.routes.mobile.rma")
    original = route.add_attachment
    observed_size = None

    def observed(*args, **kwargs):
        nonlocal observed_size
        observed_size = len(kwargs["content"])
        return original(*args, **kwargs)

    monkeypatch.setattr(route, "add_attachment", observed)
    client, factory = mobile_client
    csrf = _login(client, factory)["csrf_token"]
    created = _create_case(client, factory, csrf, "S6PHOTO3").json()
    response = client.post(
        f"/api/mobile/rma/cases/{created['case']['id']}/attachments",
        data={"csrf_token": csrf},
        files={"photo": ("grande.png", PNG + b"x" * 100, "image/png")},
    )
    assert response.status_code == 400
    assert observed_size == 9
    get_settings.cache_clear()


def test_resolve_product_token_keeps_legacy_shape(mobile_client):
    from app.domain.models import Product

    client, factory = mobile_client
    _login(client, factory, username="resolve_product", role="operateur")
    db = factory()
    try:
        db.add(
            Product(
                serial="S6TOKENP",
                produit="Luminaire",
                statut="Stock",
                public_token="product0tokens6",
            )
        )
        db.commit()
    finally:
        db.close()
    response = client.get(
        "/api/mobile/resolve-token", params={"token": "product0tokens6"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["serial"] == "S6TOKENP"
    assert "type" not in body
    assert "case_id" not in body
    assert "rma_number" not in body


def _seed_rma_token(factory, *, revoked=False):
    from app.domain.models import Client
    from app.domain.repositories.rma import RmaRepository

    db = factory()
    try:
        customer = Client(nom=f"Client token {revoked}")
        db.add(customer)
        db.flush()
        case = RmaRepository(db).create_case(
            year=2026,
            client_id=customer.id,
            client_name=customer.nom,
            status=STATUS_OPEN,
        )
        token = case.public_token
        if revoked:
            case.public_token = None
        db.commit()
        return token, case.id, case.rma_number
    finally:
        db.close()


def test_resolve_rma_token_returns_case_and_french_status(mobile_client):
    client, factory = mobile_client
    _login(client, factory, username="resolve_rma", role="operateur")
    token, case_id, rma_number = _seed_rma_token(factory)
    response = client.get("/api/mobile/resolve-token", params={"token": token})
    assert response.status_code == 200
    expected = {
        "type": "rma",
        "case_id": case_id,
        "rma_number": rma_number,
        "status_label": "Ouvert",
    }
    assert response.json().items() >= expected.items()


def test_rma_case_detail_requires_view_permission(mobile_client):
    client, factory = mobile_client
    _login(
        client,
        factory,
        username="detail_without_view",
        role="mobile_without_rma_view",
        permissions=("mobile.acces",),
    )
    response = client.get("/api/mobile/rma/cases/999")
    assert response.status_code == 403


def test_j8165_scan_opens_existing_case_and_exposes_items_for_receive(mobile_client):
    from app.domain.models import RmaCase, RmaItem

    client, factory = mobile_client
    admin_session = _login(client, factory, username="j8165_admin")
    created = _create_case(
        client, factory, admin_session["csrf_token"], "S6J8165A"
    ).json()
    _seed_client_product(factory, "S6J8165B")
    added = client.post(
        f"/api/mobile/rma/cases/{created['case']['id']}/items",
        json={"csrf_token": admin_session["csrf_token"], "serial": "S6J8165B"},
    )
    assert added.status_code == 201

    db = factory()
    try:
        token = db.get(RmaCase, created["case"]["id"]).public_token
    finally:
        db.close()

    assert client.post("/api/mobile/logout").status_code == 200
    operator_session = _login(client, factory, username="j8165_operator", role="operateur")
    resolved = client.get("/api/mobile/resolve-token", params={"token": token})
    assert resolved.status_code == 200
    assert resolved.json()["case_id"] == created["case"]["id"]

    detail = client.get(f"/api/mobile/rma/cases/{resolved.json()['case_id']}")
    assert detail.status_code == 200
    assert detail.json()["csrf_token"] == operator_session["csrf_token"]
    assert [item["serial"] for item in detail.json()["items"]] == ["S6J8165A", "S6J8165B"]
    second_item = detail.json()["items"][1]

    received = client.post(
        (
            f"/api/mobile/rma/cases/{resolved.json()['case_id']}"
            f"/items/{second_item['id']}/receive"
        ),
        json={
            "csrf_token": operator_session["csrf_token"],
            "cosmetic_state": "Angle marqué",
            "accessories": "Télécommande",
        },
    )
    assert received.status_code == 200
    db = factory()
    try:
        assert db.get(RmaItem, created["item"]["id"]).received_at is None
        assert db.get(RmaItem, second_item["id"]).cosmetic_state == "Angle marqué"
    finally:
        db.close()


def test_resolve_revoked_rma_token_is_404(mobile_client):
    client, factory = mobile_client
    _login(client, factory, username="resolve_revoked", role="operateur")
    old_token, _, _ = _seed_rma_token(factory, revoked=True)
    response = client.get("/api/mobile/resolve-token", params={"token": old_token})
    assert response.status_code == 404


def test_resolve_malformed_token_is_400(mobile_client):
    client, factory = mobile_client
    _login(client, factory, username="resolve_bad", role="operateur")
    assert client.get(
        "/api/mobile/resolve-token", params={"token": "bad!"}
    ).status_code == 400


def test_session_capabilities_are_additive(mobile_client):
    client, factory = mobile_client
    session = _login(client, factory, username="capabilities")
    old = [
        "rbac.permissions",
        "products.cursor_pagination",
        "batch.scan_check",
        "batch.status_transition",
        "idempotency.v1",
        "scan.return_sav",
        "scan.ship",
    ]
    assert session["api_capabilities"][:7] == old
    assert session["api_capabilities"][7:] == ["rma.mobile", "rma.attach_photo"]
    assert tuple(session["api_capabilities"]) == MOBILE_API_CAPABILITIES


def test_scan_actions_coexist_and_are_permission_gated(mobile_client):
    client, factory = mobile_client
    _login(client, factory, username="scan_admin")
    _seed_client_product(factory, "S6SCAN01", status="Expédié")
    response = client.get("/api/mobile/scan/check", params={"sn": "S6SCAN01"})
    assert response.status_code == 200
    assert response.json()["secondary_actions"] == [
        "return_sav",
        "rma_create_case",
        "rma_add_to_case",
    ]


def test_scan_does_not_offer_rma_for_unassigned_or_unauthorized_product(
    mobile_client
):
    client, factory = mobile_client
    _login(client, factory, username="scan_operator", role="operateur")
    _seed_client_product(factory, "S6SCAN02", status="Expédié")
    response = client.get("/api/mobile/scan/check", params={"sn": "S6SCAN02"})
    assert response.json()["secondary_actions"] == ["return_sav"]

    unknown = client.get("/api/mobile/scan/check", params={"sn": "S6UNKNOWN"})
    assert "secondary_actions" not in unknown.json()


def test_scan_does_not_offer_rma_for_unassigned_or_trashed_product(mobile_client):
    from app.domain.constants import UNASSIGNED_PRODUCT, UNASSIGNED_STATUS
    from app.domain.models import Product, utc_now

    client, factory = mobile_client
    _login(client, factory, username="scan_eligibility")
    db = factory()
    try:
        db.add_all(
            [
                Product(
                    serial="S6UNASSIGNED",
                    produit=UNASSIGNED_PRODUCT,
                    statut=UNASSIGNED_STATUS,
                ),
                Product(
                    serial="S6TRASHED",
                    produit="Luminaire",
                    statut="Expédié",
                    deleted_at=utc_now(),
                ),
            ]
        )
        db.commit()
    finally:
        db.close()

    for serial in ("S6UNASSIGNED", "S6TRASHED"):
        payload = client.get("/api/mobile/scan/check", params={"sn": serial}).json()
        assert "secondary_actions" not in payload


def test_active_case_list_is_bounded_paginated_and_excludes_terminal(mobile_client):
    from app.domain.models import Client
    from app.domain.repositories.rma import RmaRepository

    client, factory = mobile_client
    _login(client, factory, username="list_cases")
    db = factory()
    try:
        customer = Client(nom="Client liste S6")
        db.add(customer)
        db.flush()
        repo = RmaRepository(db)
        for status in (STATUS_OPEN, STATUS_CLOSED, STATUS_CANCELLED, STATUS_OPEN):
            repo.create_case(
                year=2026,
                client_id=customer.id,
                client_name=customer.nom,
                status=status,
            )
        db.commit()
    finally:
        db.close()
    response = client.get("/api/mobile/rma/cases", params={"limit": 1})
    assert response.status_code == 200
    body = response.json()
    assert len(body["cases"]) == 1
    assert body["pagination"] == {
        "limit": 1,
        "offset": 0,
        "total": 2,
        "has_more": True,
    }
    assert body["cases"][0]["status"] == STATUS_OPEN
