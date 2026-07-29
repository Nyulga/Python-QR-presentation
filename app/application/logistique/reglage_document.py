"""Cas d'usage LOGISTIQUE : réglage de mise en forme de la packing list.

Couche : application. Module métier : logistique.
Porte la transaction du réglage « format du code lisible par machine » posé sur
la page des packing lists.

Effets de bord : écriture BD (réglage applicatif + journal d'audit) + commit.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.domain.constants import normalize_packing_list_code_format
from app.domain.models import User
from app.domain.repositories import AppSettingRepository, ProductLogger


def enregistrer_format_code_packing_list(db: Session, form, user: User) -> str:  # type: ignore[no-untyped-def]
    """Enregistre le format du code machine de la packing list, puis commit.

    Rend la valeur RETENUE (normalisée) : une saisie inconnue — formulaire
    contrefait, champ absent — retombe sur le défaut plutôt que d'écrire une
    valeur que le générateur devrait ensuite rattraper.
    """

    value = normalize_packing_list_code_format(form.get("packing_list_code_format"))
    AppSettingRepository(db).set_packing_list_code_format(value, user)
    ProductLogger(db).log(
        user, "*", "packing_list_code_format_updated", None, {"value": value}
    )
    db.commit()
    return value
