"""Cas d'usage : entrée en stock des produits fabriqués (simple ou en bundle).

Couche : application. Module métier : fin de fabrication.
Deux cas d'usage partageant les mêmes pré-requis (fiche fin de fab complète,
statut « Produit fabriqué ») et l'enregistrement optionnel des champs logistique :
- ``mettre_en_stock`` : place les produits acceptés en stock ;
- ``creer_bundle_fin_fab`` : les regroupe en bundle **et** les met en stock, sans
  expédier (l'expédition se fait ensuite via un bon de livraison en Logistique).

Effets de bord : écritures BD (champs logistique, emplacement, bundle, journaux) + commit.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.application.manufacturing.champs_fabrication import custom_values_for_product
from app.domain.constants import FINISHED_MANUFACTURING_STATUS, STOCK_LOCATION
from app.domain.models import User
from app.domain.repositories import (
    BundleRepository,
    ProductFieldRepository,
    ProductLogger,
    ProductRepository,
)


def mettre_en_stock(
    db: Session, form, user: User, serials: list[str]  # type: ignore[no-untyped-def]
) -> tuple[int, list[str]]:
    """Met en stock les produits éligibles du lot et enregistre leurs champs logistique.

    Retour : ``(nombre_mis_en_stock, erreurs_par_produit)``. Porte le ``commit``.

    Règle métier : les champs obligatoires de l'étape « logistique » ne sont PAS
    exigés ici (ils se remplissent ensuite sur la page Logistique) ; seuls les
    produits avec fiche fin de fab complète et statut « Produit fabriqué » sont acceptés.
    """
    products = ProductRepository(db)
    field_repo = ProductFieldRepository(db)
    logger = ProductLogger(db)
    logistique_fields = field_repo.active_fields("logistique")
    rows_by_serial = {row["serial"]: row for row in products.active_by_serials(serials)}
    accepted: list[str] = []
    errors: list[str] = []

    for serial in serials:
        row = rows_by_serial.get(serial)
        if not row:
            errors.append(f"{serial} : produit introuvable.")
            continue
        if not row.get("date_fab") or not row.get("ordre_fabrication"):
            errors.append(f"{serial} : fiche fin de fabrication incomplete.")
            continue
        if row.get("statut") != FINISHED_MANUFACTURING_STATUS:
            errors.append(f"{serial} : statut fin de fabrication requis.")
            continue
        old_product = products.find_active_by_serial(serial)
        custom_values = custom_values_for_product(
            form,
            logistique_fields,
            serial,
            row_prefix="stock_custom_field",
            batch_prefix="stock_batch_custom_field",
        )
        # NB v2.2.0 : les champs obligatoires de l'etape "logistique" ne sont PAS
        # exiges ici (l'entree en stock precede la phase logistique ; ces champs
        # se remplissent ensuite sur la page Logistique). Le blocage logistique est
        # applique a l'expedition/au bundle, comme le controle "client" existant.
        custom_old, custom_new, custom_changed = (
            field_repo.save_values(old_product.id, custom_values, user)
            if old_product and custom_values
            else ({}, {}, False)
        )
        if custom_changed:
            logger.log(user, serial, "custom_fields_updated", custom_old, custom_new)
        accepted.append(serial)

    count = products.set_emplacement(accepted, STOCK_LOCATION, user) if accepted else 0
    if count:
        logger.log(user, "*", "stock_entry", None, {"serials": accepted, "count": count})
    db.commit()
    return count, errors


@dataclass
class ResultatBundleFinFab:
    """Résultat de la création d'un bundle en fin de fabrication.

    ``statut`` : ``"ok"`` (bundle créé + produits en stock), ``"aucun_valide"``
    (aucun produit éligible) ou ``"echec_creation"`` (repository a refusé la
    création). ``bundle_serial`` / ``count`` renseignés si ``ok`` ; ``errors`` =
    messages par produit non éligible.
    """

    statut: str
    bundle_serial: str = ""
    count: int = 0
    errors: list[str] = field(default_factory=list)


def creer_bundle_fin_fab(
    db: Session, form, user: User, serials: list[str], label: str  # type: ignore[no-untyped-def]
) -> ResultatBundleFinFab:
    """Regroupe les produits éligibles en bundle et les met en stock (sans expédier).

    Mêmes pré-requis que l'entrée en stock. Les champs logistique éventuellement
    saisis sont enregistrés (non obligatoires ici). Porte le ``commit`` en cas de
    succès. Si aucun produit n'est éligible ou si le bundle ne peut être créé,
    aucune donnée n'est validée (la session non committée est annulée à sa fermeture).
    """
    products = ProductRepository(db)
    field_repo = ProductFieldRepository(db)
    logger = ProductLogger(db)
    logistique_fields = field_repo.active_fields("logistique")
    rows_by_serial = {row["serial"]: row for row in products.active_by_serials(serials)}
    accepted: list[str] = []
    errors: list[str] = []

    for serial in serials:
        row = rows_by_serial.get(serial)
        if not row:
            errors.append(f"{serial} : produit introuvable.")
            continue
        if not row.get("date_fab") or not row.get("ordre_fabrication"):
            errors.append(f"{serial} : fiche fin de fabrication incomplete.")
            continue
        if row.get("statut") != FINISHED_MANUFACTURING_STATUS:
            errors.append(f"{serial} : statut fin de fabrication requis.")
            continue
        # Champs logistique éventuellement saisis (mêmes préfixes que l'entrée en
        # stock) : enregistrés s'ils sont fournis, non obligatoires ici.
        old_product = products.find_active_by_serial(serial)
        custom_values = custom_values_for_product(
            form,
            logistique_fields,
            serial,
            row_prefix="stock_custom_field",
            batch_prefix="stock_batch_custom_field",
        )
        custom_old, custom_new, custom_changed = (
            field_repo.save_values(old_product.id, custom_values, user)
            if old_product and custom_values
            else ({}, {}, False)
        )
        if custom_changed:
            logger.log(user, serial, "custom_fields_updated", custom_old, custom_new)
        accepted.append(serial)

    if not accepted:
        return ResultatBundleFinFab(statut="aucun_valide", errors=errors)

    bundle = BundleRepository(db).create_bundle(accepted, label, user)
    if bundle is None:
        return ResultatBundleFinFab(statut="echec_creation", errors=errors)
    # Bundle en fin de fab : on GROUPE + on met en STOCK, sans expédier (v2.51.0).
    count = products.set_emplacement(accepted, STOCK_LOCATION, user)
    logger.log(
        user,
        bundle.serial,
        "bundle_created",
        None,
        {"products": accepted, "count": len(accepted), "label": label, "stocked": count},
    )
    db.commit()
    return ResultatBundleFinFab(statut="ok", bundle_serial=bundle.serial, count=count, errors=errors)
