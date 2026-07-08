"""Cas d'usage : distributeurs SAV et correspondance client → distributeur (réglages).

Couche : application. Module métier : réglages — distributeurs (v2.60.0).
Portent la transaction du CRUD distributeur et du mapping client→distributeur.
La validation renvoie un message (la route redirige toujours vers la même page).

Effets de bord : écritures BD (distributeurs, mappings, journal) + commit.
"""

from __future__ import annotations

import re

from sqlalchemy.orm import Session

from app.domain.repositories import DistributeurRepository, ProductLogger
from app.web.routes.routing import filter_int

_DISTRIB_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def enregistrer_distributeur(db: Session, form, user) -> str:  # type: ignore[no-untyped-def]
    """Crée / met à jour / supprime un distributeur selon ``action``. Retour : message.

    En cas de saisie invalide (nom/email), aucune écriture n'est validée.
    """
    action = str(form.get("action", "create")).strip()
    repo = DistributeurRepository(db)

    if action == "delete":
        repo.delete(filter_int(form.get("distributeur_id", 0)))
        ProductLogger(db).log(user, "*", "distributeur_deleted", None, None)
        db.commit()
        return "Distributeur supprime."

    nom = str(form.get("nom", "")).strip()
    email = str(form.get("email_sav", "")).strip()
    if not nom or not _DISTRIB_EMAIL_RE.fullmatch(email):
        return "Nom ou email SAV invalide."
    data = {
        "nom": nom,
        "email_sav": email,
        "telephone": str(form.get("telephone", "")).strip(),
        "site_url": str(form.get("site_url", "")).strip(),
        "actif": str(form.get("actif", "")).strip() == "1",
    }
    if action == "update":
        repo.update(filter_int(form.get("distributeur_id", 0)), data)
        message = "Distributeur mis a jour."
    else:
        repo.create(data)
        message = "Distributeur ajoute."
    ProductLogger(db).log(user, "*", "distributeur_saved", None, {"nom": nom})
    db.commit()
    return message


def definir_correspondance_distributeur(db: Session, form, user) -> str:  # type: ignore[no-untyped-def]
    """Définit ou retire la correspondance client → distributeur. Retour : message."""
    repo = DistributeurRepository(db)
    client = str(form.get("client", "")).strip()
    if str(form.get("action", "set")).strip() == "remove":
        repo.remove_mapping(client)
        db.commit()
        return "Correspondance retiree."

    distributeur_id = filter_int(form.get("distributeur_id", 0))
    if not client or not repo.get(distributeur_id):
        return "Client ou distributeur invalide."
    repo.set_mapping(client, distributeur_id)
    ProductLogger(db).log(user, "*", "distributeur_mapping_set", None, {"client": client})
    db.commit()
    return "Correspondance enregistree."
