"""Cas d'usage : valider les fiches de fin de fabrication d'un lot.

Couche : application. Module métier : fin de fabrication.
Porte la transaction de l'action « Valider » : pour chaque produit sélectionné,
contrôle les champs obligatoires (production + spécifiques sous-ensemble/référence),
finalise la fiche (statut « Produit fabriqué »), enregistre les champs saisis,
journalise, et crée la fiche de fin de fabrication persistée (snapshot du lot
réellement validé), puis commit.

Dépendances : ``ProductRepository`` (finalisation), ``ProductFieldRepository``
(champs), ``ManufacturingSheetRepository`` (fiche persistée), ``ProductLogger``.

Effets de bord : écritures BD (statut produits, valeurs de champs, fiche persistée,
journaux) + ``commit``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.application.manufacturing.champs_fabrication import (
    custom_values_for_product,
    sheet_entry,
)
from app.domain.models import User
from app.domain.repositories import (
    ManufacturingSheetRepository,
    ProductFieldRepository,
    ProductLogger,
    ProductRepository,
    product_dict,
)

from app.application.reference_labels import attach_reference_labels


@dataclass
class ResultatValidationFiches:
    """Résultat de la validation d'un lot de fiches de fin de fabrication.

    ``saved`` : nombre de fiches validées ; ``sheet_serial`` : n° de la fiche
    persistée créée (vide si aucune) ; ``errors`` : messages d'erreur par produit
    (produit introuvable, champ obligatoire, QC non OK…), affichés par la route.
    """

    saved: int
    sheet_serial: str
    errors: list[str] = field(default_factory=list)


def valider_fiches_fabrication(
    db: Session, form, user: User, serials: list[str]  # type: ignore[no-untyped-def]
) -> ResultatValidationFiches:
    """Valide les fiches de fin de fabrication des ``serials`` sélectionnés.

    Préconditions : ``serials`` déjà normalisés et non vides ; CSRF/permissions
    vérifiés par la route. Porte le ``commit`` final (SKILL §10).
    """
    products = ProductRepository(db)
    field_repo = ProductFieldRepository(db)
    logger = ProductLogger(db)
    production_fields = field_repo.active_fields("production")
    rows_by_serial = {row["serial"]: row for row in products.active_by_serials(serials)}
    # Réf + Désignation (colonnes obligatoires du PDF) : les lignes portent
    # reference_id → on résout code + désignation en un appel groupé.
    attach_reference_labels(db, list(rows_by_serial.values()))
    # Colonnes du PDF « Fiche de fin de fabrication » = champs GLOBAUX + champs
    # SPÉCIFIQUES marqués « afficher dans la fiche » (show_in_manufacturing_sheet),
    # pour les sous-ensembles présents dans la sélection. Opt-in : par défaut aucun
    # spécifique. (toggle récupéré de feat/batch-specific-sheet-fields)
    # Portée référence (v2.48.0) : on résout par (sous-ensemble, référence) du produit
    # afin d'inclure aussi les champs PROPRES à la référence marqués « afficher »
    # (pas seulement les champs communs du sous-ensemble, reference_id NULL).
    sheet_specific_fields: list[dict[str, Any]] = []
    _seen_sheet_ids: set[int] = set()
    _sheet_spec_cache: dict[tuple[int, int], list] = {}
    for _row in rows_by_serial.values():
        _cat = int(_row.get("sous_ensemble_id") or 0)
        if not _cat:
            continue
        _ref = int(_row.get("reference_id") or 0)
        _key = (_cat, _ref)
        if _key not in _sheet_spec_cache:
            _sheet_spec_cache[_key] = [
                f
                for f in field_repo.active_specific_fields(_cat, "production", _ref or None)
                if f.get("show_in_manufacturing_sheet")
            ]
        for f in _sheet_spec_cache[_key]:
            if int(f["id"]) not in _seen_sheet_ids:
                sheet_specific_fields.append(f)
                _seen_sheet_ids.add(int(f["id"]))
    sheet_fields = production_fields + sheet_specific_fields
    field_ids = [int(field_def["id"]) for field_def in sheet_fields]
    saved = 0
    errors: list[str] = []
    validated_entries: list[dict[str, Any]] = []
    batch_date = str(form.get("batch_date_fab", "")).strip()
    batch_order = str(form.get("batch_ordre_fabrication", "")).strip()

    for serial in serials:
        row = rows_by_serial.get(serial)
        if not row:
            errors.append(f"{serial} : produit introuvable.")
            continue
        date_fab = (batch_date or str(form.get(f"date_fab_{serial}", "")).strip())[:50]
        ordre_fabrication = (
            batch_order or str(form.get(f"ordre_fabrication_{serial}", "")).strip()
        )[:150]
        if not date_fab or not ordre_fabrication:
            errors.append(f"{serial} : date fabrication et ordre fabrication obligatoires.")
            continue
        old_product = products.find_active_by_serial(serial)
        old_snapshot = product_dict(old_product)
        # v2.2.0 : blocage si un champ obligatoire (rattache a l'etape
        # "fin de fabrication") n'est pas rempli. On accepte la valeur soumise
        # dans ce lot OU une valeur deja enregistree pour ce produit.
        # v2.19.0 : on inclut aussi les champs spécifiques au sous-ensemble du
        # produit (saisis sur la fiche) → eux aussi obligatoires en fin de fab.
        # v2.23.5 : on COLLECTE désormais ces champs spécifiques (en plus des
        # globaux) pour qu'ils soient enregistrés ET satisfassent le blocage
        # ci-dessous (sinon un champ spécifique obligatoire = deadlock).
        category_id = (old_product.sous_ensemble_id if old_product else None) or row.get("sous_ensemble_id")
        # Deux niveaux (v2.33.0) : inclure les champs propres à la référence du
        # produit → collectés ET exigés en fin de fab au même titre que les communs.
        reference_id = (old_product.reference_id if old_product else None) or row.get("reference_id")
        product_fields = production_fields + field_repo.active_specific_fields(
            category_id, "production", reference_id=reference_id
        )
        custom_values = custom_values_for_product(form, product_fields, serial)
        missing = field_repo.missing_required_labels(
            "production",
            custom_values,
            field_repo.values_for_product(old_product.id) if old_product else {},
            category_id=category_id,
            reference_id=reference_id,
        )
        if missing:
            errors.append(f"{serial} : champ(s) obligatoire(s) a remplir : {', '.join(missing)}.")
            continue
        changed = products.finalize_manufacturing_sheet(serial, date_fab, ordre_fabrication, user)
        if not changed:
            errors.append(f"{serial} : fiche non validee, verifie que le controle qualite est OK.")
            continue
        db.flush()
        product = products.find_active_by_serial(serial)
        custom_old, custom_new, custom_changed = (
            field_repo.save_values(product.id, custom_values, user)
            if product and custom_values
            else ({}, {}, False)
        )
        db.flush()
        logger.log(user, serial, "manufacturing_sheet_completed", old_snapshot, products.find_active_by_serial(serial))
        if custom_changed:
            logger.log(user, serial, "custom_fields_updated", custom_old, custom_new)
        # Instantane pour la fiche persistee : valeurs finales enregistrees.
        final_values = field_repo.values_for_product(product.id) if product else {}
        validated_entries.append(
            sheet_entry(row, serial, date_fab, ordre_fabrication, field_ids, final_values)
        )
        saved += 1

    # v2.6.0 : la validation cree AUSSI la fiche de fin de fabrication persistee
    # (snapshot du lot reellement valide), consultable dans l'onglet dedie.
    sheet_serial = ""
    if validated_entries:
        sheet = ManufacturingSheetRepository(db).create_from_entries(
            fields=sheet_fields,
            entries=validated_entries,
            user=user,
            ordre_fabrication=batch_order,
            date_fab=batch_date,
        )
        if sheet is not None:
            sheet_serial = sheet.serial
            logger.log(
                user,
                sheet_serial,
                "manufacturing_sheet_created",
                None,
                {"count": len(validated_entries), "ordre_fabrication": batch_order},
            )

    db.commit()
    return ResultatValidationFiches(saved=saved, sheet_serial=sheet_serial, errors=errors)
