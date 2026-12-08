"""Reprise du service ``apsys-backup`` après un cycle en échec (ticket #96).

Le script réel du compose (dernière entrée de ``command``) est extrait du YAML,
dé-échappé comme le fait compose (``$$`` → ``$``), ses chemins ``/backups`` et
``/offsite`` redirigés vers ``tmp_path``, puis exécuté par ``bash``. Deux stubs
placés en tête de PATH remplacent les outils externes :

- ``mariadb-dump`` échoue tant qu'un compteur fichier n'a pas atteint N, puis
  écrit un SQL factice ;
- ``sleep`` journalise la durée demandée et termine la boucle (``kill -TERM
  $PPID``) au K-ième appel.

On observe un effet : la suite des attentes réellement demandées et le dump
principal produit, pas le texte du script.
"""

from __future__ import annotations

import gzip
import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

COMPOSE_PATH = Path(__file__).resolve().parents[1] / "docker-compose.yml"

_DUMP_STUB = """#!/usr/bin/env bash
# Stub mariadb-dump : échoue les {fail_count} premiers appels, puis réussit.
n=$(cat "{state}/dump_calls" 2>/dev/null || echo 0)
n=$((n+1))
echo "$n" > "{state}/dump_calls"
if [ "$n" -le {fail_count} ]; then
  echo "ERROR 2002 (HY000): Can't connect to server on 'db' (115)" >&2
  exit 2
fi
echo "-- dump factice $n"
echo "CREATE TABLE t (id INT);"
"""

_SLEEP_STUB = """#!/usr/bin/env bash
# Stub sleep : journalise la durée, arrête la boucle au {stop_after}-ième appel.
echo "$1" >> "{state}/sleeps"
n=$(wc -l < "{state}/sleeps")
if [ "$n" -ge {stop_after} ]; then
  kill -TERM $PPID
fi
exit 0
"""


def _posix(path: Path) -> str:
    return path.as_posix()


def _backup_script() -> str:
    with COMPOSE_PATH.open(encoding="utf-8") as fh:
        services = yaml.safe_load(fh)["services"]
    script = services["apsys-backup"]["command"][-1]
    # Compose interpole `$$` en `$` avant de passer le script à bash.
    return script.replace("$$", "$")


def _write_stub(bin_dir: Path, name: str, content: str) -> None:
    stub = bin_dir / name
    stub.write_text(content, encoding="utf-8", newline="\n")
    stub.chmod(0o755)


def _run_backup_loop(tmp_path: Path, *, fail_count: int, stop_after: int) -> tuple[list[str], Path]:
    bash = shutil.which("bash")
    if bash is None:  # pragma: no cover - environnement sans bash
        pytest.fail("bash introuvable : le harnais exige bash sur le PATH")

    backups = tmp_path / "backups"
    offsite = tmp_path / "offsite"
    state = tmp_path / "state"
    bin_dir = tmp_path / "bin"
    for d in (backups, offsite, state, bin_dir):
        d.mkdir()

    _write_stub(
        bin_dir,
        "mariadb-dump",
        _DUMP_STUB.format(state=_posix(state), fail_count=fail_count),
    )
    _write_stub(
        bin_dir,
        "sleep",
        _SLEEP_STUB.format(state=_posix(state), stop_after=stop_after),
    )

    script = (
        _backup_script()
        .replace("/backups", _posix(backups))
        .replace("/offsite", _posix(offsite))
    )
    script_file = tmp_path / "backup.sh"
    script_file.write_text(script, encoding="utf-8", newline="\n")

    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith("MYSQL_")
    }
    env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
    env["MYSQL_USER"] = "backup"
    env["MYSQL_PASSWORD"] = "secret-de-test"
    env["MYSQL_DATABASE"] = "apsys_qr"

    subprocess.run(
        [bash, _posix(script_file)],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        timeout=120,
        check=False,
    )

    sleeps_file = state / "sleeps"
    sleeps = sleeps_file.read_text(encoding="utf-8").split() if sleeps_file.exists() else []
    return sleeps, backups


def test_ac1_cycle_en_echec_retente_apres_300s(tmp_path: Path) -> None:
    """AC1 — Un cycle en échec est suivi d'une nouvelle tentative après 300 s ;
    le cycle suivant réussi produit le dump principal puis reprend l'attente de 24 h."""
    sleeps, backups = _run_backup_loop(tmp_path, fail_count=1, stop_after=2)

    assert sleeps == ["300", "86400"]

    dumps = sorted(backups.glob("main-*.sql.gz"))
    assert len(dumps) == 1
    with gzip.open(dumps[0], "rt", encoding="utf-8") as fh:
        assert "CREATE TABLE t" in fh.read()


@pytest.mark.slow  # ~10 s : 13 cycles du script sous bash
def test_ac2_retentatives_bornees_a_12(tmp_path: Path) -> None:
    """AC2 — Après 12 échecs consécutifs, la boucle reprend l'attente de 24 h ;
    le compteur repart ensuite de zéro pour l'incident suivant."""
    sleeps, backups = _run_backup_loop(tmp_path, fail_count=10_000, stop_after=13)

    # 12 cycles en échec : 11 attentes courtes entre eux, puis 24 h après le 12e.
    # Le 13e cycle (encore en échec) relance une attente courte : compteur remis à zéro.
    assert sleeps == ["300"] * 11 + ["86400", "300"]
    assert list(backups.glob("main-*.sql.gz")) == []
