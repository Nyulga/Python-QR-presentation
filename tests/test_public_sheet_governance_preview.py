"""Gouvernance de publication — rendu UI + aperçu représentatif (§20, lot P2).

SQLite en mémoire (pas de MariaDB requis) : couvre le rendu des 2 cases sur
l'écran Sync SQL (UI globale conservée jusqu'au lot P5), la note près de la
plaque, et l'aperçu enrichi (``_public_sheet_preview_rows``) qui doit refléter
EXACTEMENT ce que la synchro publierait pour le produit échantillon —
c'est-à-dire, depuis le lot P2, la politique ``product_sheet`` de SA RÉFÉRENCE
(réf/désignation gouvernées par leurs clés, plaque contrainte au plan, mention
SAV par ``sav_contact``), résolue par le MÊME ``sheet_publication_plan`` que la
synchro réelle. Évolution CONSCIENTE des tests d'aperçu (brief P2 §3) : les
anciens réglages globaux ``publish_reference``/``publish_sav_contact`` ne
gouvernent plus l'aperçu — la politique de la référence oui.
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


_DEFAULT_SHEET_POLICY = (
    "serial",
    "product_family",
    "sous_ensemble",
    "reference_code",
    "reference_designation",
)


def _seed(factory, *, publish_reference=True, publish_sav_contact=True, nameplate=None,
          client_email_sav=None, sheet_policy=_DEFAULT_SHEET_POLICY):
    """Utilisateur + famille/sous-ensemble/référence + 1 produit échantillon.

    ``sheet_policy`` = politique ``product_sheet`` de la référence (lot P2 —
    c'est ELLE qui gouverne l'aperçu ; défaut = jeu §17). Les 2 flags globaux ne
    servent plus qu'au rendu de l'écran Sync SQL (cases à cocher, note plaque).
    Écriture DIRECTE en base (pas via ``AppSettingRepository.set``, incompatible
    SQLite — ``ON DUPLICATE KEY UPDATE`` est un dialecte MySQL) : c'est le POST
    réel qui est couvert par ``test_settings_mirror_sync_publish_flags.py``
    (MariaDB). Ici on ne teste QUE le rendu GET (lecture seule, ``self.get``).
    """
    from app.core.security import hash_password
    from app.domain.models import AppSetting, Category, Client, Product, ProductFamily, Reference, User
    from app.domain.repositories import ReferencePublicationRepository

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
        ReferencePublicationRepository(db).replace_surface(
            ref.id, "product_sheet", list(sheet_policy), None
        )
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
# Aperçu représentatif — réf/désignation (gouvernées par la politique de la
# référence depuis le lot P2, plus par ``publish_reference``)
# ---------------------------------------------------------------------------


def test_preview_includes_reference_when_policy_publishes_it(client, factory):
    _seed(factory)  # politique par défaut §17 : reference_code + designation publiés
    _login(client)
    page = client.get("/settings/public-product-sheet")
    assert "REF-GOV" in page.text
    assert "Designation Gov" in page.text


def test_preview_excludes_reference_when_policy_forbids_it(client, factory):
    # Le flag global reste True : c'est bien la POLITIQUE qui gouverne l'aperçu.
    _seed(factory, publish_reference=True, sheet_policy=("serial",))
    _login(client)
    page = client.get("/settings/public-product-sheet")
    assert "REF-GOV" not in page.text
    assert "Designation Gov" not in page.text


# ---------------------------------------------------------------------------
# Aperçu représentatif — contact SAV (clé ``sav_contact`` de la politique)
# ---------------------------------------------------------------------------


def test_preview_includes_sav_when_policy_has_sav_contact(client, factory):
    _seed(
        factory,
        client_email_sav="sav@kaiser.example",
        sheet_policy=(*_DEFAULT_SHEET_POLICY, "sav_contact"),
    )
    _login(client)
    page = client.get("/settings/public-product-sheet")
    assert "sav@kaiser.example" in page.text


def test_preview_excludes_sav_when_policy_lacks_sav_contact(client, factory):
    """R4, côté aperçu : ``sav_contact`` absent de la politique (c'est le défaut
    §17) → le mail n'apparaît PAS, même avec le flag global coché (retrait réel,
    pas masqué)."""
    _seed(factory, publish_sav_contact=True, client_email_sav="sav@kaiser.example")
    _login(client)
    page = client.get("/settings/public-product-sheet")
    assert "sav@kaiser.example" not in page.text


# ---------------------------------------------------------------------------
# Aperçu représentatif — plaque contrainte à la politique de la référence
# ---------------------------------------------------------------------------


def _set_sample_client(factory, value="Kaiser"):
    """Le produit doit porter un client pour que la ligne ait une valeur si autorisée."""
    from app.domain.models import Product

    db = factory()
    try:
        db.query(Product).filter_by(serial="AA-GOV-1").update({"client": value})
        db.commit()
    finally:
        db.close()


def test_preview_nameplate_field_hidden_when_policy_forbids_it(client, factory):
    """"client" absent de la politique de la référence → ligne plaque absente de
    l'aperçu (l'ex-sélection globale de champs ne gouverne plus)."""
    _seed(
        factory,
        nameplate=_NAMEPLATE_WITH_CLIENT_FIELD,
        client_email_sav=None,
        sheet_policy=("serial",),
    )
    _set_sample_client(factory)
    _login(client)

    page = client.get("/settings/public-product-sheet")
    assert "Plaque · Client" not in page.text
    # Le n° de série reste sur la plaque (serial structurel, toujours publié).
    assert "Plaque · N° série" in page.text


def test_preview_nameplate_field_shown_when_policy_publishes_it(client, factory):
    _seed(
        factory,
        nameplate=_NAMEPLATE_WITH_CLIENT_FIELD,
        client_email_sav=None,
        sheet_policy=("serial", "client"),
    )
    _set_sample_client(factory)
    _login(client)

    page = client.get("/settings/public-product-sheet")
    assert "Plaque · Client" in page.text
    assert "Kaiser" in page.text
