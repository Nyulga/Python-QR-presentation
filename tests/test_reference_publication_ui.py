"""UI « Publication publique » par référence COMMERCIALE — tests HTTP.

v1.2.0 : la politique vit sur la COMMERCIALE (chaque article créé par
``ReferenceRepository.add`` auto-crée la sienne au même code). Correctif UI
v1.2.1 : la matrice vit sur les cartes référence ARTICLE de
/products/attributes (plus de fenêtre dédiée) mais lit/écrit la commerciale
liée (POST ``/products/commercial-references/publication`` conservé).

Couverture :
- GET : la matrice de chaque carte commerciale reflète la politique EXISTANTE
  (cases cochées/décochées), les champs ``sensitive`` sont rendus verrouillés
  (« Toujours interne », jamais un input soumis), et les champs personnalisés
  listés sont ceux APPLICABLES à LA commerciale (union des articles liés :
  global + sous-ensemble parent + l'article lui-même) — pas ceux d'une autre,
  pas les inactifs.
- POST heureux : les DEUX surfaces sont remplacées dans le même POST, la
  relecture est conforme, le journal produit
  ``commercial_reference_publication_updated`` est émis.
- SEC-1 rejoué au niveau HTTP : 3 POST forgés (clé ``commentaire``, clé
  inconnue, ``custom:<id>`` d'une autre commerciale) sont REFUSÉS via TestClient
  et la politique reste STRICTEMENT inchangée en base (message propre, pas de 500).
- Permission : sans ``produits.modifier`` → 403, politique intacte.
- Aperçu (§20) : pour une politique donnée, le panneau « Fiche publique » du
  gabarit == la sortie de ``MirrorSyncService.sheet_publication_plan`` — LE
  résolveur de la sync, comparé clé à clé pour interdire toute divergence.

SQLite en mémoire (marqueur ``unit`` automatique) — même patron TestClient que
``tests/test_public_sheet_governance_preview.py``.
"""

from __future__ import annotations

import importlib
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


def _seed(factory) -> dict:
    """2 utilisateurs + 2 sous-ensembles + 3 références + 5 champs personnalisés.

    Périmètre voulu pour prouver l'applicabilité : la référence A (sous-ensemble
    A) a droit au champ global, au champ du sous-ensemble A et à SON champ ; la
    référence B (même sous-ensemble) n'a pas droit au champ propre de A ; la
    référence C vit dans un AUTRE sous-ensemble et porte son propre champ
    (matière du POST forgé « custom d'une autre référence »). Un champ global
    INACTIF ne doit apparaître nulle part.
    """
    from app.core.security import hash_password
    from app.domain.models import Category, ProductFamily, User
    from app.domain.repositories import ProductFieldRepository, ReferenceRepository

    db = factory()
    try:
        admin = User(
            username="pub_admin",
            password_hash=hash_password("Sup3r-Secret-Pwd!"),
            role="superadmin",
        )
        oper = User(
            username="pub_oper",
            password_hash=hash_password("Sup3r-Secret-Pwd!"),
            role="operateur",  # pas de ``produits.modifier`` (défauts RBAC)
        )
        db.add_all([admin, oper])
        family = ProductFamily(name="Famille Pub")
        db.add(family)
        db.flush()
        cat_a = Category(nom="Sous-ensemble Pub A", family_id=family.id)
        cat_c = Category(nom="Sous-ensemble Pub C", family_id=family.id)
        db.add_all([cat_a, cat_c])
        db.flush()

        refs = ReferenceRepository(db)
        ref_a = refs.add(cat_a.id, "REF-PUB-A", "Désignation A")
        ref_b = refs.add(cat_a.id, "REF-PUB-B", "Désignation B")
        ref_c = refs.add(cat_c.id, "REF-PUB-C", "Désignation C")

        fields = ProductFieldRepository(db)
        f_global = fields.add("Couleur globale", 1, admin)
        f_inactive = fields.add("Ancien champ", 2, admin, is_active=False)
        f_cat_a = fields.add("Poids caisson", 3, admin, category_id=cat_a.id)
        f_ref_a = fields.add("Firmware A", 4, admin, reference_id=ref_a["id"])
        f_ref_c = fields.add("Firmware C", 5, admin, reference_id=ref_c["id"])
        db.commit()
        return {
            "family_id": family.id,
            "category_a_id": cat_a.id,
            "category_c_id": cat_c.id,
            "ref_a_id": ref_a["id"],
            "ref_b_id": ref_b["id"],
            "ref_c_id": ref_c["id"],
            # v1.2.0 : commerciales auto-créées au même code par ``refs.add``.
            "com_a_id": ref_a["commercial_reference_id"],
            "com_b_id": ref_b["commercial_reference_id"],
            "com_c_id": ref_c["commercial_reference_id"],
            "global_field_id": f_global.id,
            "inactive_field_id": f_inactive.id,
            "cat_a_field_id": f_cat_a.id,
            "ref_a_field_id": f_ref_a.id,
            "ref_c_field_id": f_ref_c.id,
        }
    finally:
        db.close()


def _login(client, username: str = "pub_admin"):
    resp = client.post(
        "/api/mobile/login", json={"username": username, "password": "Sup3r-Secret-Pwd!"}
    )
    assert resp.status_code == 200, resp.text


def _csrf(client, path: str = "/admin") -> str:
    page = client.get(path)
    assert page.status_code == 200, page.text
    return re.search(r'name="csrf_token"\s+value="([^"]+)"', page.text).group(1)


def _window_page(client, seed) -> str:
    # Correctif UI v1.2.1 : la matrice vit sur les cartes article de
    # /products/attributes (la fenêtre dédiée a été supprimée).
    page = client.get(
        "/products/attributes",
        params={"product_family_id": seed["family_id"], "category_id": seed["category_a_id"]},
    )
    assert page.status_code == 200, page.text
    return page.text


def _publication_form(html: str, commercial_id: int) -> str:
    """Bloc du formulaire « Publication publique » de LA commerciale demandée."""
    for match in re.finditer(
        r'<form method="post" action="/products/commercial-references/publication".*?</form>',
        html,
        re.DOTALL,
    ):
        if f'name="commercial_id" value="{commercial_id}"' in match.group(0):
            return match.group(0)
    raise AssertionError(
        f"Formulaire de publication introuvable pour la commerciale {commercial_id}."
    )


def _checkbox(form_html: str, input_name: str, key: str) -> str | None:
    match = re.search(
        rf'<input type="checkbox" name="{re.escape(input_name)}\[\]" value="{re.escape(key)}"[^>]*>',
        form_html,
    )
    return match.group(0) if match else None


def _preview_keys(html: str, surface: str, reference_id: int) -> list[str]:
    """Clés ``data-pub-key`` du panneau d'aperçu ``surface`` de LA référence."""
    match = re.search(
        rf'data-pub-preview="{surface}" data-reference="{reference_id}".*?</ul>',
        html,
        re.DOTALL,
    )
    assert match, f"Panneau d'aperçu « {surface} » introuvable pour la référence {reference_id}."
    return re.findall(r'data-pub-key="([^"]+)"', match.group(0))


def _policy(factory, commercial_id: int) -> dict[str, list[str]]:
    from app.domain.repositories import CommercialReferencePublicationRepository

    db = factory()
    try:
        return CommercialReferencePublicationRepository(db).policy(commercial_id)
    finally:
        db.close()


def _set_policy(factory, commercial_id: int, surface: str, keys: list[str]) -> None:
    from app.domain.repositories import CommercialReferencePublicationRepository

    db = factory()
    try:
        CommercialReferencePublicationRepository(db).replace_surface(
            commercial_id, surface, keys, None
        )
        db.commit()
    finally:
        db.close()


def _post_publication(client, seed, commercial_id: int, sheet: list[str], bundle: list[str], *, csrf_path: str = "/admin"):
    return client.post(
        "/products/commercial-references/publication",
        data={
            "csrf_token": _csrf(client, csrf_path),
            "commercial_id": str(commercial_id),
            "sheet_field[]": sheet,
            "bundle_field[]": bundle,
        },
        follow_redirects=False,
    )


# ---------------------------------------------------------------------------
# GET : la matrice reflète la politique, verrouille le sensible, scope les customs
# ---------------------------------------------------------------------------


def test_matrix_reflects_existing_policy(client, factory):
    seed = _seed(factory)
    # Politique explicite : « statut » publié sur la fiche, « client » dans les
    # bundles — ni l'un ni l'autre sur l'autre surface.
    _set_policy(factory, seed["com_a_id"], "product_sheet", ["serial", "statut"])
    _set_policy(factory, seed["com_a_id"], "bundle", ["product_serial", "client"])
    _login(client)

    form = _publication_form(_window_page(client, seed), seed["com_a_id"])
    assert "checked" in _checkbox(form, "sheet_field", "statut")
    assert "checked" not in _checkbox(form, "sheet_field", "date_fab")
    assert "checked" in _checkbox(form, "bundle_field", "client")
    assert "checked" not in _checkbox(form, "bundle_field", "statut")
    # « client » fiche : décoché (interne par défaut, mais COCHABLE — décision PO).
    assert "checked" not in _checkbox(form, "sheet_field", "client")


def test_matrix_locks_sensitive_fields_and_never_submits_them(client, factory):
    seed = _seed(factory)
    _login(client)

    form = _publication_form(_window_page(client, seed), seed["com_a_id"])
    # ``commentaire`` (sensitive, deny-list absolue) : verrou affiché, AUCUN input.
    assert "Toujours interne" in form
    assert _checkbox(form, "sheet_field", "commentaire") is None
    assert _checkbox(form, "bundle_field", "commentaire") is None
    assert 'value="commentaire"' not in form


def test_matrix_lists_only_custom_fields_applicable_to_the_reference(client, factory):
    seed = _seed(factory)
    _login(client)
    html = _window_page(client, seed)

    form_a = _publication_form(html, seed["com_a_id"])
    for field_id in (seed["global_field_id"], seed["cat_a_field_id"], seed["ref_a_field_id"]):
        assert f'value="custom:{field_id}"' in form_a, f"custom:{field_id} attendu sur la référence A"
    # Ni le champ d'une AUTRE référence, ni le champ global inactif.
    assert f'value="custom:{seed["ref_c_field_id"]}"' not in form_a
    assert f'value="custom:{seed["inactive_field_id"]}"' not in form_a

    # La référence B (même sous-ensemble) n'hérite PAS du champ propre à A.
    form_b = _publication_form(html, seed["com_b_id"])
    assert f'value="custom:{seed["ref_a_field_id"]}"' not in form_b
    assert f'value="custom:{seed["global_field_id"]}"' in form_b


# ---------------------------------------------------------------------------
# POST heureux : deux surfaces, relecture conforme, journal produit
# ---------------------------------------------------------------------------


def test_post_replaces_both_surfaces_and_logs(client, factory):
    seed = _seed(factory)
    _login(client)

    sheet = ["serial", "statut", "reference_code", f"custom:{seed['global_field_id']}"]
    bundle = ["product_serial", "date_fab", f"custom:{seed['cat_a_field_id']}"]
    resp = _post_publication(client, seed, seed["com_a_id"], sheet, bundle)
    assert resp.status_code == 303, resp.text

    policy = _policy(factory, seed["com_a_id"])
    assert policy["product_sheet"] == sheet
    assert policy["bundle"] == bundle

    from app.domain.models import ProductLog

    db = factory()
    try:
        actions = [
            row.action
            for row in db.query(ProductLog).order_by(ProductLog.id.asc()).all()
            if row.action == "commercial_reference_publication_updated"
        ]
    finally:
        db.close()
    assert len(actions) == 2  # une entrée par surface remplacée


# ---------------------------------------------------------------------------
# SEC-1 rejoué au niveau HTTP : POST forgés refusés, politique inchangée
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "forged_key_name",
    ["sensitive", "unknown", "foreign_custom"],
)
def test_forged_post_is_refused_and_changes_nothing(client, factory, forged_key_name):
    seed = _seed(factory)
    forged_key = {
        "sensitive": "commentaire",
        "unknown": "mot_de_passe",
        "foreign_custom": f"custom:{seed['ref_c_field_id']}",
    }[forged_key_name]
    _login(client)
    before = _policy(factory, seed["com_a_id"])

    resp = _post_publication(
        client, seed, seed["com_a_id"], ["serial", forged_key], ["product_serial"]
    )
    # Message propre (redirection avec msg), jamais un 500.
    assert resp.status_code == 303, resp.text
    assert "refus" in resp.headers["location"].lower()
    assert _policy(factory, seed["com_a_id"]) == before


def test_forged_bundle_surface_is_refused_atomically_with_sheet(client, factory):
    """La clé forgée côté BUNDLE annule AUSSI le remplacement fiche déjà validé
    (rollback des deux surfaces : le POST est atomique)."""
    seed = _seed(factory)
    _login(client)
    before = _policy(factory, seed["com_a_id"])

    resp = _post_publication(
        client, seed, seed["com_a_id"], ["serial", "statut"], ["product_serial", "commentaire"]
    )
    assert resp.status_code == 303, resp.text
    assert _policy(factory, seed["com_a_id"]) == before


# ---------------------------------------------------------------------------
# Permission : sans produits.modifier → 403, politique intacte
# ---------------------------------------------------------------------------


def test_post_requires_produits_modifier(client, factory):
    seed = _seed(factory)
    _login(client, "pub_oper")
    before = _policy(factory, seed["com_a_id"])

    resp = _post_publication(client, seed, seed["com_a_id"], ["serial", "statut"], ["product_serial"])
    assert resp.status_code == 403, resp.text
    assert _policy(factory, seed["com_a_id"]) == before


def test_get_requires_produits_modifier(client, factory):
    seed = _seed(factory)
    _login(client, "pub_oper")
    page = client.get(
        "/products/attributes",
        params={"product_family_id": seed["family_id"], "category_id": seed["category_a_id"]},
        follow_redirects=False,
    )
    assert page.status_code == 403


# ---------------------------------------------------------------------------
# Aperçu §20 : le panneau fiche == sheet_publication_plan (même résolveur)
# ---------------------------------------------------------------------------


def _expected_sheet_panel_keys(policy_sheet: list[str], applicable_ids: set[int]) -> list[str]:
    """Sortie du RÉSOLVEUR de la sync, projetée dans l'ordre documenté du panneau.

    Toute divergence gabarit ↔ ``sheet_publication_plan`` (liste recalculée à la
    main, clé oubliée, pseudo-clé inventée) casse cette comparaison.
    """
    from app.domain.mirror_sync import MirrorSyncService

    plan = MirrorSyncService.sheet_publication_plan(policy_sheet)
    keys = list(plan["fields"])
    if plan["publish_reference_code"]:
        keys.append("reference_code")
    if plan["publish_reference_designation"]:
        keys.append("reference_designation")
    keys.extend(f"custom:{fid}" for fid in plan["custom_ids"] if fid in applicable_ids)
    if plan["publish_sav_contact"]:
        keys.append("sav_contact")
    if "nameplate_specs" in plan["nameplate_allowed"]:
        keys.append("nameplate_specs")
    return keys


@pytest.mark.parametrize(
    "policy_sheet",
    [
        ["serial", "statut", "client", "reference_code", "sav_contact"],
        ["date_fab", "nameplate_specs", "reference_designation"],  # serial forcé par le résolveur
        ["serial"],
    ],
    ids=["riche", "sans-serial-explicite", "minimale"],
)
def test_sheet_preview_matches_sheet_publication_plan(client, factory, policy_sheet):
    seed = _seed(factory)
    policy = [*policy_sheet, f"custom:{seed['global_field_id']}"]
    _set_policy(factory, seed["com_a_id"], "product_sheet", policy)
    _login(client)

    html = _window_page(client, seed)
    applicable = {seed["global_field_id"], seed["cat_a_field_id"], seed["ref_a_field_id"]}
    assert _preview_keys(html, "sheet", seed["com_a_id"]) == _expected_sheet_panel_keys(
        policy, applicable
    )


def test_bundle_preview_shows_effectively_publishable_keys_with_canonical_order(client, factory):
    seed = _seed(factory)
    # Ordre de politique volontairement mélangé : le panneau suit l'ordre
    # CANONIQUE de PUBLIC_BUNDLE_FIELDS (même construction que visible_fields).
    _set_policy(
        factory,
        seed["com_a_id"],
        "bundle",
        ["client", "product_serial", f"custom:{seed['global_field_id']}", "statut"],
    )
    _login(client)

    html = _window_page(client, seed)
    assert _preview_keys(html, "bundle", seed["com_a_id"]) == [
        "product_serial",
        "statut",
        "client",
        f"custom:{seed['global_field_id']}",
    ]


# ---------------------------------------------------------------------------
# Verrou : la matrice se construit sur la liste blanche serveur, jamais une copie
# ---------------------------------------------------------------------------


def test_matrix_checkable_keys_equal_server_whitelist(client, factory):
    """Chaque clé de la liste blanche serveur a sa case (ou son champ caché
    ``required``) dans le formulaire, et le formulaire n'invente AUCUNE clé fixe
    hors liste blanche — la matrice et ``replace_surface`` ne peuvent pas dériver."""
    from app.domain.repositories import CommercialReferencePublicationRepository

    seed = _seed(factory)
    _login(client)
    form = _publication_form(_window_page(client, seed), seed["com_a_id"])

    for input_name, surface in (("sheet_field", "product_sheet"), ("bundle_field", "bundle")):
        rendered = set(
            re.findall(rf'name="{input_name}\[\]" value="([^"]+)"', form)
        )
        fixed_rendered = {key for key in rendered if not key.startswith("custom:")}
        assert fixed_rendered == CommercialReferencePublicationRepository.publishable_field_keys(
            surface
        )


def test_matrix_pairs_reference_identity_on_single_rows():
    """Suture P3b (merge 1.56.0) : depuis que ``reference_code`` /
    ``reference_designation`` existent aussi côté bundle, la matrice les rend
    sur UNE ligne appariée (cellules fiche ET bundle), jamais deux lignes
    « Référence ». Les pseudo-clés sans équivalent bundle restent N/A."""
    from app.application.catalogue.publication import _matrix_rows

    rows = _matrix_rows(["reference_code"], ["reference_designation"], [])
    by_label: dict[str, list[dict]] = {}
    for row in rows:
        by_label.setdefault(row["label"], []).append(row)

    for key, label in (("reference_code", "Référence"), ("reference_designation", "Désignation")):
        assert len(by_label[label]) == 1, f"deux lignes pour {label!r}"
        row = by_label[label][0]
        assert row["sheet"] is not None and row["sheet"]["key"] == key
        assert row["bundle"] is not None and row["bundle"]["key"] == key
    # État initial : la politique gouverne chaque surface indépendamment.
    assert by_label["Référence"][0]["sheet"]["checked"] is True
    assert by_label["Référence"][0]["bundle"]["checked"] is False
    assert by_label["Désignation"][0]["sheet"]["checked"] is False
    assert by_label["Désignation"][0]["bundle"]["checked"] is True
    # Les pseudo-clés sans clé bundle restent N/A côté bundle.
    assert by_label["Contact SAV"][0]["bundle"] is None
    assert by_label["Plaque signalétique — lignes Conformité"][0]["bundle"] is None
