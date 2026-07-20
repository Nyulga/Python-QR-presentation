"""Validation de la configuration de PRODUCTION (mission prod) — CLI manuelle.

Refuse (exit 1) ou signale une configuration dangereuse avant la mise en
production. À lancer une fois le ``.env`` de prod préparé :

    python scripts/validate_production_config.py
    # ou : docker compose run --rm migrate validate-config   (si câblé)

La logique des contrôles vit dans ``app.core.production_config_validation``
(source unique, réutilisée par le lifespan applicatif — durcissement C3 :
l'application elle-même refuse désormais de démarrer en production sur une
config invalide, ce script reste utile pour un contrôle MANUEL avant de
préparer le déploiement, sans lancer le serveur).

Contrôles (durs = bloquants, doux = avertissements) :
- secret key faible / valeur d'exemple ;
- mot de passe SQL d'exemple (CHANGE-ME / test) ;
- authentification désactivée en production ;
- partie publique en HTTP (pas HTTPS) ;
- cookies non sécurisés en production ;
- ``ALLOWED_NETWORKS`` ouvert à 0.0.0.0/0 pour l'intranet ;
- base miroir partageant les identifiants de la base principale ;
- configuration miroir incomplète alors qu'une surface publique est activée.

Aucun secret n'est affiché ; seuls des constats sont rapportés.
"""

from __future__ import annotations

import sys

from app.core.production_config_validation import check


def main() -> int:
    from app.core.config import get_settings

    settings = get_settings()
    errors, warnings = check(settings)

    for w in warnings:
        print(f"[AVERTISSEMENT] {w}")
    for e in errors:
        print(f"[ERREUR] {e}", file=sys.stderr)

    if errors:
        print(f"\nConfiguration de production REFUSÉE : {len(errors)} erreur(s).", file=sys.stderr)
        return 1
    if warnings:
        print(f"\nConfiguration acceptable avec {len(warnings)} avertissement(s).")
    else:
        print("Configuration de production VALIDE.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
