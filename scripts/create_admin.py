from __future__ import annotations

import argparse
import getpass
import os
import sys

from sqlalchemy.exc import SQLAlchemyError

from app.core.database import SessionLocal
from app.core.security import validate_password_strength
from app.domain.repositories import UserRepository


def prompt_password() -> str:
    password = getpass.getpass("Mot de passe admin: ")
    confirmation = getpass.getpass("Confirmation: ")
    if password != confirmation:
        raise ValueError("Les deux mots de passe ne correspondent pas.")
    errors = validate_password_strength(password)
    if errors:
        raise ValueError("Mot de passe trop faible: " + ", ".join(errors))
    return password


def password_from_env(variable_name: str) -> str:
    password = os.environ.get(variable_name, "")
    if not password:
        raise ValueError(f"Variable d'environnement {variable_name!r} absente ou vide.")
    errors = validate_password_strength(password)
    if errors:
        raise ValueError("Mot de passe trop faible: " + ", ".join(errors))
    return password


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Creation ou reinitialisation du superadmin APSYS QR."
    )
    parser.add_argument("--username", default="admin", help="Nom du compte a creer.")
    parser.add_argument(
        "--password-env",
        help="Nom de la variable d'environnement contenant le mot de passe.",
    )
    parser.add_argument(
        "--reset-existing",
        action="store_true",
        help="Met a jour le mot de passe si le compte existe deja.",
    )
    args = parser.parse_args()

    username = args.username.strip()
    if not username:
        print("Nom utilisateur invalide.", file=sys.stderr)
        return 2

    try:
        if args.password_env is not None:
            password_env = args.password_env.strip()
            if not password_env:
                raise ValueError("Nom de variable d'environnement invalide.")
            password = password_from_env(password_env)
        else:
            password = prompt_password()
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 2

    try:
        with SessionLocal() as db:
            users = UserRepository(db)
            existing_user = users.find_by_username(username)
            if existing_user is not None:
                if not args.reset_existing:
                    print(
                        f"Le compte {username!r} existe deja. "
                        "Utilise --reset-existing pour changer son mot de passe.",
                        file=sys.stderr,
                    )
                    return 3
                users.upsert(username, password, "superadmin")
                db.commit()
                print(f"Compte superadmin {username!r} mis a jour.")
                return 0

            users.create(username, password, "superadmin")
            db.commit()
    except SQLAlchemyError as error:
        print(
            "Creation impossible: "
            f"{error.__class__.__name__}. "
            "Verifie la connexion MariaDB, APSYS_DB_HOST, APSYS_DB_USER/APSYS_DB_PASS "
            "et le volume Docker existant.",
            file=sys.stderr,
        )
        return 1

    print(f"Compte superadmin {username!r} cree.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
