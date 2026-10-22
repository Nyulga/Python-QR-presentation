"""Socle « politique de publication par référence » (lot P1) — tests unitaires.

Couverture (brief P1) :
- §17 défauts centralisés : toute référence créée (saisie référentiel via
  ``ReferenceRepository.add``, import catalogue) reçoit EXPLICITEMENT sa
  politique par défaut (lignes en base), depuis LA constante unique
  ``DEFAULT_REFERENCE_PUBLICATION`` ; idempotence de ``create_default_policy``.
- §18 mode sûr : référence None/inconnue → jeu minimal sûr (= la même
  constante) + UN événement système journalisé (spy sur ``record_system_event``,
  même patron que tests/test_nameplate_mandatory.py).
- SEC-1 (socle) : ``replace_surface`` refuse clé ``sensitive`` (``commentaire``),
  clé inconnue, ``custom:<id>`` inexistant / inactif / inapplicable, surface
  inconnue, référence inconnue — et un échec de validation ne modifie RIEN.
- Ordre stable de ``policy()`` ; ``client`` reste cochable (décision PO).
- Verrou anti-dérive : les copies FIGÉES de la migration 0025 (défauts, listes
  blanches sans ``sensitive``) restent cohérentes avec le code canonique —
  même rôle que le test qui verrouille le seed de permissions de 0024.

Le lot P1 ne branche AUCUN consommateur : la preuve de non-régression est la
suite complète existante, verte sans modifier un seul test existant (MIG-1).
"""

from __future__ import annotations

import importlib.util
import pathlib

import pytest

from app.core.security import hash_password
from app.domain.models import Category, ProductFamily, User
from app.domain.repositories import (
    DEFAULT_REFERENCE_PUBLICATION,
    ProductFieldRepository,
    ReferencePublicationRepository,
    ReferenceRepository,
)
from app.domain.repositories import reference_publication as rp_module

_ROOT = pathlib.Path(__file__).resolve().parent.parent


# ── Aides ───────────────────────────────────────────────────────────────────


def _make_user(db) -> User:
    user = User(
        username="admin-p1",
        password_hash=hash_password("Sup3r-Secret-Pwd!"),
        role="admin",
    )
    db.add(user)
    db.flush()
    return user


def _make_catalog(db) -> tuple[int, int]:
    """Une famille + un sous-ensemble ; renvoie ``(family_id, category_id)``."""
    family = ProductFamily(name="Muza")
    db.add(family)
    db.flush()
    category = Category(nom="Caisson Muza", family_id=family.id)
    db.add(category)
    db.flush()
    return family.id, category.id


def _make_reference(db, category_id: int, code: str = "TPN52") -> dict:
    ref = ReferenceRepository(db).add(category_id, code, "Tête T4 CCT")
    assert ref is not None
    return ref


@pytest.fixture()
def spy_system_events(monkeypatch):
    """Capture les événements système du module repository (patron D4)."""
    calls: list[tuple[tuple, dict]] = []
    monkeypatch.setattr(
        rp_module, "record_system_event", lambda *a, **k: calls.append((a, k))
    )
    return calls


# ── §17 : défauts centralisés, création explicite ───────────────────────────


def test_reference_add_creates_default_policy_rows(db_session):
    """v1.2.0 : la politique par défaut (§17) naît sur la COMMERCIALE auto-créée
    au même code — l'article, lui, ne reçoit plus de politique (lecture publique
    abandonnée côté article)."""
    from app.domain.repositories import (
        CommercialReferencePublicationRepository,
        CommercialReferenceRepository,
    )

    _, category_id = _make_catalog(db_session)
    ref = _make_reference(db_session, category_id)

    commercial = CommercialReferenceRepository(db_session).by_code("TPN52")
    assert commercial is not None
    assert ref["commercial_reference_id"] == commercial["id"]
    policy = CommercialReferencePublicationRepository(db_session).policy(commercial["id"])
    assert policy == {
        "product_sheet": list(DEFAULT_REFERENCE_PUBLICATION["product_sheet"]),
        "bundle": list(DEFAULT_REFERENCE_PUBLICATION["bundle"]),
    }
    # L'article n'a plus de politique propre : aucune ligne article créée.
    assert ReferencePublicationRepository(db_session).policy(ref["id"]) == {
        "product_sheet": [],
        "bundle": [],
    }


def test_catalog_import_creates_default_policy_rows(db_session):
    from app.application.catalogue.references_import import importer_references_catalogue
    from app.domain.repositories import (
        CommercialReferencePublicationRepository,
        CommercialReferenceRepository,
    )

    _, category_id = _make_catalog(db_session)
    user = _make_user(db_session)
    summary = importer_references_catalogue(
        db_session,
        user,
        [{"sous_ensemble": "Caisson Muza", "reference": "IMP01", "designation": "Import"}],
    )
    assert [row["code"] for row in summary["created"]] == ["IMP01"]

    # v1.2.0 : l'import auto-crée la commerciale au même code ; les défauts §17
    # sont posés sur ELLE (les surfaces publiques lisent la commerciale).
    commercial = CommercialReferenceRepository(db_session).by_code("IMP01")
    assert commercial is not None
    policy = CommercialReferencePublicationRepository(db_session).policy(commercial["id"])
    assert policy["product_sheet"] == list(DEFAULT_REFERENCE_PUBLICATION["product_sheet"])
    assert policy["bundle"] == list(DEFAULT_REFERENCE_PUBLICATION["bundle"])


def test_create_default_policy_is_idempotent_and_preserves_extras(db_session):
    _, category_id = _make_catalog(db_session)
    ref = _make_reference(db_session, category_id)
    repo = ReferencePublicationRepository(db_session)

    repo.replace_surface(ref["id"], "bundle", ["product_serial", "statut"], None)
    repo.create_default_policy(ref["id"])  # rejouée après édition manuelle

    policy = repo.policy(ref["id"])
    # Pas de doublon sur la fiche, et l'ajout manuel « statut » du bundle survit.
    assert policy["product_sheet"] == list(DEFAULT_REFERENCE_PUBLICATION["product_sheet"])
    assert set(policy["bundle"]) == set(DEFAULT_REFERENCE_PUBLICATION["bundle"]) | {"statut"}


def test_default_keys_are_accepted_by_the_server_whitelist(db_session):
    """LA constante des défauts doit rester un sous-ensemble de la liste blanche."""
    _, category_id = _make_catalog(db_session)
    ref = _make_reference(db_session, category_id)
    repo = ReferencePublicationRepository(db_session)
    for surface, keys in DEFAULT_REFERENCE_PUBLICATION.items():
        assert repo.replace_surface(ref["id"], surface, list(keys), None) == list(keys)


# ── §18 : mode sûr ──────────────────────────────────────────────────────────


@pytest.mark.parametrize("unknown", [None, 0, 999_999])
def test_allowed_fields_unknown_reference_returns_safe_minimum(
    db_session, spy_system_events, unknown
):
    repo = ReferencePublicationRepository(db_session)
    allowed = repo.allowed_fields(unknown, "product_sheet")
    assert allowed == set(DEFAULT_REFERENCE_PUBLICATION["product_sheet"])
    assert len(spy_system_events) == 1
    args, kwargs = spy_system_events[0]
    assert args[0] == "system"
    assert kwargs["severity"] == "warning"
    assert kwargs["dedup_key"] == "reference_publication_unknown|product_sheet"


def test_allowed_fields_known_reference_reads_rows_without_event(
    db_session, spy_system_events
):
    _, category_id = _make_catalog(db_session)
    ref = _make_reference(db_session, category_id)
    repo = ReferencePublicationRepository(db_session)
    repo.replace_surface(ref["id"], "bundle", ["product_serial", "date_fab"], None)

    assert repo.allowed_fields(ref["id"], "bundle") == {"product_serial", "date_fab"}
    assert spy_system_events == []


def test_allowed_fields_unknown_surface_raises(db_session):
    with pytest.raises(ValueError):
        ReferencePublicationRepository(db_session).allowed_fields(1, "delivery_note")


# ── SEC-1 : liste blanche serveur, atomicité ────────────────────────────────


def test_replace_surface_rejects_sensitive_unknown_and_bad_surface(db_session):
    _, category_id = _make_catalog(db_session)
    ref = _make_reference(db_session, category_id)
    repo = ReferencePublicationRepository(db_session)

    # ``commentaire`` est ``sensitive`` sur les DEUX surfaces : deny-list absolue.
    with pytest.raises(ValueError, match="commentaire"):
        repo.replace_surface(ref["id"], "product_sheet", ["serial", "commentaire"], None)
    with pytest.raises(ValueError, match="commentaire"):
        repo.replace_surface(ref["id"], "bundle", ["product_serial", "commentaire"], None)
    with pytest.raises(ValueError, match="mot_de_passe"):
        repo.replace_surface(ref["id"], "product_sheet", ["mot_de_passe"], None)
    # Une clé fiche n'est pas une clé bundle (listes par surface).
    # NB lot P3b : ``reference_code`` (l'ex-exemple ici) est DEVENUE une clé
    # bundle légitime — ``sav_contact`` reste propre à la fiche.
    with pytest.raises(ValueError, match="sav_contact"):
        repo.replace_surface(ref["id"], "bundle", ["sav_contact"], None)
    with pytest.raises(ValueError, match="Surface"):
        repo.replace_surface(ref["id"], "plaque", ["serial"], None)
    with pytest.raises(ValueError, match="Référence inconnue"):
        repo.replace_surface(999_999, "product_sheet", ["serial"], None)


def test_replace_surface_accepts_client_and_pseudo_keys(db_session):
    """Décision PO : ``client`` reste cochable ; pseudo-clés fiche acceptées."""
    _, category_id = _make_catalog(db_session)
    ref = _make_reference(db_session, category_id)
    repo = ReferencePublicationRepository(db_session)
    keys = ["serial", "client", "sav_contact", "nameplate_specs"]
    assert repo.replace_surface(ref["id"], "product_sheet", keys, None) == keys
    assert repo.replace_surface(ref["id"], "bundle", ["product_serial", "client"], None) == [
        "product_serial",
        "client",
    ]


def test_replace_surface_validates_custom_field_scope(db_session):
    """``custom:<id>`` : existant, actif ET applicable (global / sous-ensemble
    parent / référence elle-même) — résolution de ``ProductFieldRepository``."""
    _, category_id = _make_catalog(db_session)
    other_family = ProductFamily(name="Autre")
    db_session.add(other_family)
    db_session.flush()
    other_category = Category(nom="Autre caisson", family_id=other_family.id)
    db_session.add(other_category)
    db_session.flush()

    ref = _make_reference(db_session, category_id)
    other_ref = _make_reference(db_session, other_category.id, code="AUTRE1")

    user = _make_user(db_session)
    fields = ProductFieldRepository(db_session)
    global_field = fields.add("Couleur", 1, user)
    inactive_field = fields.add("Ancien champ", 2, user, is_active=False)
    category_field = fields.add("Poids caisson", 3, user, category_id=category_id)
    reference_field = fields.add("Firmware", 4, user, reference_id=ref["id"])
    foreign_field = fields.add("Hors périmètre", 5, user, category_id=other_category.id)
    other_ref_field = fields.add("Autre firmware", 6, user, reference_id=other_ref["id"])
    db_session.flush()

    repo = ReferencePublicationRepository(db_session)
    accepted = [
        "serial",
        f"custom:{global_field.id}",
        f"custom:{category_field.id}",
        f"custom:{reference_field.id}",
    ]
    assert repo.replace_surface(ref["id"], "product_sheet", accepted, None) == accepted

    for bad in (
        "custom:999999",  # inexistant
        f"custom:{inactive_field.id}",  # inactif
        f"custom:{foreign_field.id}",  # sous-ensemble d'une autre référence
        f"custom:{other_ref_field.id}",  # scopé sur une AUTRE référence
        "custom:abc",  # malformée
    ):
        with pytest.raises(ValueError):
            repo.replace_surface(ref["id"], "product_sheet", ["serial", bad], None)


def test_replace_surface_failed_validation_changes_nothing(db_session):
    _, category_id = _make_catalog(db_session)
    ref = _make_reference(db_session, category_id)
    repo = ReferencePublicationRepository(db_session)
    before = repo.policy(ref["id"])

    with pytest.raises(ValueError):
        repo.replace_surface(ref["id"], "product_sheet", ["serial", "commentaire"], None)

    assert repo.policy(ref["id"]) == before


def test_replace_surface_replaces_atomically_and_keeps_order(db_session):
    _, category_id = _make_catalog(db_session)
    ref = _make_reference(db_session, category_id)
    repo = ReferencePublicationRepository(db_session)

    # v1.2.0 : l'article naît SANS politique (les défauts vivent sur la
    # commerciale) — on en pose une sur le bundle pour vérifier l'isolation.
    repo.replace_surface(ref["id"], "bundle", list(DEFAULT_REFERENCE_PUBLICATION["bundle"]), None)
    first = ["statut", "serial", "date_fab"]
    assert repo.replace_surface(ref["id"], "product_sheet", first, None) == first
    assert repo.policy(ref["id"])["product_sheet"] == first
    # Le bundle (autre surface) n'est pas touché par le remplacement de la fiche.
    assert repo.policy(ref["id"])["bundle"] == list(DEFAULT_REFERENCE_PUBLICATION["bundle"])

    second = ["serial", "quality_resultat"]
    assert repo.replace_surface(ref["id"], "product_sheet", second, None) == second
    assert repo.policy(ref["id"])["product_sheet"] == second


def test_replace_surface_deduplicates_and_strips(db_session):
    _, category_id = _make_catalog(db_session)
    ref = _make_reference(db_session, category_id)
    repo = ReferencePublicationRepository(db_session)
    cleaned = repo.replace_surface(
        ref["id"], "product_sheet", [" serial ", "serial", "", "statut"], None
    )
    assert cleaned == ["serial", "statut"]


# ── Verrou anti-dérive : copies figées de la migration 0025 ─────────────────


def _load_migration_0025():
    path = _ROOT / "alembic" / "versions" / "0025_reference_publication.py"
    spec = importlib.util.spec_from_file_location("migration_0025", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ÉTAT AU MOMENT DE 0025 (lot P1), FIGÉ EN LITTÉRAUX DE TEST — décision
# consciente du lot P5. Ce verrou comparait les copies de la migration au code
# VIVANT (défauts globaux + listes blanches). Or le lot P5 retire ``fields`` et
# ``bundle_fields`` des défauts globaux (l'autorité est passée aux politiques
# par référence, lots P2/P3) : le code vivant ne peut plus servir de référence.
# La migration 0025 est ÉCRITE et rejouable : ce qu'elle attendait ne changera
# plus jamais — on le fige donc ici, en littéraux, hors de portée de toute
# évolution future du code applicatif. Si une liste blanche vivante doit
# évoluer (ex. nouvelles clés bundle), c'est une NOUVELLE migration de données
# qui portera ses propres copies, pas une réécriture de 0025.
_FROZEN_0025_DEFAULT_FIELDS = ["serial", "product_family", "sous_ensemble", "statut"]
_FROZEN_0025_DEFAULT_BUNDLE_FIELDS = [
    "product_serial",
    "product_family",
    "sous_ensemble",
    "ordre_fabrication",
    "statut",
    "emplacement",
    "date_fab",
]
# Listes blanches (clés NON sensibles) telles que 0025 les connaissait :
# PUBLIC_FIELDS / PUBLIC_BUNDLE_FIELDS du lot P1, moins ``commentaire``
# (sensitive) dans les deux cas.
_FROZEN_0025_SHEET_ALLOWED = {
    "serial",
    "product_family",
    "sous_ensemble",
    "statut",
    "client",
    "date_fab",
    "created_at",
    "updated_at",
    "quality_resultat",
    "quality_progress",
    "quality_updated_at",
}
_FROZEN_0025_BUNDLE_ALLOWED = {
    "product_serial",
    "product_family",
    "sous_ensemble",
    "ordre_fabrication",
    "statut",
    "emplacement",
    "client",
    "date_fab",
    "quality_resultat",
    "quality_progress",
    "quality_updated_at",
}


def test_migration_frozen_lists_match_canonical_code():
    """Les copies FIGÉES de 0025 restent ce que 0025 a réellement rejoué.

    Même rôle que le verrou seed↔registre de la migration 0024, mais la
    référence est désormais un JEU DE LITTÉRAUX DE TEST (bloc ci-dessus) et
    plus le code vivant : toute retouche des copies de la migration 0025 casse
    ici et force une décision consciente.
    """
    migration = _load_migration_0025()

    assert list(migration._DEFAULT_FIELDS) == _FROZEN_0025_DEFAULT_FIELDS
    assert list(migration._DEFAULT_BUNDLE_FIELDS) == _FROZEN_0025_DEFAULT_BUNDLE_FIELDS
    assert set(migration._SHEET_ALLOWED) == _FROZEN_0025_SHEET_ALLOWED
    assert set(migration._BUNDLE_ALLOWED) == _FROZEN_0025_BUNDLE_ALLOWED

    # Delta P3b (réconcilié au merge 1.57.0) : ``reference_code`` /
    # ``reference_designation`` sont nées APRÈS 0025 — le code vivant côté
    # bundle = état figé 0025 + ces clés. Toute NOUVELLE clé canonique s'ajoute
    # ici EN CONSCIENCE (jamais en retouchant 0025). Ces clés post-0025
    # n'existent dans AUCUNE politique migrée : publication par cochage
    # explicite seul (défense en profondeur au test suivant).
    from app.domain.mirror_sync import MirrorSyncService

    post_0025_bundle_keys = {"reference_code", "reference_designation"}  # lot P3b
    assert {
        key
        for key, meta in MirrorSyncService.PUBLIC_BUNDLE_FIELDS.items()
        if not meta.get("sensitive")
    } == _FROZEN_0025_BUNDLE_ALLOWED | post_0025_bundle_keys


def test_migration_0025_ne_reprend_jamais_les_cles_post_0025():
    """Reprise 0025 (lot P3b) : même si une config ``bundle_fields`` contenait
    les clés post-0025 (impossible historiquement, défense en profondeur), le
    filtrage figé de la migration ne les reprendrait JAMAIS dans une politique
    migrée — elles n'arrivent que par cochage explicite via le repository P1."""
    migration = _load_migration_0025()

    keys = migration._clean_selected(
        ["product_serial", "reference_code", "reference_designation", "statut"],
        migration._BUNDLE_ALLOWED,
        "product_serial",
        migration._DEFAULT_BUNDLE_FIELDS,
    )
    assert keys == ["product_serial", "statut"]


def test_migration_head_is_0026():
    from app.core import schema_validation as sv

    assert sv._script_head(_ROOT / "alembic") == "0026_commercial_references"
