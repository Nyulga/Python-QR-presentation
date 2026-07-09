"""Cas d'usage : registre « Fiche Client » (création / mise à jour / suppression).

Couche : application. Module métier : paramètres (clients).
Porte la transaction des mutations du registre client (menu déroulant « client »
de l'étape logistique). La validation serveur (nom obligatoire, format e-mail SAV)
vit ici ; la route ne fait que CSRF/permissions + réponse (fragment live ou
redirection). Extrait des routes ``/settings/clients`` (PR #25) — SKILL §10/§15.

Comme les autres cas d'usage web, reçoit le ``form`` soumis (mapping lecture seule) :
compromis pragmatique assumé pour ne pas dupliquer l'extraction des champs. Aucune
écriture HTTP ici.

Effets de bord : écritures BD (client + journal d'audit) + ``commit`` sur les
chemins qui modifient réellement des données ; les erreurs de validation ne
persistent rien.
"""

from __future__ import annotations

import re

from sqlalchemy.orm import Session

from app.domain.repositories import ClientRepository, ProductLogger

# E-mail SAV : validation serveur (facultatif, mais valide s'il est saisi).
_CLIENT_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _client_id(form) -> int:  # type: ignore[no-untyped-def]
    """Identifiant client soumis, tolérant au vide/malformé (>= 0, jamais d'exception)."""
    try:
        return max(0, int(str(form.get("client_id", 0)).strip() or 0))
    except (TypeError, ValueError):
        return 0


def enregistrer_client(db: Session, user, form) -> str:  # type: ignore[no-untyped-def]
    """Applique l'action demandée sur le registre client, puis commit ; retourne le message.

    ``form["action"]`` vaut ``create`` (défaut), ``update`` ou ``delete``. Retour :
    le message utilisateur (succès ou motif de refus). Les refus de validation
    (nom manquant, e-mail invalide, doublon) ne modifient rien et ne committent pas.
    Préconditions : CSRF/permissions (rôle admin) vérifiés par la route.
    """
    action = str(form.get("action", "create")).strip()
    repo = ClientRepository(db)

    if action == "delete":
        repo.delete(_client_id(form))
        ProductLogger(db).log(user, "*", "client_deleted", None, None)
        db.commit()
        return "Client supprime."

    nom = str(form.get("nom", "")).strip()
    email = str(form.get("email_sav", "")).strip()
    if not nom:
        return "Nom du client obligatoire."
    if email and not _CLIENT_EMAIL_RE.fullmatch(email):
        return "Email SAV invalide."
    data = {
        "nom": nom,
        "adresse": str(form.get("adresse", "")).strip(),
        "email_sav": email,
        "telephone": str(form.get("telephone", "")).strip(),
        "site_url": str(form.get("site_url", "")).strip(),
        "actif": str(form.get("actif", "")).strip() == "1",
    }
    if action == "update":
        repo.update(_client_id(form), data)
        message = "Client mis a jour."
    else:
        if repo.create(data) is None:
            return "Ce client existe déjà."
        message = "Client ajoute."
    ProductLogger(db).log(user, "*", "client_saved", None, {"nom": nom})
    db.commit()
    return message
