"""Seed des données de DÉMONSTRATION — étape explicite, jamais au démarrage.

À lancer APRÈS la migration, le seed de référence et la création du compte admin :

    python scripts/db_migrate.py upgrade
    python scripts/db_migrate.py seed-reference-data
    python scripts/create_admin.py --username admin ...
    python scripts/seed_demo_data.py            # ou --admin <compte existant>

Crée un parc de démonstration complet (50 produits ``DEMO-00001`` à
``DEMO-00050``, règles et résultats QC, 4 clients « DEMO … », expéditions et
packing lists, 3 dossiers SAV) en passant par les cas d'usage de l'application :
journaux produit, historique QC, événements SAV et compteurs de documents sont
remplis comme par les écrans. Le détail vit dans le paquet ``scripts/demo_data``.

Garanties :
- **idempotent** : chaque étape relit l'état réel et ne fait que ce qui manque ;
  relancer ne crée aucun doublon ;
- ne crée ni ne modifie aucun utilisateur ni mot de passe (les actions sont
  journalisées au nom d'un compte EXISTANT, ``admin`` par défaut) ;
- ne touche aucune donnée hors démonstration, sauf l'ajout de règles QC sur les
  références qui n'en ont encore aucune (cf. ``scripts/demo_data/qualite.py``).
"""

from __future__ import annotations

import argparse
import pathlib
import sys
from datetime import date

# Exécuté en script : la racine projet n'est pas sur sys.path (cf. db_migrate.py).
_PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


def seed_demo_data(session, username: str):  # type: ignore[no-untyped-def]
    """Déroule le scénario dans l'ordre du cycle de vie produit ; retourne le bilan."""
    from scripts.demo_data import fabrication, logistique, produits, qualite, sav
    from scripts.demo_data.contexte import Bilan, utilisateur_agissant
    from scripts.demo_data.plan import plan_produits

    bilan = Bilan()
    admin = utilisateur_agissant(session, username)
    plan = plan_produits(date.today())
    references = produits.references_disponibles(session)

    produits.generer_series(session, admin, plan, bilan)
    qualite.poser_regles(session, admin, references, bilan)
    produits.affecter_produits(session, admin, plan, references, bilan)
    qualite.enregistrer_resultats(session, admin, plan, bilan)
    fabrication.valider_fiches(session, admin, plan, bilan)
    fabrication.entrer_en_stock(session, admin, plan, bilan)
    logistique.creer_clients(session, admin, bilan)
    logistique.expedier(session, admin, bilan)
    sav.creer_dossiers(session, admin, bilan)
    return bilan


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Données de démonstration (préfixe DEMO-).")
    parser.add_argument(
        "--admin", default="admin", help="Compte EXISTANT au nom duquel agir (défaut : admin)."
    )
    args = parser.parse_args(argv)

    # Import tardif : permet --help / lint sans configuration DB chargée.
    from app.core.database import SessionLocal

    session = SessionLocal()
    try:
        bilan = seed_demo_data(session, args.admin)
    except Exception as error:  # noqa: BLE001 — message lisible côté opérateur
        session.rollback()
        print(
            f"Échec du seed de démonstration : {error.__class__.__name__}: {error}",
            file=sys.stderr,
        )
        return 1
    finally:
        session.close()

    bilan.afficher()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
