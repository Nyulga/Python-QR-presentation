"""Runner de migrations Alembic — base LEGACY (déploiement EXPLICITE).

Jumeau de ``scripts/portal_migrate.py`` mais ciblant la **base Legacy**
(``get_settings().legacy_database_url``) via l'environnement Alembic dédié
``alembic/legacy`` (historique séparé de l'intranet, du miroir ET du portail).

Jamais lancé par ``app.main`` : le DDL Legacy est une étape de déploiement
explicite (service Compose ``legacy-migrate``, compte SQL DDL
``apsys_legacy_migrator`` injecté via ``.env.legacy-migrate`` — le compte
applicatif n'a aucun droit DDL).

Usage (depuis la racine du projet, venv activé) :

    python scripts/legacy_migrate.py current         # révision Legacy appliquée
    python scripts/legacy_migrate.py history         # historique des révisions Legacy
    python scripts/legacy_migrate.py upgrade         # applique jusqu'à head
    python scripts/legacy_migrate.py stamp           # marque head SANS exécuter
    python scripts/legacy_migrate.py validate-schema # vérification lecture seule

Si la base Legacy n'est pas configurée (APSYS_LEGACY_DB_* absents), le runner
échoue avec un message clair et n'impacte jamais le démarrage de l'application.
"""

from __future__ import annotations

import pathlib
import sys

_PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


def _validate_legacy_schema() -> int:
    """Validation lecture seule du schéma Legacy (aucune écriture)."""
    from app.core.config import get_settings
    from app.core.schema_validation import SchemaValidationError, validate_legacy_schema
    from app.domain.legacy_db import build_legacy_engine

    engine = build_legacy_engine(get_settings())
    try:
        validate_legacy_schema(engine)
    except SchemaValidationError as error:
        print(f"Schéma Legacy INVALIDE : {error}", file=sys.stderr)
        return 1
    except Exception as error:  # noqa: BLE001 — message lisible côté opérateur
        print(
            f"Validation du schéma Legacy impossible : {error.__class__.__name__}: {error}",
            file=sys.stderr,
        )
        return 1
    finally:
        engine.dispose()
    print("Schéma Legacy VALIDE (révision à head, tables requises présentes).")
    return 0


def _legacy_configured() -> bool:
    """La base Legacy est-elle configurée (variables APSYS_LEGACY_DB_* présentes) ?"""
    from app.core.config import get_settings

    return bool(str(get_settings().legacy_database_url or "").strip())


def main(argv: list[str] | None = None) -> int:
    from scripts._alembic_runner import run

    return run(
        argv,
        noun="Legacy ",
        script_location=_PROJECT_ROOT / "alembic" / "legacy",
        description="Migrations Alembic de la base LEGACY (étape de déploiement explicite).",
        action_help=(
            "current = révision actuelle ; history = liste ; "
            "upgrade = applique jusqu'à head ; stamp = marque head sans exécuter ; "
            "validate-schema = vérifie le schéma Legacy (lecture seule)."
        ),
        special={"validate-schema": _validate_legacy_schema},
        require_target=_legacy_configured,
        require_target_msg=(
            "Base Legacy non configurée (variables APSYS_LEGACY_DB_* absentes) : "
            "action '{action}' impossible."
        ),
    )


if __name__ == "__main__":
    raise SystemExit(main())
