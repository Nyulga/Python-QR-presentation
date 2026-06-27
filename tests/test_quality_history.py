"""Tests de l'historique des contrôles qualité (audit A27).

Couvre la capture append-only (`_record_history`), la lecture
(`history_for_serial`) et la cascade de suppression (`delete_history` /
`delete_all_history`). SQLite suffit : ce sont des INSERT/SELECT/DELETE simples
(le cœur `upsert`/`reset_for_serial` utilise `mysql_insert`, hors SQLite).
"""

from __future__ import annotations

import pytest

from app.domain.constants import QUALITY_KO, QUALITY_OK, QUALITY_PENDING
from app.domain.models import QualityControl
from app.domain.repositories.quality import QualityControlRepository


@pytest.fixture()
def repo(db_session):
    return QualityControlRepository(db_session)


def _record(repo, serial, *, event="saved", resultat=QUALITY_OK, completed=3, total=3, by="op"):
    repo._record_history(
        serial=serial,
        event=event,
        resultat=resultat,
        controle_visuel=resultat,
        controle_fonctionnel=resultat,
        controle_etiquette=resultat,
        details_json=None,
        current_step=total,
        total_steps=total,
        completed_steps=completed,
        commentaire=None,
        updated_by=by,
    )


def test_history_captures_and_reads_most_recent_first(repo, db_session):
    _record(repo, "AA0001", resultat=QUALITY_KO, completed=1)
    _record(repo, "AA0001", resultat=QUALITY_OK, completed=3)
    db_session.commit()

    history = repo.history_for_serial("AA0001")
    assert len(history) == 2
    # Le plus récent d'abord (l'enregistrement OK).
    assert history[0]["resultat"] == QUALITY_OK
    assert history[0]["resultat_label"] == "Controle OK"
    assert history[1]["resultat"] == QUALITY_KO
    assert all(h["event"] == "saved" for h in history)


def test_history_isolated_by_serial(repo, db_session):
    _record(repo, "AA0001")
    _record(repo, "BB0002")
    db_session.commit()
    assert len(repo.history_for_serial("AA0001")) == 1
    assert len(repo.history_for_serial("BB0002")) == 1
    assert repo.history_for_serial("ZZ9999") == []


def test_reset_event_label_distinct(repo, db_session):
    _record(repo, "AA0001", event="reset", resultat=QUALITY_PENDING)
    db_session.commit()
    history = repo.history_for_serial("AA0001")
    assert history[0]["event"] == "reset"


def test_delete_history_cascades_serial(repo, db_session):
    db_session.add(QualityControl(serial="AA0001", resultat=QUALITY_OK))
    _record(repo, "AA0001")
    _record(repo, "BB0002")
    db_session.commit()

    repo.delete_history(["AA0001"])
    db_session.commit()

    assert repo.history_for_serial("AA0001") == []
    assert len(repo.history_for_serial("BB0002")) == 1
    # La ligne courante du contrôle est aussi supprimée.
    assert repo.find_by_serial("AA0001") is None


def test_delete_all_history_clears_everything(repo, db_session):
    db_session.add(QualityControl(serial="AA0001", resultat=QUALITY_OK))
    _record(repo, "AA0001")
    _record(repo, "BB0002")
    db_session.commit()

    repo.delete_all_history()
    db_session.commit()

    assert repo.history_for_serial("AA0001") == []
    assert repo.history_for_serial("BB0002") == []
    assert repo.find_by_serial("AA0001") is None
