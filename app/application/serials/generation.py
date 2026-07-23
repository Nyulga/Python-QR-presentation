"""Cas d'usage : génération de numéros de série.

Couche : application. Module métier : numéros de série.
Porte la transaction de la génération : valide les paramètres (préfixe, quantité,
numéro de départ), construit la plage, refuse les doublons, insère les produits
générés, crée l'enregistrement de génération, journalise, puis commit (ou rollback
si erreur). La construction des lignes affichées (URL QR) reste en présentation.

Effets de bord : écritures BD (produits générés, génération, journal) + commit/rollback.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.security import is_valid_serial_prefix, normalize_serial
from app.domain.repositories import (
    ProductLogger,
    ProductRepository,
    SerialGenerationRepository,
)
from app.domain.services import SerialService
from app.domain.services.serial_service import SERIAL_LENGTH_ERROR

MAX_SERIAL_QUANTITY = 5000
# Largeur par defaut du numero sequentiel simple (sans prefixe ni famille).
# Reduite automatiquement par ``SerialService`` si le prefixe consomme une part
# du plafond de 10 caracteres (lot R2).
SIMPLE_SERIAL_WIDTH = 7


def _parse_quantity(raw: object) -> tuple[int, str | None]:
    try:
        quantity = int(str(raw or "").strip())
    except ValueError:
        return 0, "Quantite invalide. Saisis un nombre entier."
    if quantity < 1:
        return quantity, "Quantite invalide. Minimum 1 numero."
    if quantity > MAX_SERIAL_QUANTITY:
        return quantity, f"Quantite invalide. Maximum {MAX_SERIAL_QUANTITY} numeros."
    return quantity, None


def generer_numeros_serie(db: Session, user, form) -> tuple[list[str], list[str], int | None]:  # type: ignore[no-untyped-def]
    """Génère et persiste une plage de numéros de série.

    Retour : ``(serials, errors, generation_id)`` — ``serials`` non vide seulement
    en cas de succès complet (la route en construit les lignes affichées avec
    l'URL QR) ; ``errors`` = messages de validation/doublon ; ``generation_id`` =
    identifiant de la génération créée (ou ``None``). Commit si succès, rollback sinon.
    """
    products = ProductRepository(db)
    quantity, quantity_error = _parse_quantity(form.get("quantite"))
    prefix = normalize_serial(form.get("prefixe", ""))
    separator = ""
    start_raw = normalize_serial(form.get("numero_depart", ""))
    errors: list[str] = []

    # Prefixe facultatif : sans prefixe, generation sequentielle simple
    # (ex. 00000001, 00000002...). S'il est fourni, il doit rester valide.
    if prefix and not is_valid_serial_prefix(prefix):
        errors.append("Prefixe invalide. Utilise uniquement lettres, chiffres, tiret ou underscore.")
    elif SerialService.available_number_width(prefix, separator) < 1:
        # Prefixe si long qu'il ne reste plus un seul chiffre sous le plafond.
        errors.append(SERIAL_LENGTH_ERROR)
    if quantity_error:
        errors.append(quantity_error)

    # Numero de depart facultatif : si vide, on calcule automatiquement le
    # prochain numero disponible pour ce prefixe (ou global si sans prefixe).
    if not start_raw:
        if not errors:
            start_raw = SerialService(products).next_parts(
                prefix, separator, preferred_width=SIMPLE_SERIAL_WIDTH
            )["raw"]
    else:
        try:
            SerialService.split_start(start_raw)
        except ValueError:
            errors.append(
                "Numero de depart invalide. Il doit se terminer par des chiffres, "
                "par exemple 00001 ou A00001."
            )

    # Plafond etiquette (lot R2) : verifie la serie la PLUS LONGUE de la plage,
    # que le depart soit saisi ou calcule automatiquement. Refus AVANT toute
    # insertion : pas de generation partielle.
    if not errors and SerialService.range_exceeds_max_length(
        prefix, separator, start_raw, quantity
    ):
        errors.append(SERIAL_LENGTH_ERROR)

    generation = None
    generated: list[str] = []
    if not errors:
        serials = SerialService(products).build_range(prefix, separator, start_raw, quantity)
        existing = products.existing_serials(serials)
        if existing:
            errors.append(
                "Generation annulee : doublon(s) deja presents : "
                + ", ".join(existing[:10])
                + ("..." if len(existing) > 10 else "")
            )
        else:
            for serial in serials:
                products.insert_generated(serial, user)
            generated = serials
            generation = SerialGenerationRepository(db).create(user, prefix, serials)
            ProductLogger(db).log(
                user,
                serials[0],
                "serials_generated",
                None,
                {
                    "generation_id": generation.id,
                    "quantity": len(serials),
                    "prefix": prefix,
                    "separator": separator,
                    "first_serial": serials[0],
                    "last_serial": serials[-1],
                },
            )

    if errors:
        db.rollback()
        return [], errors, None
    db.commit()
    return generated, errors, generation.id if generation else None


def generer_numeros_serie_mobile(db: Session, user, data) -> tuple[list[str], list[str], int | None]:  # type: ignore[no-untyped-def]
    """Génère une plage de numéros de série pour l'API **mobile**, puis commit/rollback.

    Contrairement au canal web (``generer_numeros_serie``), le mobile impose un
    **préfixe obligatoire** et **n'auto-calcule pas** le numéro de départ (toujours
    validé). Comportement transplanté à l'identique depuis la route
    ``POST /api/mobile/serials/generate`` (contrat APK).

    Retour : ``(serials, errors, generation_id)`` — ``serials`` non vide seulement
    en cas de succès (la route en construit les lignes affichées avec l'URL QR).
    Effets de bord : produits générés, génération, journal ; commit si succès,
    rollback sinon.
    """
    products = ProductRepository(db)
    quantity, quantity_error = _parse_quantity(data.get("quantite"))
    prefix = normalize_serial(data.get("prefixe", ""))
    separator = ""
    start_raw = normalize_serial(data.get("numero_depart", ""))
    errors: list[str] = []

    if not prefix:
        errors.append("Prefixe obligatoire.")
    elif not is_valid_serial_prefix(prefix):
        errors.append("Prefixe invalide. Utilise uniquement lettres, chiffres, tiret ou underscore.")
    elif SerialService.available_number_width(prefix, separator) < 1:
        errors.append(SERIAL_LENGTH_ERROR)
    if quantity_error:
        errors.append(quantity_error)
    try:
        SerialService.split_start(start_raw)
    except ValueError:
        errors.append(
            "Numero de depart invalide. Il doit se terminer par des chiffres, "
            "par exemple 00001 ou A00001."
        )

    # Plafond etiquette (lot R2) : meme regle et meme message que le canal web.
    if not errors and SerialService.range_exceeds_max_length(
        prefix, separator, start_raw, quantity
    ):
        errors.append(SERIAL_LENGTH_ERROR)

    generation = None
    generated: list[str] = []
    if not errors:
        serials = SerialService(products).build_range(prefix, separator, start_raw, quantity)
        existing = products.existing_serials(serials)
        if existing:
            errors.append(
                "Generation annulee : doublon(s) deja presents : "
                + ", ".join(existing[:10])
                + ("..." if len(existing) > 10 else "")
            )
        else:
            for serial in serials:
                products.insert_generated(serial, user)
            generated = serials
            generation = SerialGenerationRepository(db).create(user, prefix, serials)
            ProductLogger(db).log(
                user,
                serials[0],
                "serials_generated",
                None,
                {
                    "generation_id": generation.id,
                    "quantity": len(serials),
                    "prefix": prefix,
                    "separator": separator,
                    "first_serial": serials[0],
                    "last_serial": serials[-1],
                },
            )

    if errors:
        db.rollback()
        return [], errors, None
    db.commit()
    return generated, errors, generation.id if generation else None
