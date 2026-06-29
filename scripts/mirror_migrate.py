"""Runner de migrations Alembic — base MIROIR publique (déploiement EXPLICITE, audit A15).

Jumeau de ``scripts/db_migrate.py`` mais ciblant la **base miroir publique**
(``get_settings().mirror_database_url``) via l'environnement Alembic dédié
``alembic/mirror`` (historique séparé de l'intranet).

Décision de coordination (cf. docs/ai/CODEX_TO_CLAUDE.md) : jamais lancé par
``app.main`` / lifespan ; le DDL miroir n'est plus implicite au runtime.

Usage (depuis la racine du projet, venv activé) :

    python scripts/mirror_migrate.py current         # révision miroir appliquée
    python scripts/mirror_migrate.py history         # historique des révisions miroir
    python scripts/mirror_migrate.py upgrade         # applique jusqu'à head
    python scripts/mirror_migrate.py stamp           # marque head SANS exécuter
    python scripts/mirror_migrate.py validate-schema # vérification lecture seule

Le dispatch commun vit dans ``scripts/_alembic_runner.py`` ; seules les
spécificités du miroir (validation, garde « base configurée ? ») sont ici.

Si la base miroir n'est pas configurée, le runner échoue avec un message clair
et n'impacte jamais le démarrage de l'application.
"""

from __future__ import annotations

import pathlib
import sys

_PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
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


def _mirror_configured() -> bool:
    """La base miroir est-elle configurée (variables APSYS_MIRROR_DB_* présentes) ?"""
    from app.core.config import get_settings

    return bool(str(get_settings().mirror_database_url or "").strip())


def main(argv: list[str] | None = None) -> int:
    from scripts._alembic_runner import run

    return run(
        argv,
        noun="miroir ",
        script_location=_PROJECT_ROOT / "alembic" / "mirror",
        description="Migrations Alembic de la base MIROIR publique (étape de déploiement explicite).",
        action_help=(
            "current = révision actuelle ; history = liste ; "
            "upgrade = applique jusqu'à head ; stamp = marque head sans exécuter ; "
            "validate-schema = vérifie le schéma miroir (lecture seule)."
        ),
        special={"validate-schema": _validate_mirror_schema},
        require_target=_mirror_configured,
        require_target_msg=(
            "Base miroir non configurée (variables APSYS_MIRROR_DB_* absentes) : "
            "action '{action}' impossible."
        ),
    )


if __name__ == "__main__":
    raise SystemExit(main())
