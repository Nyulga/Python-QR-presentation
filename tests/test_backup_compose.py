"""Non-régression sur le durcissement du service ``apsys-backup`` du compose.

Incident NAS 2026-07-22 : ``cap_drop: ALL`` privait root de CAP_DAC_OVERRIDE →
dumps en « Permission denied » silencieux dans /backups et /offsite. Le
correctif réintroduit UNIQUEMENT cette capability sur le SEUL service backup et
ajoute une sonde d'écriture fail-fast. Ces tests verrouillent ce périmètre :
toute capability supplémentaire (ou étendue à un autre service) doit faire
échouer la suite et être justifiée explicitement.
"""

from __future__ import annotations

from pathlib import Path

import yaml

COMPOSE_PATH = Path(__file__).resolve().parents[1] / "docker-compose.yml"


def _services() -> dict:
    with COMPOSE_PATH.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)["services"]


def test_backup_service_keeps_global_hardening() -> None:
    backup = _services()["apsys-backup"]
    assert backup["read_only"] is True
    assert "no-new-privileges:true" in backup["security_opt"]
    assert backup["cap_drop"] == ["ALL"]


def test_backup_service_reintroduces_only_dac_override() -> None:
    backup = _services()["apsys-backup"]
    # DAC_OVERRIDE seul : nécessaire pour écrire dans /backups (volume 100:101)
    # et /offsite (bind mount sans bit d'écriture). Ni CHOWN, ni FOWNER, ni
    # SETUID/SETGID : élargir cette liste = affaiblir le durcissement.
    assert backup.get("cap_add") == ["DAC_OVERRIDE"]


def test_no_other_service_gains_capabilities() -> None:
    for name, service in _services().items():
        if name == "apsys-backup":
            continue
        assert "cap_add" not in service, (
            f"le service {name} ne doit pas réintroduire de capability"
        )


def test_backup_script_fails_fast_when_backups_unwritable() -> None:
    backup = _services()["apsys-backup"]
    script = backup["command"][-1]
    # La sonde doit précéder la boucle : un /backups non inscriptible fait
    # sortir le conteneur (état « Restarting » visible) au lieu d'un échec
    # silencieux répété dans stderr.
    assert "touch /backups/.rw-probe" in script
    assert "exit 1" in script
    assert script.index("touch /backups/.rw-probe") < script.index("while true")


def test_backup_service_mounts_expected_targets() -> None:
    backup = _services()["apsys-backup"]
    volumes = backup["volumes"]
    assert "app-backups:/backups" in volumes
    assert any(v.endswith(":/offsite") for v in volumes)
