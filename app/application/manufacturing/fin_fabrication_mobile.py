"""Cas d'usage MOBILES : fin de fabrication, entrée en stock et bundle atelier.

Couche : application. Module métier : fin de fabrication (canal API mobile).
Portent la transaction des actions ``/api/mobile/manufacturing*`` extraites des
routes (SKILL §10/§15). Le flux mobile diffère de son équivalent web
(``valider_fiches_fabrication``) : il reçoit une liste d'``items`` JSON (un par
produit) au lieu d'un formulaire, et l'instantané PDF n'inclut que les champs
« production » globaux (pas les spécifiques marqués « afficher »). La logique et
les messages d'erreur par produit sont donc transplantés **à l'identique** depuis
les routes.

Effets de bord : écritures BD (statut produits, valeurs de champs, fiche/bundle
persistés, journaux) + ``commit`` ; ``rollback`` conditionnel sur échec de création
de bundle. Succès partiel : les produits en erreur sont ignorés (message par
produit), les produits valides sont validés dans une transaction unique.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.application.manufacturing.champs_fabrication import custom_values_from_item
from app.core.security import normalize_serial
from app.domain.constants import FINISHED_MANUFACTURING_STATUS, STOCK_LOCATION
from app.domain.models import User
from app.domain.repositories import (
    BundleRepository,
    ManufacturingSheetRepository,
    ProductFieldRepository,
    ProductLogger,
    ProductRepository,
    ReferenceRepository,
    product_dict,
)


@dataclass
class ResultatFinFabricationMobile:
    """Résultat de la validation d'un lot de fiches fin de fab (mobile).

    ``saved`` : nombre de fiches validées ; ``sheet_serial`` : n° de la fiche
    persistée créée (vide si aucune) ; ``serials`` : tous les n° traités (pour le
    rechargement du contexte par la route) ; ``errors`` : messages par produit.
    """

    saved: int
    sheet_serial: str
    serials: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


@dataclass
class ResultatStockMobile:
    """Résultat de la mise en stock d'un lot (mobile)."""

    count: int
    serials: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


@dataclass
class ResultatBundleMobile:
    """Résultat du regroupement en bundle + mise en stock (mobile).

    ``accepted`` faux si aucun produit n'était valide (la route rend un message
    neutre, sans erreur HTTP). ``echec_creation`` vrai si le dépôt a refusé la
    création du bundle après ``rollback`` (la route lève alors ``ApiError`` 400).
    """

    serials: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    accepted: bool = False
    echec_creation: bool = False
    bundle_serial: str = ""
    count: int = 0


def valider_fiches_fabrication_mobile(
    db: Session, user: User, items: list
) -> ResultatFinFabricationMobile:
    """Valide les fiches de fin de fabrication d'un lot d'items mobiles, puis commit.

    Préconditions : ``items`` est une liste (vérifié par la route) ; CSRF/permissions
    vérifiés en amont. Porte le ``commit`` unique final (succès partiel : seuls les
    produits sans erreur sont finalisés). Effets de bord : statut « Produit fabriqué »,
    valeurs de champs production, fiche persistée, journaux d'audit.
    """
    products = ProductRepository(db)
    fields = ProductFieldRepository(db)
    logger = ProductLogger(db)
    production_fields = fields.active_fields("production")
    saved = 0
    errors: list[str] = []
    serials: list[str] = []
    validated: list[tuple[str, str, str]] = []

    for item in items:
        if not isinstance(item, dict):
            continue
        serial = normalize_serial(item.get("serial", ""))
        if not serial:
            continue
        serials.append(serial)
        date_fab = str(item.get("date_fab") or "").strip()[:50]
        ordre_fabrication = str(item.get("ordre_fabrication") or "").strip()[:150]
        if not date_fab or not ordre_fabrication:
            errors.append(f"{serial} : date fabrication et ordre fabrication obligatoires.")
            continue

        old_product = products.find_active_by_serial(serial)
        if old_product is None:
            errors.append(f"{serial} : produit introuvable.")
            continue
        old_snapshot = product_dict(old_product)
        # v2.23.4 : on collecte AUSSI les champs spécifiques (sous-ensemble + référence)
        # pour qu'ils soient enregistrés ET satisfassent le blocage (sinon deadlock).
        product_production_fields = production_fields + fields.active_specific_fields(
            old_product.sous_ensemble_id, "production", reference_id=old_product.reference_id
        )
        custom_values = custom_values_from_item(item, product_production_fields)
        missing = fields.missing_required_labels(
            "production",
            custom_values,
            fields.values_for_product(old_product.id),
            category_id=old_product.sous_ensemble_id,
            reference_id=old_product.reference_id,
        )
        if missing:
            errors.append(f"{serial} : champ(s) obligatoire(s) a remplir : {', '.join(missing)}.")
            continue
        changed = products.finalize_manufacturing_sheet(serial, date_fab, ordre_fabrication, user)
        if not changed:
            errors.append(f"{serial} : fiche refusee, controle qualite OK obligatoire.")
            continue

        db.flush()
        product = products.find_active_by_serial(serial)
        custom_old, custom_new, custom_changed = (
            fields.save_values(product.id, custom_values, user)
            if product and custom_values
            else ({}, {}, False)
        )
        logger.log(
            user,
            serial,
            "manufacturing_sheet_completed",
            old_snapshot,
            products.find_active_by_serial(serial),
        )
        if custom_changed:
            logger.log(user, serial, "custom_fields_updated", custom_old, custom_new)
        validated.append((serial, date_fab, ordre_fabrication))
        saved += 1

    # v2.6.0 : la validation crée aussi la fiche de fin de fabrication persistée
    # (snapshot du lot réellement validé). Instantané limité aux champs production.
    sheet_serial = ""
    if validated:
        enriched = {
            row["serial"]: row
            for row in products.active_by_serials([serial for serial, _, _ in validated])
        }
        ref_map = ReferenceRepository(db).codes_by_ids(
            [row.get("reference_id") for row in enriched.values()]
        )
        field_ids = [int(field_def["id"]) for field_def in production_fields]
        # Durcissement C4 (N+1) : toutes les valeurs de champs du lot en une requête
        # (au lieu d'un ``values_for_product`` par produit validé dans la boucle).
        values_by_product = fields.values_for_products(
            [int(row["id"]) for row in enriched.values() if row.get("id")]
        )
        entries: list[dict] = []
        for serial, item_date_fab, item_ordre in validated:
            row = enriched.get(serial)
            if not row:
                continue
            final_values = values_by_product.get(int(row["id"]), {})
            ref_info = ref_map.get(row.get("reference_id")) or {}
            entries.append(
                {
                    "serial": serial,
                    "product_family": row.get("product_family") or "",
                    "sous_ensemble": row.get("produit") or "",
                    "reference_code": ref_info.get("code", ""),
                    "reference_designation": ref_info.get("designation", ""),
                    "date_fab": item_date_fab,
                    "ordre_fabrication": item_ordre,
                    "values": {str(fid): str(final_values.get(fid, "") or "") for fid in field_ids},
                }
            )
        if entries:
            sheet = ManufacturingSheetRepository(db).create_from_entries(
                fields=production_fields, entries=entries, user=user
            )
            if sheet is not None:
                sheet_serial = sheet.serial
                logger.log(
                    user, sheet_serial, "manufacturing_sheet_created", None, {"count": len(entries)}
                )

    db.commit()
    return ResultatFinFabricationMobile(
        saved=saved,
        sheet_serial=sheet_serial,
        serials=list(dict.fromkeys(serials)),
        errors=errors,
    )


def mettre_en_stock_mobile(db: Session, user: User, items: list) -> ResultatStockMobile:
    """Met un lot de produits fabriqués en stock, puis commit (succès partiel).

    Pré-requis par produit : statut « Produit fabriqué » + fiche fin de fab complète
    (date + ordre). Les champs logistique obligatoires sont exigés à l'expédition/au
    bundle, pas ici (parité web). Effets de bord : emplacement Stock, valeurs de
    champs logistique saisies, journaux.
    """
    products = ProductRepository(db)
    fields = ProductFieldRepository(db)
    logger = ProductLogger(db)
    logistique_fields = fields.active_fields("logistique")
    serials: list[str] = []
    accepted: list[str] = []
    errors: list[str] = []

    for item in items:
        if not isinstance(item, dict):
            continue
        serial = normalize_serial(item.get("serial", ""))
        if not serial:
            continue
        serials.append(serial)
        product = products.find_active_by_serial(serial)
        row = product_dict(product) if product else None
        if product is None or row is None:
            errors.append(f"{serial} : produit introuvable.")
            continue
        if row.get("statut") != FINISHED_MANUFACTURING_STATUS:
            errors.append(f"{serial} : statut fin de fabrication requis.")
            continue
        if not row.get("date_fab") or not row.get("ordre_fabrication"):
            errors.append(f"{serial} : fiche fin fabrication incomplete.")
            continue

        custom_values = custom_values_from_item(item, logistique_fields)
        custom_old, custom_new, custom_changed = (
            fields.save_values(product.id, custom_values, user) if custom_values else ({}, {}, False)
        )
        if custom_changed:
            logger.log(user, serial, "custom_fields_updated", custom_old, custom_new)
        accepted.append(serial)

    count = products.set_emplacement(accepted, STOCK_LOCATION, user) if accepted else 0
    if count:
        logger.log(user, "*", "stock_entry", None, {"serials": accepted, "count": count})
    db.commit()
    return ResultatStockMobile(
        count=count,
        serials=list(dict.fromkeys(serials)),
        errors=errors,
    )


def regrouper_bundle_mobile(
    db: Session, user: User, items: list, label: str
) -> ResultatBundleMobile:
    """Regroupe des produits validés en bundle ET les met en stock (sans expédier).

    Mêmes pré-requis que l'entrée en stock. Si aucun produit n'est valide, retourne
    ``accepted=False`` sans rien committer. Si le dépôt refuse la création du bundle,
    ``rollback`` puis ``echec_creation=True`` (la route lève ``ApiError`` 400). Sinon
    commit. Effets de bord : bundle persisté, emplacement Stock, journaux.
    """
    products = ProductRepository(db)
    fields = ProductFieldRepository(db)
    logger = ProductLogger(db)
    logistique_fields = fields.active_fields("logistique")
    serials: list[str] = []
    accepted: list[str] = []
    errors: list[str] = []

    for item in items:
        if not isinstance(item, dict):
            continue
        serial = normalize_serial(item.get("serial", ""))
        if not serial:
            continue
        serials.append(serial)
        product = products.find_active_by_serial(serial)
        row = product_dict(product) if product else None
        if product is None or row is None:
            errors.append(f"{serial} : produit introuvable.")
            continue
        if row.get("statut") != FINISHED_MANUFACTURING_STATUS:
            errors.append(f"{serial} : statut fin de fabrication requis.")
            continue
        if not row.get("date_fab") or not row.get("ordre_fabrication"):
            errors.append(f"{serial} : fiche fin fabrication incomplete.")
            continue
        custom_values = custom_values_from_item(item, logistique_fields)
        custom_old, custom_new, custom_changed = (
            fields.save_values(product.id, custom_values, user) if custom_values else ({}, {}, False)
        )
        if custom_changed:
            logger.log(user, serial, "custom_fields_updated", custom_old, custom_new)
        accepted.append(serial)

    unique_serials = list(dict.fromkeys(serials))
    if not accepted:
        return ResultatBundleMobile(serials=unique_serials, errors=errors, accepted=False)

    bundle = BundleRepository(db).create_bundle(accepted, label, user)
    if bundle is None:
        db.rollback()
        return ResultatBundleMobile(
            serials=unique_serials, errors=errors, accepted=True, echec_creation=True
        )
    # Bundle en fin de fab : GROUPE + met en STOCK, sans expédier.
    count = products.set_emplacement(accepted, STOCK_LOCATION, user)
    logger.log(
        user, bundle.serial, "bundle_created", None,
        {"products": accepted, "count": len(accepted), "label": label, "stocked": count},
    )
    db.commit()
    return ResultatBundleMobile(
        serials=unique_serials,
        errors=errors,
        accepted=True,
        bundle_serial=bundle.serial,
        count=count,
    )
