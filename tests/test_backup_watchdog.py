"""Watchdog de fraîcheur des sauvegardes (``app.main._check_backup_freshness``).

Instrumentation ajoutée après l'incident NAS 2026-07-22 (dumps en « Permission
denied » silencieux) : si le dump principal le plus récent manque ou dépasse
``backup_watchdog_max_age_hours``, un événement système catégorie ``backup``
est journalisé. Les tests exercent la fonction de contrôle pure ; la boucle
asynchrone n'est qu'un ordonnanceur trivial autour d'elle.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from app import main


@pytest.fixture
def events(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str, dict]]:
    """Capture les appels à record_system_event sans toucher la base."""

    captured: list[tuple[str, str, dict]] = []

    def _capture(category: str, message: str, **kwargs) -> None:
        captured.append((category, message, kwargs))

    monkeypatch.setattr(main, "record_system_event", _capture)
    return captured


def _configure(
    monkeypatch: pytest.MonkeyPatch, backup_dir: Path | str, max_age_hours: float
) -> None:
    monkeypatch.setattr(main.settings, "backup_dir", str(backup_dir))
    monkeypatch.setattr(
        main.settings, "backup_watchdog_max_age_hours", max_age_hours
    )


def test_missing_directory_is_silent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, events: list
) -> None:
    # Hors conteneur (dev, tests) le volume app-backups n'est pas monté.
    _configure(monkeypatch, tmp_path / "absent", 26.0)
    assert main._check_backup_freshness() is False
    assert events == []


def test_disabled_watchdog_is_silent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, events: list
) -> None:
    _configure(monkeypatch, tmp_path, 0.0)
    assert main._check_backup_freshness() is False
    assert events == []


def test_fresh_dump_is_silent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, events: list
) -> None:
    _configure(monkeypatch, tmp_path, 26.0)
    (tmp_path / "main-20260722-0300.sql.gz").write_bytes(b"dump")
    assert main._check_backup_freshness() is False
    assert events == []


def test_no_dump_at_all_records_backup_event(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, events: list
) -> None:
    _configure(monkeypatch, tmp_path, 26.0)
    # Les autres dumps ne comptent pas : main-*.sql.gz est le sentinel
    # (toujours actif, contrairement aux bases optionnelles).
    (tmp_path / "archive-20260722-0300.sql.gz").write_bytes(b"dump")
    assert main._check_backup_freshness() is True
    assert len(events) == 1
    category, message, _ = events[0]
    assert category == "backup"
    assert "main-*.sql.gz" in message


def test_stale_dump_records_backup_event(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, events: list
) -> None:
    _configure(monkeypatch, tmp_path, 26.0)
    stale = tmp_path / "main-20260720-0300.sql.gz"
    stale.write_bytes(b"dump")
    two_days_ago = time.time() - 48 * 3600
    os.utime(stale, (two_days_ago, two_days_ago))
    assert main._check_backup_freshness() is True
    category, message, kwargs = events[0]
    assert category == "backup"
    assert "26" in message
    assert kwargs["metadata"]["age_hours"] >= 47.0


def test_newest_dump_wins_over_stale_ones(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, events: list
) -> None:
    _configure(monkeypatch, tmp_path, 26.0)
    stale = tmp_path / "main-20260720-0300.sql.gz"
    stale.write_bytes(b"dump")
    two_days_ago = time.time() - 48 * 3600
    os.utime(stale, (two_days_ago, two_days_ago))
    (tmp_path / "main-20260722-0300.sql.gz").write_bytes(b"dump")
    assert main._check_backup_freshness() is False
    assert events == []
