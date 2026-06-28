"""Runner de migrations Alembic de la BASE MIROIR — étape de déploiement EXPLICITE (audit A15).

Jumeau de ``scripts/db_migrate.py`` mais ciblant la **base miroir publique**
(``get_settings().mirror_database_url``) via l'environnement Alembic dédié
``alembic/mirror`` (historique séparé de l'intranet).

Décision de coordination (cf. docs/ai/CODEX_TO_CLAUDE.md) : jamais lancé par
``app.main`` / lifespan ; le DDL miroir n'est plus implicite au runtime.

Usage (depuis la racine du projet, venv activé) :

    python scripts/mirror_migrate.py current     # révision miroir appliquée
    python scripts/mirror_migrate.py history      # historique des révisions miroir
    python scripts/mirror_migrate.py upgrade      # applique jusqu'à head
    python scripts/mirror_migrate.py stamp        # marque head SANS exécuter
                                                  #   (adoption d'une base miroir déjà à jour)

Flux de déploiement complet : voir docs/DEPLOY_MIGRATIONS.md (section base miroir).

Si la base miroir n'est pas configurée, le runner échoue avec un message clair
et n'impacte jamais le démarrage de l'application.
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
_MIRROR_DIR = _PROJECT_ROOT / "alembic" / "mirror"

if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


def _validate_mirror_schema() -> int:
    """Validation lecture seule du schéma miroir (aucune écriture)."""
    from app.core.config import get_settings
    from app.core.schema_validation import SchemaValidationError, validate_mirror_schema
    from app.domain.public_assets import build_mirror_engine

    engine = build_mirror_engine(get_settings())
    try:
        validate_mirror_schema(engine)
    except SchemaValidationError as error:
        print(f"Schéma miroir INVALIDE : {error}", file=sys.stderr)
        return 1
    except Exception as error:  # noqa: BLE001 — message lisible côté opérateur
        print(
            f"Validation du schéma miroir impossible : {error.__class__.__name__}: {error}",
            file=sys.stderr,
        )
        return 1
    finally:
        engine.dispose()
    print("Schéma miroir VALIDE (révision à head, tables requises présentes).")
    return 0


def _config() -> Config:
    if not _ALEMBIC_INI.is_file():
        raise FileNotFoundError(f"alembic.ini introuvable : {_ALEMBIC_INI}")
    cfg = Config(str(_ALEMBIC_INI))
    # Pointe l'environnement Alembic MIROIR (env.py + versions dédiés).
    cfg.set_main_option("script_location", str(_MIRROR_DIR))
    return cfg


def _mirror_configured() -> bool:
    # Import tardif : évite de charger la config applicative pour --help.
    from app.core.config import get_settings

    return bool(str(get_settings().mirror_database_url or "").strip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Migrations Alembic de la base MIROIR publique (étape de déploiement explicite).",
    )
    parser.add_argument(
        "action",
        choices=["current", "history", "upgrade", "stamp", "validate-schema"],
        help=(
            "current = révision actuelle ; history = liste ; "
            "upgrade = applique jusqu'à head ; stamp = marque head sans exécuter ; "
            "validate-schema = vérifie le schéma miroir (lecture seule)."
        ),
    )
    parser.add_argument(
        "--revision",
        default="head",
        help="Cible pour upgrade/stamp (défaut : head).",
    )
    args = parser.parse_args(argv)

    # history ne touche pas la base (lecture des fichiers de révision) : autorisé
    # même sans base miroir configurée. Les autres actions exigent la config.
    if args.action != "history" and not _mirror_configured():
        print(
            "Base miroir non configurée (variables APSYS_MIRROR_DB_* absentes) : "
            f"action '{args.action}' impossible.",
            file=sys.stderr,
        )
        return 1

    if args.action == "validate-schema":
        return _validate_mirror_schema()

    try:
        cfg = _config()
        if args.action == "current":
            command.current(cfg, verbose=True)
        elif args.action == "history":
            command.history(cfg, verbose=True)
        elif args.action == "upgrade":
            command.upgrade(cfg, args.revision)
            print(f"Migrations miroir appliquées jusqu'à : {args.revision}")
        elif args.action == "stamp":
            command.stamp(cfg, args.revision)
            print(f"Base miroir marquée (stamp) à : {args.revision} — aucune migration exécutée.")
    except Exception as error:  # noqa: BLE001 — message lisible côté opérateur
        print(
            f"Échec migration miroir ({args.action}) : {error.__class__.__name__}: {error}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
