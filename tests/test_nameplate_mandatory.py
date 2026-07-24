"""Plaque signalétique — flag « affichage obligatoire » gouverné (mission fiche-plaque unique).

Couvre les 3 pièges du brief :
  1. ``_clean_sections`` ne doit PAS effacer le flag ``mandatory`` (round-trip).
  2. l'alerte D4 se lève dans la synchro (``mirror_sync``), jamais depuis l'app publique.
  3. « obligatoire » ne contourne JAMAIS la Sync SQL : ``resolve_sections`` reste
     l'autorité d'affichage (un champ non synchronisé marqué obligatoire NE s'affiche pas).

Plus l'enforcement serveur D3 : un ``reglages.modifier`` sans ``reglages.systeme``
ne peut ni poser/retirer ``mandatory``, ni supprimer une ligne obligatoire.

Tests purs (SQLite en mémoire) — auto-marqués ``unit`` (aucune fixture MariaDB).
"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.domain.models import Base
from app.domain.repositories import NameplateRepository


@pytest.fixture()
def db():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = Session()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


class _User:
    id = 1
    username = "tester"


def _section(title, rows):
    return {"title": title, "rows": rows}


def _row(label, kind, value, mandatory=False):
    return {"label": label, "kind": kind, "value": value, "mandatory": mandatory}


# ── Piège n°1 : _clean_sections préserve le flag mandatory ──────────────────


def test_clean_sections_preserves_mandatory_true():
    cleaned = NameplateRepository._clean_sections(
        [_section("Identité", [_row("Fabricant", "text", "INNLED", mandatory=True)])]
    )
    assert cleaned[0]["rows"][0]["mandatory"] is True


def test_clean_sections_mandatory_defaults_false_when_absent():
    cleaned = NameplateRepository._clean_sections(
        [{"title": "Identité", "rows": [{"label": "Fabricant", "kind": "text", "value": "INNLED"}]}]
    )
    assert cleaned[0]["rows"][0]["mandatory"] is False


def test_set_template_round_trip_keeps_mandatory(db):
    """Le flag survit à set_template → template() (habilité = pas de gel)."""
    repo = NameplateRepository(db)
    repo.set_template(
        {
            "enabled": True,
            "made_in_france": True,
            "sections": [_section("Identité", [_row("Fabricant", "text", "INNLED", mandatory=True)])],
        },
        _User(),
        can_edit_mandatory=True,
    )
    db.commit()
    tpl = NameplateRepository(db).template()
    assert tpl["sections"][0]["rows"][0]["mandatory"] is True


# ── Enforcement D3 : gel de la structure obligatoire pour un non-habilité ────


def _seed_mandatory_identity(db):
    """Gabarit stocké avec le bloc Identité (Fabricant obligatoire)."""
    NameplateRepository(db).set_template(
        {
            "enabled": True,
            "made_in_france": True,
            "sections": [
                _section(
                    "Identité",
                    [
                        _row("Fabricant", "text", "INNLED", mandatory=True),
                        _row("Adresse", "text", "1 rue X", mandatory=False),
                    ],
                )
            ],
        },
        _User(),
        can_edit_mandatory=True,
    )
    db.commit()


def test_non_privileged_cannot_add_mandatory(db):
    repo = NameplateRepository(db)
    repo.set_template(
        {"enabled": True, "made_in_france": True,
         "sections": [_section("Identité", [_row("Fabricant", "text", "INNLED", mandatory=False)])]},
        _User(), can_edit_mandatory=True,
    )
    db.commit()
    # Un non-habilité tente d'AFFIRMER mandatory=True → ignoré.
    repo.set_template(
        {"enabled": True, "made_in_france": True,
         "sections": [_section("Identité", [_row("Fabricant", "text", "INNLED", mandatory=True)])]},
        _User(), can_edit_mandatory=False,
    )
    db.commit()
    tpl = NameplateRepository(db).template()
    assert tpl["sections"][0]["rows"][0]["mandatory"] is False


def test_non_privileged_cannot_remove_mandatory_flag(db):
    _seed_mandatory_identity(db)
    repo = NameplateRepository(db)
    # Resoumet la même ligne en tentant de DÉNOUER l'obligation.
    repo.set_template(
        {"enabled": True, "made_in_france": True,
         "sections": [_section("Identité", [
             _row("Fabricant", "text", "INNLED", mandatory=False),
             _row("Adresse", "text", "1 rue X", mandatory=False),
         ])]},
        _User(), can_edit_mandatory=False,
    )
    db.commit()
    tpl = NameplateRepository(db).template()
    fab = next(r for r in tpl["sections"][0]["rows"] if r["label"] == "Fabricant")
    assert fab["mandatory"] is True  # préservé, malgré la soumission


def test_non_privileged_cannot_delete_mandatory_row(db):
    _seed_mandatory_identity(db)
    repo = NameplateRepository(db)
    # Soumission SANS la ligne Fabricant (tentative de suppression).
    repo.set_template(
        {"enabled": True, "made_in_france": True,
         "sections": [_section("Identité", [_row("Adresse", "text", "1 rue X", mandatory=False)])]},
        _User(), can_edit_mandatory=False,
    )
    db.commit()
    tpl = NameplateRepository(db).template()
    labels = [r["label"] for r in tpl["sections"][0]["rows"]]
    assert "Fabricant" in labels  # réintroduite
    fab = next(r for r in tpl["sections"][0]["rows"] if r["label"] == "Fabricant")
    assert fab["mandatory"] is True


def test_non_privileged_cannot_delete_mandatory_row_via_whole_section(db):
    _seed_mandatory_identity(db)
    repo = NameplateRepository(db)
    # Retrait de TOUTE la section Identité.
    repo.set_template(
        {"enabled": True, "made_in_france": True,
         "sections": [_section("Autre", [_row("Note", "text", "x", mandatory=False)])]},
        _User(), can_edit_mandatory=False,
    )
    db.commit()
    tpl = NameplateRepository(db).template()
    titles = [s["title"] for s in tpl["sections"]]
    assert "Identité" in titles  # section réintroduite pour préserver l'obligation
    identite = next(s for s in tpl["sections"] if s["title"] == "Identité")
    assert any(r["label"] == "Fabricant" and r["mandatory"] for r in identite["rows"])


def test_non_privileged_can_still_edit_non_mandatory_content(db):
    _seed_mandatory_identity(db)
    repo = NameplateRepository(db)
    repo.set_template(
        {"enabled": True, "made_in_france": True,
         "sections": [_section("Identité", [
             _row("Fabricant", "text", "INNLED", mandatory=False),
             _row("Adresse", "text", "2 avenue Y", mandatory=False),  # contenu édité
         ])]},
        _User(), can_edit_mandatory=False,
    )
    db.commit()
    tpl = NameplateRepository(db).template()
    adresse = next(r for r in tpl["sections"][0]["rows"] if r["label"] == "Adresse")
    assert adresse["value"] == "2 avenue Y"  # édition libre du non-obligatoire


def test_privileged_can_remove_mandatory(db):
    _seed_mandatory_identity(db)
    repo = NameplateRepository(db)
    repo.set_template(
        {"enabled": True, "made_in_france": True,
         "sections": [_section("Identité", [
             _row("Fabricant", "text", "INNLED", mandatory=False),
             _row("Adresse", "text", "1 rue X", mandatory=False),
         ])]},
        _User(), can_edit_mandatory=True,  # habilité → peut dénouer
    )
    db.commit()
    tpl = NameplateRepository(db).template()
    fab = next(r for r in tpl["sections"][0]["rows"] if r["label"] == "Fabricant")
    assert fab["mandatory"] is False


# ── Piège n°3 : « obligatoire » ne contourne jamais la Sync SQL ─────────────


def test_resolve_sections_mandatory_field_still_filtered_by_sync():
    """Un champ ``field`` marqué obligatoire mais HORS ``allowed_fields`` reste
    filtré : Sync SQL gagne, ``mandatory`` ne force jamais l'affichage."""
    sections = [
        _section("Identification", [
            _row("Client", "field", "client", mandatory=True),
            _row("N° série", "field", "serial", mandatory=True),
        ])
    ]
    resolved = NameplateRepository.resolve_sections(
        sections, {"client": "Kaiser", "serial": "AA0057"}, [], allowed_fields={"serial"}
    )
    labels = [r["label"] for sec in resolved for r in sec["rows"]]
    assert labels == ["N° série"]  # "client" non synchronisé → absent malgré mandatory


# ── Piège n°2 / D4 : alerte synchro (spy sur record_system_event) ───────────


@pytest.fixture()
def spy_events(monkeypatch):
    calls = []
    import app.domain.mirror_sync as ms

    def _spy(category, message, *, severity="error", metadata=None, dedup_key=None):
        calls.append({"category": category, "message": message, "severity": severity,
                      "metadata": metadata, "dedup_key": dedup_key})

    monkeypatch.setattr(ms, "record_system_event", _spy)
    return calls


def test_alert_raised_for_unsynced_mandatory_field(spy_events):
    from app.domain.mirror_sync import MirrorSyncService

    sections = [_section("Identification", [_row("Client", "field", "client", mandatory=True)])]
    MirrorSyncService._alert_unsynced_mandatory_fields(sections, allowed_fields={"serial"})
    assert len(spy_events) == 1
    call = spy_events[0]
    assert call["category"] == "system"
    assert call["severity"] == "warning"
    assert call["dedup_key"] == "nameplate_mandatory_unsynced|client"
    assert call["metadata"]["field"] == "client"


def test_no_alert_when_mandatory_field_is_synced(spy_events):
    from app.domain.mirror_sync import MirrorSyncService

    sections = [_section("Identification", [_row("N° série", "field", "serial", mandatory=True)])]
    MirrorSyncService._alert_unsynced_mandatory_fields(sections, allowed_fields={"serial"})
    assert spy_events == []


def test_no_alert_for_text_mandatory_row(spy_events):
    from app.domain.mirror_sync import MirrorSyncService

    sections = [_section("Identité", [_row("Fabricant", "text", "INNLED", mandatory=True)])]
    MirrorSyncService._alert_unsynced_mandatory_fields(sections, allowed_fields=set())
    assert spy_events == []


def test_no_alert_for_non_mandatory_unsynced_field(spy_events):
    from app.domain.mirror_sync import MirrorSyncService

    sections = [_section("Identification", [_row("Client", "field", "client", mandatory=False)])]
    MirrorSyncService._alert_unsynced_mandatory_fields(sections, allowed_fields={"serial"})
    assert spy_events == []


def test_alert_deduplicated_once_per_key(spy_events):
    """Même clé obligatoire présente 2× (ex. 2 sections) → une seule alerte."""
    from app.domain.mirror_sync import MirrorSyncService

    sections = [
        _section("A", [_row("Client", "field", "client", mandatory=True)]),
        _section("B", [_row("Client (bis)", "field", "client", mandatory=True)]),
    ]
    MirrorSyncService._alert_unsynced_mandatory_fields(sections, allowed_fields={"serial"})
    assert len(spy_events) == 1
