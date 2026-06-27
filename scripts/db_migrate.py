"""Runner de migrations Alembic — étape de déploiement EXPLICITE (audit A11).

Décision de coordination (cf. docs/ai/CODEX_TO_CLAUDE.md) : les migrations ne
sont **jamais** lancées automatiquement au démarrage de l'application
(`app.main` / lifespan). Elles sont une étape manuelle et visible du
déploiement, plus facile à diagnostiquer et à rollback.

Usage (depuis la racine du projet, venv activé) :

    python scripts/db_migrate.py current     # révision appliquée actuellement
    python scripts/db_migrate.py history      # historique des révisions
    python scripts/db_migrate.py upgrade      # applique jusqu'à head
    python scripts/db_migrate.py stamp        # marque head SANS exécuter
                                              #   (adoption d'une base déjà à jour)

Flux de déploiement complet : voir docs/DEPLOY_MIGRATIONS.md.

L'URL de base est résolue par alembic/env.py depuis
``app.core.config.get_settings().database_url`` (mêmes variables APSYS_DB_*
que l'application) : aucun secret en dur ici.
"""

from __future__ import annotations

import argparse
import pathlib
import sys

from alembic import command
from alembic.config import Config

# Racine du projet = parent de scripts/
_PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
_ALEMBIC_INI = _PROJECT_ROOT / "alembic.ini"


def _config() -> Config:
    if not _ALEMBIC_INI.is_file():
        raise FileNotFoundError(f"alembic.ini introuvable : {_ALEMBIC_INI}")
    cfg = Config(str(_ALEMBIC_INI))
    # script_location est relatif à la racine projet, pas au cwd de l'appelant.
    cfg.set_main_option("script_location", str(_PROJECT_ROOT / "alembic"))
    return cfg


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Migrations Alembic du schéma APSYS QR (étape de déploiement explicite).",
    )
    parser.add_argument(
        "action",
        choices=["current", "history", "upgrade", "stamp"],
        help=(
            "current = révision actuelle ; history = liste ; "
            "upgrade = applique jusqu'à head ; stamp = marque head sans exécuter."
        ),
    )
    parser.add_argument(
        "--revision",
        default="head",
        help="Cible pour upgrade/stamp (défaut : head).",
    )
    args = parser.parse_args(argv)

    try:
        cfg = _config()
        if args.action == "current":
            command.current(cfg, verbose=True)
        elif args.action == "history":
            command.history(cfg, verbose=True)
        elif args.action == "upgrade":
            command.upgrade(cfg, args.revision)
            print(f"Migrations appliquées jusqu'à : {args.revision}")
        elif args.action == "stamp":
            command.stamp(cfg, args.revision)
            print(f"Base marquée (stamp) à : {args.revision} — aucune migration exécutée.")
    except Exception as error:  # noqa: BLE001 — message lisible côté opérateur
        print(
            f"Échec migration ({args.action}) : {error.__class__.__name__}: {error}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
