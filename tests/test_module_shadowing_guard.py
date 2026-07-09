"""Garde-fou : aucun module ``X.py`` ne doit coexister avec un paquet ``X/``.

Quand un module et un paquet portent le même nom, Python importe TOUJOURS le
paquet : le module homonyme devient du code mort silencieux. C'est ce
shadowing (``app/api/routes/mobile.py`` face au paquet ``mobile/``) qui a
avalé le menu déroulant clients de l'API mobile en v2.63.0 — la feature était
codée dans le fichier jamais chargé.
"""

from __future__ import annotations

from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1] / "app"


def test_aucun_module_shadowe_par_un_paquet_homonyme():
    """Échoue si un ``X.py`` coexiste avec un paquet ``X/`` sous ``app/``."""
    conflits = sorted(
        init.parent.with_suffix(".py").relative_to(APP_DIR.parent).as_posix()
        for init in APP_DIR.rglob("__init__.py")
        if init.parent.with_suffix(".py").is_file()
    )
    assert conflits == [], (
        "Modules Python shadowés par un paquet homonyme (code mort, jamais importé) : "
        + ", ".join(conflits)
    )
