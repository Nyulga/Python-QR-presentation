"""Lecture GROUPÉE des politiques de publication (lot P3) — tests unitaires.

``allowed_fields_by_reference`` est l'API « par lot » des consommateurs de la
sync miroir (bundles P3, fiches P2) : deux requêtes quel que soit le nombre de
références, sémantique STRICTEMENT alignée sur ``allowed_fields`` (unitaire) —
id inconnu → jeu minimal sûr §18 + événement système ; référence existante sans
ligne pour la surface → ensemble vide (tout interne).
"""

from __future__ import annotations

import pytest

from app.domain.models import Category, ProductFamily
from app.domain.repositories import (
    DEFAULT_REFERENCE_PUBLICATION,
    ReferencePublicationRepository,
    ReferenceRepository,
)
from app.domain.repositories import reference_publication as rp_module


def _make_catalog(db) -> tuple[int, int]:
    family = ProductFamily(name="Muza")
    db.add(family)
    db.flush()
    category = Category(nom="Caisson Muza", family_id=family.id)
    db.add(category)
    db.flush()
    return family.id, category.id


def _make_reference(db, category_id: int, code: str) -> dict:
    ref = ReferenceRepository(db).add(category_id, code, f"Désignation {code}")
    assert ref is not None
    return ref


@pytest.fixture()
def spy_system_events(monkeypatch):
    """Capture les événements système du module repository (patron P1)."""
    calls: list[tuple[tuple, dict]] = []
    monkeypatch.setattr(
        rp_module, "record_system_event", lambda *a, **k: calls.append((a, k))
    )
    return calls


def test_batch_aligne_sur_l_unitaire(db_session):
    """Trois références, trois situations : politique posée, politique vidée
    (tout interne), défauts de création — le lot rend EXACTEMENT ce que
    l'unitaire rend pour chacune."""
    _, category_id = _make_catalog(db_session)
    repo = ReferencePublicationRepository(db_session)
    ref_a = _make_reference(db_session, category_id, "REF-A")
    ref_b = _make_reference(db_session, category_id, "REF-B")
    ref_c = _make_reference(db_session, category_id, "REF-C")
    repo.replace_surface(ref_a["id"], "bundle", ["product_serial", "statut"], None)
    repo.replace_surface(ref_b["id"], "bundle", [], None)
    # v1.2.0 : la création d'un ARTICLE ne pose plus de politique article (les
    # défauts §17 naissent sur la COMMERCIALE) — la 3e situation « défauts »
    # est posée explicitement pour garder la couverture du repo de base.
    repo.create_default_policy(ref_c["id"])

    result = repo.allowed_fields_by_reference(
        [ref_a["id"], ref_b["id"], ref_c["id"]], "bundle"
    )

    assert result == {
        ref_a["id"]: {"product_serial", "statut"},
        ref_b["id"]: set(),
        ref_c["id"]: set(DEFAULT_REFERENCE_PUBLICATION["bundle"]),
    }
    for ref in (ref_a, ref_b, ref_c):
        assert result[ref["id"]] == repo.allowed_fields(ref["id"], "bundle")


def test_batch_id_inconnu_jeu_minimal_sur_et_journal(db_session, spy_system_events):
    """§18 : un id inconnu dans le lot → jeu minimal sûr + UN événement système
    (même ``dedup_key`` que le chemin unitaire, ids fautifs en métadonnées)."""
    _, category_id = _make_catalog(db_session)
    repo = ReferencePublicationRepository(db_session)
    ref = _make_reference(db_session, category_id, "REF-A")
    # v1.2.0 : défauts posés explicitement (ils naissent sur la COMMERCIALE à
    # la création — le repo article reste testé pour lui-même).
    repo.create_default_policy(ref["id"])

    result = repo.allowed_fields_by_reference([ref["id"], 99_999], "bundle")

    assert result[99_999] == set(DEFAULT_REFERENCE_PUBLICATION["bundle"])
    assert result[ref["id"]] == set(DEFAULT_REFERENCE_PUBLICATION["bundle"])
    assert len(spy_system_events) == 1
    _args, kwargs = spy_system_events[0]
    assert kwargs["dedup_key"] == "reference_publication_unknown|bundle"
    assert kwargs["metadata"]["reference_ids"] == [99_999]


def test_batch_ignore_les_ids_nuls_et_entree_vide(db_session, spy_system_events):
    """None/0 sont ignorés (l'appelant les gère via ``allowed_fields(None, …)``)
    et une entrée vide ne déclenche NI requête NI journal."""
    repo = ReferencePublicationRepository(db_session)

    assert repo.allowed_fields_by_reference([], "bundle") == {}
    assert repo.allowed_fields_by_reference([None, 0], "bundle") == {}
    assert spy_system_events == []


def test_batch_refuse_une_surface_inconnue(db_session):
    repo = ReferencePublicationRepository(db_session)
    with pytest.raises(ValueError):
        repo.allowed_fields_by_reference([1], "plaquette")
