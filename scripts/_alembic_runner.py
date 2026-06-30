"""Socle commun aux runners Alembic (base PRINCIPALE & MIROIR).

Factorise ce qui est IDENTIQUE entre ``db_migrate.py`` et ``mirror_migrate.py``
(argparse, build de ``Config``, dispatch current/history/upgrade/stamp, gestion
d'erreur). Seul ce qui DIFFÈRE reste paramétré par l'appelant :
- ``noun`` : libellé des messages ("" pour le principal, "miroir " pour le miroir) ;
- ``script_location`` : dossier de révisions (``alembic/`` ou ``alembic/mirror/``) ;
- ``special`` : actions hors ``command.*`` (validate-schema, seed-reference-data) ;
- ``require_target`` : garde optionnelle (« base configurée ? »).

Le comportement et les messages sont strictement ceux des deux runners d'origine.
Ce module n'est pas un point d'entrée : il est importé par les runners (qui ont
déjà ajouté la racine projet à ``sys.path``).
"""

from __future__ import annotations

import argparse
import pathlib
import sys
from collections.abc import Callable

from alembic import command
from alembic.config import Config

# Racine du projet = parent de scripts/ ; alembic.ini y vit.
_PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
_ALEMBIC_INI = _PROJECT_ROOT / "alembic.ini"

# Action « spéciale » : nom CLI -> fonction renvoyant un code de sortie. Sert aux
# actions qui ne passent pas par ``command.*`` (validation lecture seule, seed).
SpecialAction = Callable[[], int]


def _config(script_location: pathlib.Path) -> Config:
    """Construit la Config Alembic en forçant le dossier de révisions cible.

    ``script_location`` est imposé ici (et non lu d'``alembic.ini``) pour viser
    soit ``alembic/`` (principal) soit ``alembic/mirror/`` (miroir).
    """
    if not _ALEMBIC_INI.is_file():
        raise FileNotFoundError(f"alembic.ini introuvable : {_ALEMBIC_INI}")
    cfg = Config(str(_ALEMBIC_INI))
    cfg.set_main_option("script_location", str(script_location))
    return cfg


def run(
    argv: list[str] | None,
    *,
    noun: str,
    script_location: pathlib.Path,
    description: str,
    action_help: str,
    special: dict[str, SpecialAction] | None = None,
    require_target: Callable[[], bool] | None = None,
    require_target_msg: str = "",
) -> int:
    """Boucle CLI commune des runners de migration. Renvoie un code de sortie (0 = OK)."""
    special = special or {}

    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "action",
        choices=["current", "history", "upgrade", "stamp", *special],
        help=action_help,
    )
    parser.add_argument(
        "--revision",
        default="head",
        help="Cible pour upgrade/stamp (défaut : head).",
    )
    args = parser.parse_args(argv)

    # Garde optionnelle (ex. base miroir non configurée). ``history`` lit seulement
    # les fichiers de révision (pas de base) : toujours autorisé.
    if require_target is not None and args.action != "history" and not require_target():
        print(require_target_msg.format(action=args.action), file=sys.stderr)
        return 1

    # Actions spéciales : déléguées à un module dédié (validation / seed).
    if args.action in special:
        return special[args.action]()

    try:
        cfg = _config(script_location)
        if args.action == "current":
            command.current(cfg, verbose=True)
        elif args.action == "history":
            command.history(cfg, verbose=True)
        elif args.action == "upgrade":
            command.upgrade(cfg, args.revision)
            print(f"Migrations {noun}appliquées jusqu'à : {args.revision}")
        elif args.action == "stamp":
            command.stamp(cfg, args.revision)
            print(f"Base {noun}marquée (stamp) à : {args.revision} — aucune migration exécutée.")
    except Exception as error:  # noqa: BLE001 — message lisible côté opérateur
        print(
            f"Échec migration {noun}({args.action}) : {error.__class__.__name__}: {error}",
            file=sys.stderr,
        )
        return 1
    return 0
