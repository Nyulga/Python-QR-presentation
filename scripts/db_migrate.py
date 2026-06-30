"""Runner de migrations Alembic — base PRINCIPALE (étape de déploiement EXPLICITE, audit A11).

Décision de coordination (cf. docs/ai/CODEX_TO_CLAUDE.md) : les migrations ne
sont **jamais** lancées automatiquement au démarrage de l'application
(`app.main` / lifespan). Elles sont une étape manuelle et visible du déploiement,
plus facile à diagnostiquer et à rollback.

Usage (depuis la racine du projet, venv activé) :

    python scripts/db_migrate.py current             # révision appliquée actuellement
    python scripts/db_migrate.py history             # historique des révisions
    python scripts/db_migrate.py upgrade             # applique jusqu'à head
    python scripts/db_migrate.py stamp               # marque head SANS exécuter
    python scripts/db_migrate.py validate-schema     # vérification lecture seule
    python scripts/db_migrate.py seed-reference-data # seed idempotent

Le dispatch commun (current/history/upgrade/stamp, gestion d'erreur) vit dans
``scripts/_alembic_runner.py`` ; seules les spécificités du principal sont ici.
Flux complet : docs/DEPLOY_MIGRATIONS.md. L'URL vient de
``app.core.config.get_settings().database_url`` via alembic/env.py (aucun secret ici).
"""

from __future__ import annotations

import pathlib
import sys

# Exécuté en script (`python scripts/db_migrate.py`) : la racine projet n'est pas
# sur sys.path. On l'ajoute pour importer `scripts.*` (le socle) et `app.*`.
_PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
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


def _seed_reference_data() -> int:
    """Seed des données de référence (idempotent), délégué au module dédié."""
    from scripts.seed_initial_reference_data import main as seed_main

    return seed_main()


def main(argv: list[str] | None = None) -> int:
    from scripts._alembic_runner import run

    return run(
        argv,
        noun="",
        script_location=_PROJECT_ROOT / "alembic",
        description="Migrations Alembic du schéma Innled QR (étape de déploiement explicite).",
        action_help=(
            "current = révision actuelle ; history = liste ; "
            "upgrade = applique jusqu'à head ; stamp = marque head sans exécuter ; "
            "validate-schema = vérifie le schéma (lecture seule) ; "
            "seed-reference-data = insère les données de référence (idempotent)."
        ),
        special={
            "validate-schema": _validate_schema,
            "seed-reference-data": _seed_reference_data,
        },
    )


if __name__ == "__main__":
    raise SystemExit(main())
