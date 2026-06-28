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

# Exécuté en script (`python scripts/db_migrate.py`) : la racine projet n'est pas
# sur sys.path. On l'ajoute pour importer `app.*` et `scripts.*`.
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


def _validate_schema() -> int:
    """Validation lecture seule du schéma principal (aucune écriture)."""
    from app.core.schema_validation import SchemaValidationError, validate_main_schema

    try:
        validate_main_schema()
    except SchemaValidationError as error:
        print(f"Schéma principal INVALIDE : {error}", file=sys.stderr)
        return 1
    except Exception as error:  # noqa: BLE001 — message lisible côté opérateur
        print(
            f"Validation du schéma impossible : {error.__class__.__name__}: {error}",
            file=sys.stderr,
        )
        return 1
    print("Schéma principal VALIDE (révision à head, tables requises présentes).")
    return 0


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
        choices=["current", "history", "upgrade", "stamp", "validate-schema", "seed-reference-data"],
        help=(
            "current = révision actuelle ; history = liste ; "
            "upgrade = applique jusqu'à head ; stamp = marque head sans exécuter ; "
            "validate-schema = vérifie le schéma (lecture seule) ; "
            "seed-reference-data = insère les données de référence (idempotent)."
        ),
    )
    parser.add_argument(
        "--revision",
        default="head",
        help="Cible pour upgrade/stamp (défaut : head).",
    )
    args = parser.parse_args(argv)

    # Ces deux actions n'utilisent pas la commande Alembic : déléguées à des
    # modules dédiés (validation lecture seule / seed explicite).
    if args.action == "validate-schema":
        return _validate_schema()
    if args.action == "seed-reference-data":
        from scripts.seed_initial_reference_data import main as seed_main

        return seed_main()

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
