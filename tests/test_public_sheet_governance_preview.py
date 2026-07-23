"""Mission Sync SQL gouvernance publication (Lot 2) — rendu UI + aperçu représentatif.

SQLite en mémoire (pas de MariaDB requis) : couvre le rendu des 2 cases sur
l'écran Sync SQL, la note près de la plaque, et l'aperçu enrichi
(``_public_sheet_preview_rows``) qui doit refléter EXACTEMENT ce que le Lot 1
publierait (réf/désignation, plaque contrainte, mention SAV — présentes ou
absentes selon les 2 réglages).
"""

from __future__ import annotations

import importlib
import json
import re

import pytest
from starlette.testclient import TestClient

from app.core.config import get_settings


@pytest.fixture()
def factory(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")

    from app.domain.models import Base

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    engine.dispose()
    get_settings.cache_clear()


@pytest.fixture()
def client(factory):
    from app.core.database import get_db

    main = importlib.import_module("app.main")

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(main.app, client=("127.0.0.1", 50000))
    finally:
        main.app.dependency_overrides.pop(get_db, None)


def _seed(factory, *, publish_reference=True, publish_sav_contact=True, nameplate=None,
          client_email_sav=None):
    """Utilisateur + famille/sous-ensemble/référence + 1 produit échantillon.

    Écriture DIRECTE en base (pas via ``AppSettingRepository.set``, incompatible
    SQLite — ``ON DUPLICATE KEY UPDATE`` est un dialecte MySQL) : c'est le POST
    réel qui est couvert par ``test_settings_mirror_sync_publish_flags.py``
    (MariaDB). Ici on ne teste QUE le rendu GET (lecture seule, ``self.get``).
    """
    from app.core.security import hash_password
    from app.domain.models import AppSetting, Category, Client, Product, ProductFamily, Reference, User

    db = factory()
    try:
        # "superadmin" (toutes permissions par code) : /settings/mirror-sync
        # exige "reglages.systeme", que le rôle "admin" ne porte PAS par défaut
        # (seulement "reglages.modifier" — cf. app/domain/permissions.py).
        db.add(User(username="gov_admin", password_hash=hash_password("Sup3r-Secret-Pwd!"), role="superadmin"))
        family = ProductFamily(name="Famille A")
        db.add(family)
        db.flush()
        category = Category(nom="Sous-ensemble A", family_id=family.id)
        db.add(category)
        db.flush()
        ref = Reference(
            sous_ensemble_id=category.id, family_id=family.id,
            code="REF-GOV", designation="Designation Gov",
        )
        db.add(ref)
        db.flush()
        product = Product(
            serial="AA-GOV-1", product_family_id=family.id, sous_ensemble_id=category.id,
            produit="Sous-ensemble A", statut="Stock", reference_id=ref.id,
            client="Kaiser" if client_email_sav else "",
        )
        db.add(product)
        if client_email_sav:
            db.add(Client(nom="Kaiser", email_sav=client_email_sav, actif=True))
        settings_payload = {
            "publish_reference": publish_reference,
            "publish_sav_contact": publish_sav_contact,
        }
        db.add(
            AppSetting(
                setting_key="public_product_sheet_settings",
                setting_value=json.dumps(settings_payload, ensure_ascii=False),
            )
        )
        if nameplate is not None:
            db.add(AppSetting(setting_key="nameplate_template", setting_value=json.dumps(nameplate, ensure_ascii=False)))
        db.commit()
        return {"family_id": family.id, "category_id": category.id, "reference_id": ref.id}
    finally:
        db.close()


def _login(client):
    r = client.post(
        "/api/mobile/login", json={"username": "gov_admin", "password": "Sup3r-Secret-Pwd!"}
    )
    assert r.status_code == 200, r.text


_NAMEPLATE_WITH_CLIENT_FIELD = {
    "enabled": True,
    "made_in_france": True,
    "sections": [
        {
            "title": "Identification",
            "rows": [
                {"label": "N° série", "kind": "field", "value": "serial"},
                {"label": "Client", "kind": "field", "value": "client"},
            ],
        }
    ],
}


# ---------------------------------------------------------------------------
# Rendu des 2 cases sur l'écran Sync SQL
# ---------------------------------------------------------------------------


def test_mirror_sync_page_reflects_publish_flags_state(client, factory):
    _seed(factory, publish_reference=False, publish_sav_contact=True)
    _login(client)

    page = client.get("/settings/mirror-sync")
    assert page.status_code == 200
    html = page.text
    ref_checkbox = re.search(r'name="publish_reference"[^>]*>', html).group(0)
    sav_checkbox = re.search(r'name="publish_sav_contact"[^>]*>', html).group(0)
    assert "checked" not in ref_checkbox  # décoché
    assert "checked" in sav_checkbox  # coché (défaut / explicite True)


def test_mirror_sync_page_defaults_both_checked_when_no_settings(client, factory):
    """R1/R2 côté rendu : aucune ligne app_settings du tout → les 2 cases
    apparaissent COCHÉES (défaut True, jamais de régression visuelle)."""
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username="gov_admin", password_hash=hash_password("Sup3r-Secret-Pwd!"), role="superadmin"))
        db.commit()
    finally:
        db.close()
    _login(client)

    page = client.get("/settings/mirror-sync")
    assert page.status_code == 200
    html = page.text
    ref_checkbox = re.search(r'name="publish_reference"[^>]*>', html).group(0)
    sav_checkbox = re.search(r'name="publish_sav_contact"[^>]*>', html).group(0)
    assert "checked" in ref_checkbox
    assert "checked" in sav_checkbox


# ---------------------------------------------------------------------------
# Note près de la plaque (public_product_sheet.html)
# ---------------------------------------------------------------------------


def test_public_product_sheet_page_shows_constraint_note_with_allowed_fields(client, factory):
    _seed(factory, publish_reference=True)
    _login(client)

    page = client.get("/settings/public-product-sheet")
    assert page.status_code == 200
    assert "n&#39;est publiée sur la fiche publique que si ce champ est coché" in page.text or \
        "n'est publiée sur la fiche publique que si ce champ est coché" in page.text
    # publish_reference=True → mention explicite dans la note.
    assert "reference_code" in page.text


# ---------------------------------------------------------------------------
# Aperçu représentatif — réf/désignation
# ---------------------------------------------------------------------------


def test_preview_includes_reference_when_publish_reference_true(client, factory):
    _seed(factory, publish_reference=True)
    _login(client)
    page = client.get("/settings/public-product-sheet")
    assert "REF-GOV" in page.text
    assert "Designation Gov" in page.text


def test_preview_excludes_reference_when_publish_reference_false(client, factory):
    _seed(factory, publish_reference=False)
    _login(client)
    page = client.get("/settings/public-product-sheet")
    assert "REF-GOV" not in page.text
    assert "Designation Gov" not in page.text


# ---------------------------------------------------------------------------
# Aperçu représentatif — contact SAV
# ---------------------------------------------------------------------------


def test_preview_includes_sav_when_publish_sav_contact_true(client, factory):
    _seed(factory, publish_sav_contact=True, client_email_sav="sav@kaiser.example")
    _login(client)
    page = client.get("/settings/public-product-sheet")
    assert "sav@kaiser.example" in page.text


def test_preview_excludes_sav_when_publish_sav_contact_false(client, factory):
    """R4, côté aperçu : décoché → le mail n'apparaît PAS (retrait réel, pas masqué)."""
    _seed(factory, publish_sav_contact=False, client_email_sav="sav@kaiser.example")
    _login(client)
    page = client.get("/settings/public-product-sheet")
    assert "sav@kaiser.example" not in page.text


# ---------------------------------------------------------------------------
# Aperçu représentatif — plaque contrainte à la sync
# ---------------------------------------------------------------------------


def test_preview_nameplate_field_hidden_when_not_in_sync_fields(client, factory):
    """"client" non coché dans les champs Sync SQL → ligne plaque absente de l'aperçu."""
    _seed(
        factory,
        nameplate=_NAMEPLATE_WITH_CLIENT_FIELD,
        client_email_sav=None,
    )
    from app.domain.models import AppSetting

    db = factory()
    try:
        # "fields" ne contient PAS "client" (seul "serial" sera forcé côté clean).
        db.query(AppSetting).filter_by(setting_key="public_product_sheet_settings").update(
            {"setting_value": json.dumps({"fields": []})}
        )
        # Le produit doit porter un client pour que la ligne ait une valeur si autorisée.
        from app.domain.models import Product

        db.query(Product).filter_by(serial="AA-GOV-1").update({"client": "Kaiser"})
        db.commit()
    finally:
        db.close()
    _login(client)

    page = client.get("/settings/public-product-sheet")
    assert "Plaque · Client" not in page.text


def test_preview_nameplate_field_shown_when_selected_in_sync_fields(client, factory):
    _seed(
        factory,
        nameplate=_NAMEPLATE_WITH_CLIENT_FIELD,
        client_email_sav=None,
    )
    from app.domain.models import AppSetting, Product

    db = factory()
    try:
        db.query(AppSetting).filter_by(setting_key="public_product_sheet_settings").update(
            {"setting_value": json.dumps({"fields": ["client"]})}
        )
        db.query(Product).filter_by(serial="AA-GOV-1").update({"client": "Kaiser"})
        db.commit()
    finally:
        db.close()
    _login(client)

    page = client.get("/settings/public-product-sheet")
    assert "Plaque · Client" in page.text
    assert "Kaiser" in page.text
