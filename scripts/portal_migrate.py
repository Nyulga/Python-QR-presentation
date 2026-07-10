"""Runner de migrations Alembic — base PORTAIL client (déploiement EXPLICITE).

Jumeau de ``scripts/mirror_migrate.py`` mais ciblant la **base portail client**
(``get_settings().portal_database_url``) via l'environnement Alembic dédié
``alembic/portal`` (historique séparé de l'intranet ET du miroir).

Jamais lancé par ``app.main`` / ``app.public_main`` : le DDL portail est une
étape de déploiement explicite (service Compose ``portal-migrate``, compte SQL
DDL ``apsys_portal_migrator`` injecté via ``.env.portal-migrate`` — les comptes
applicatifs n'ont aucun droit DDL).

Usage (depuis la racine du projet, venv activé) :

    python scripts/portal_migrate.py current         # révision portail appliquée
    python scripts/portal_migrate.py history         # historique des révisions portail
    python scripts/portal_migrate.py upgrade         # applique jusqu'à head
    python scripts/portal_migrate.py stamp           # marque head SANS exécuter
    python scripts/portal_migrate.py validate-schema # vérification lecture seule

Le dispatch commun vit dans ``scripts/_alembic_runner.py`` ; seules les
spécificités du portail (validation, garde « base configurée ? ») sont ici.

Si la base portail n'est pas configurée (APSYS_PORTAL_DB_* absents), le runner
échoue avec un message clair et n'impacte jamais le démarrage de l'application.
"""

from __future__ import annotations

import pathlib
import sys

_PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


def _validate_portal_schema() -> int:
    """Validation lecture seule du schéma portail (aucune écriture)."""
    from app.core.config import get_settings
    from app.core.schema_validation import SchemaValidationError, validate_portal_schema
    from app.domain.portal_db import build_portal_engine

    engine = build_portal_engine(get_settings())
    try:
        validate_portal_schema(engine)
    except SchemaValidationError as error:
        print(f"Schéma portail INVALIDE : {error}", file=sys.stderr)
        return 1
    except Exception as error:  # noqa: BLE001 — message lisible côté opérateur
        print(
            f"Validation du schéma portail impossible : {error.__class__.__name__}: {error}",
            file=sys.stderr,
        )
        return 1
    finally:
        engine.dispose()
    print("Schéma portail VALIDE (révision à head, tables requises présentes).")
    return 0


def _portal_configured() -> bool:
    """La base portail est-elle configurée (variables APSYS_PORTAL_DB_* présentes) ?"""
    from app.core.config import get_settings

    return bool(str(get_settings().portal_database_url or "").strip())


def main(argv: list[str] | None = None) -> int:
    from scripts._alembic_runner import run

    return run(
        argv,
        noun="portail ",
        script_location=_PROJECT_ROOT / "alembic" / "portal",
        description="Migrations Alembic de la base PORTAIL client (étape de déploiement explicite).",
        action_help=(
            "current = révision actuelle ; history = liste ; "
            "upgrade = applique jusqu'à head ; stamp = marque head sans exécuter ; "
            "validate-schema = vérifie le schéma portail (lecture seule)."
        ),
        special={"validate-schema": _validate_portal_schema},
        require_target=_portal_configured,
        require_target_msg=(
            "Base portail non configurée (variables APSYS_PORTAL_DB_* absentes) : "
            "action '{action}' impossible."
        ),
    )


if __name__ == "__main__":
    raise SystemExit(main())
