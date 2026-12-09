"""Logistique de démonstration : clients fictifs puis expéditions.

- ``enregistrer_client`` (Réglages → Fiche client) crée les 4 clients « DEMO … ».
- Chaque expédition rejoue la route web correspondante, sans HTTP :
  ``preparer_expedition`` (garde d'éligibilité), ``appliquer_et_valider_champs_
  logistique`` (pose le client, contrôle les champs obligatoires), puis
  ``finaliser_bon_livraison`` (packing list ``PL…`` persistée) ou
  ``expedier_produits`` (expédition simple). Statut « Expédié », emplacement
  « Client », n° de commande recopié sur les produits.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.commercial_reference_labels import attach_commercial_reference_labels
from app.application.logistique.bons_livraison import finaliser_bon_livraison
from app.application.logistique.champs_logistique import (
    appliquer_et_valider_champs_logistique,
    logistique_displayed_custom_fields,
)
from app.application.logistique.expedier_produits import expedier_produits
from app.application.settings.clients import enregistrer_client
from app.domain.constants import STOCK_LOCATION
from app.domain.models import DeliveryNote, User
from app.domain.repositories import ClientRepository, ProductFieldRepository, ProductRepository
from app.domain.shipping_eligibility import preparer_expedition
from scripts.demo_data.contexte import Bilan, formulaire
from scripts.demo_data.plan import CLIENTS, EXPEDITIONS, ExpeditionDemo, serie

RUBRIQUE_CLIENTS = "Clients DEMO"
RUBRIQUE_EXPEDITIONS = "Expéditions (commandes CMD-DEMO)"


def creer_clients(db: Session, admin: User, bilan: Bilan) -> None:
    """Ajoute au registre les clients de démonstration absents."""
    clients = ClientRepository(db)
    for client in CLIENTS:
        if clients.by_name(client.nom) is not None:
            bilan.deja_present(RUBRIQUE_CLIENTS)
            continue
        message = enregistrer_client(
            db,
            admin,
            formulaire({
                "action": "create",
                "nom": client.nom,
                "adresse": client.adresse,
                "email_sav": client.email_sav,
                "telephone": client.telephone,
                "actif": "1",
            }),
        )
        bilan.cree(RUBRIQUE_CLIENTS)
        if message != "Client ajoute.":
            bilan.avertir(f"Client {client.nom} : {message}")


def _entrees_packing_list(db: Session, series: list[str]) -> tuple[list[dict], list[dict]]:
    """Instantané des lignes AVANT expédition — même construction que la route web."""
    field_repo = ProductFieldRepository(db)
    champs = logistique_displayed_custom_fields(db)
    ids = [int(f["id"]) for f in champs]
    rows = {row["serial"]: row for row in ProductRepository(db).active_by_serials(series)}
    attach_commercial_reference_labels(db, list(rows.values()))
    entrees: list[dict[str, Any]] = []
    for numero in series:
        row = rows.get(numero)
        if not row:
            continue
        valeurs = field_repo.values_for_product(int(row["id"])) if row.get("id") else {}
        entrees.append({
            "serial": numero,
            "product_family": row.get("product_family") or "",
            "sous_ensemble": row.get("produit") or "",
            "reference_code": row.get("reference_code") or "",
            "reference_designation": row.get("reference_designation") or "",
            "bundle_serial": "",
            "values": {str(fid): str(valeurs.get(fid, "") or "") for fid in ids},
        })
    return champs, entrees


def _a_expedier(db: Session, expedition: ExpeditionDemo) -> list[str]:
    """Produits de la commande encore en stock (les autres sont déjà partis)."""
    products = ProductRepository(db)
    restants: list[str] = []
    for numero in expedition.numeros:
        actuel = products.find_active_by_serial(serie(numero))
        if actuel is not None and (actuel.emplacement or "") == STOCK_LOCATION:
            restants.append(actuel.serial)
    return restants


def expedier(db: Session, admin: User, bilan: Bilan) -> None:
    """Expédie chaque commande de démonstration, avec ou sans packing list."""
    for expedition in EXPEDITIONS:
        series = _a_expedier(db, expedition)
        if not series:
            bilan.deja_present(RUBRIQUE_EXPEDITIONS)
            continue
        if expedition.packing_list and db.scalar(
            select(DeliveryNote.id).where(DeliveryNote.order_number == expedition.commande)
        ):
            bilan.avertir(f"{expedition.commande} : packing list déjà émise, produits restés en stock.")
            continue
        preparation = preparer_expedition(db, series, [])
        if not preparation.ok:
            bilan.avertir(f"{expedition.commande} : {preparation.message()}")
            continue
        form = formulaire({"logistique_sysfield_client_batch_select": expedition.client})
        validation = appliquer_et_valider_champs_logistique(db, form, admin, series)
        if not validation.ok:
            bilan.avertir(
                f"{expedition.commande} : champ(s) logistique manquant(s) "
                f"{', '.join(validation.missing_labels)}."
            )
            continue
        if expedition.packing_list:
            champs, entrees = _entrees_packing_list(db, series)
            finaliser_bon_livraison(
                db, admin, series, expedition.commande, champs, entrees, [], []
            )
        else:
            expedier_produits(db, admin, series, expedition.commande)
        bilan.cree(RUBRIQUE_EXPEDITIONS)
