"""Outils communs du seed de démonstration : utilisateur agissant, formulaire, bilan.

Les cas d'usage web reçoivent le formulaire soumis (``.get`` / ``.getlist``) : on
leur passe un ``FormData`` Starlette, le même type que celui des routes, plutôt
que de recopier leur logique.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.datastructures import FormData

from app.domain.models import User


class SeedDemoError(RuntimeError):
    """Arrêt du seed de démonstration avec un message lisible par l'opérateur."""


def utilisateur_agissant(db: Session, username: str) -> User:
    """Compte existant au nom duquel les actions sont journalisées (jamais modifié)."""
    user = db.scalar(select(User).where(User.username == username))
    if user is None:
        raise SeedDemoError(
            f"Compte « {username} » introuvable : lancer d'abord scripts/create_admin.py."
        )
    return user


def formulaire(paires: list[tuple[str, str]] | dict[str, str]) -> FormData:
    """Formulaire simulé, identique à celui que reçoit une route web."""
    items = list(paires.items()) if isinstance(paires, dict) else list(paires)
    return FormData(items)


@dataclass
class Bilan:
    """Compteurs « créés / déjà présents » par rubrique, plus les avertissements."""

    lignes: dict[str, list[int]] = field(default_factory=dict)
    avertissements: list[str] = field(default_factory=list)

    def cree(self, rubrique: str, nombre: int = 1) -> None:
        self.lignes.setdefault(rubrique, [0, 0])[0] += nombre

    def deja_present(self, rubrique: str, nombre: int = 1) -> None:
        self.lignes.setdefault(rubrique, [0, 0])[1] += nombre

    def avertir(self, message: str) -> None:
        self.avertissements.append(message)

    def afficher(self) -> None:
        print("Données de démonstration — bilan :")
        for rubrique, (crees, presents) in self.lignes.items():
            print(f"  - {rubrique} : {crees} créé(s), {presents} déjà présent(s)")
        for message in self.avertissements:
            print(f"  ! {message}")
