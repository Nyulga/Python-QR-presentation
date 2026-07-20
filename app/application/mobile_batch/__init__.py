"""Cas d'usage BATCH de l'API mobile 1.2 (durcissement C4).

Couche : application. Module métier : API mobile (opérations de lot).

Deux opérations de lot, avec l'atomicité PAR INVARIANT MÉTIER figée avec Codex
(docs/api/MOBILE_API_1_2.md) et un FORMAT DE RÉPONSE UNIQUE
(``{status, results:[…]}``) :

- ``verifier_scans_lot`` (capacité ``batch.scan_check``) : vérification en LOT de
  numéros scannés. LECTURE seule → succès PARTIEL, un résultat par élément
  (l'ordre d'entrée est préservé). Aucun écrit, aucune transaction.
- ``transition_statut_lot`` (capacité ``batch.status_transition``) : transition de
  statut d'un lot homogène → TOUT-OU-RIEN. Un seul élément invalide ⇒ AUCUNE
  écriture (la réponse détaille quand même chaque élément fautif). NE COMMIT PAS :
  la transaction (et l'idempotence) sont possédées par ``execute_idempotent``
  (SKILL §10). Portée 1.2 : ``target = "stock"`` (entrée en stock d'un lot
  « Produit fabriqué »), réutilisant les préconditions validées de
  ``mettre_en_stock_mobile`` ; d'autres cibles pourront s'ajouter de façon
  additive sans casser le contrat.

Format d'un résultat (``results[]``) : ``client_item_id`` (écho de l'entrée,
peut être ``null``), ``serial``, ``status`` (``ok`` / ``error`` / ``not_applied``),
``error_code`` (``null`` si succès) et ``message``.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from sqlalchemy.orm import Session

from app.core.security import normalize_serial
from app.domain.constants import (
    FINISHED_MANUFACTURING_STATUS,
    SAV_STATUS,
    SHIPPED_STATUS,
    STOCK_LOCATION,
)
from app.domain.models import User
from app.domain.repositories import ProductLogger, ProductRepository, product_dict
from app.domain.services import scan_status_payload

# Cibles de transition supportées par le contrat 1.2. Volontairement restreint :
# une valeur inconnue est un bug client → 400 (jamais une transition non prévue).
#   - "stock"      : entrée en stock d'un lot « Produit fabriqué » ;
#   - "return_sav" : retour SAV d'un lot EXPÉDIÉ (addendum C4, motif optionnel).
_SUPPORTED_TARGETS = {"stock", "return_sav"}

# Borne du motif de retour SAV (texte libre journalisé).
_MOTIF_MAX_LEN = 500


def _result(
    client_item_id: Any,
    serial: str,
    status: str,
    error_code: str | None = None,
    message: str = "",
) -> dict[str, Any]:
    return {
        "client_item_id": client_item_id,
        "serial": serial,
        "status": status,
        "error_code": error_code,
        "message": message,
    }


def _iter_items(items: list[Any]) -> Iterator[tuple[Any, str, Any]]:
    """Itère les éléments d'un lot en préservant l'ordre et l'écho ``client_item_id``.

    Rend ``(client_item_id, serial, raw_item)``. Un élément non-``dict`` est
    remonté avec ``serial=""`` pour être marqué en erreur par l'appelant (jamais
    ignoré silencieusement : le contrat aligne ``results[]`` sur l'entrée).
    """
    for item in items:
        if not isinstance(item, dict):
            yield None, "", item
            continue
        client_item_id = item.get("client_item_id")
        serial = normalize_serial(item.get("serial", ""))
        yield client_item_id, serial, item


def verifier_scans_lot(db: Session, user: User, items: list[Any]) -> tuple[int, dict[str, Any]]:
    """Vérifie un lot de numéros scannés (LECTURE, succès partiel).

    Renvoie ``(200, {status, results})`` : ``status`` global vaut ``ok`` si tous
    les éléments sont exploitables, ``partial`` si au moins un est en erreur
    (numéro vide/malformé). Chaque résultat porte le payload de scan sous ``data``
    pour les numéros valides.
    """
    products = ProductRepository(db)
    results: list[dict[str, Any]] = []
    any_error = False
    for client_item_id, serial, _raw in _iter_items(items):
        if not serial:
            any_error = True
            results.append(
                _result(client_item_id, "", "error", "invalid_serial", "Numero manquant ou invalide.")
            )
            continue
        product = products.find_any_by_serial(serial)
        entry = _result(client_item_id, serial, "ok", None, "")
        entry["data"] = scan_status_payload(product, serial, user)
        results.append(entry)
    status = "partial" if any_error else "ok"
    return 200, {"status": status, "results": results}


def _validate_stock(row: dict[str, Any]) -> tuple[str | None, str]:
    """Précondition entrée en stock (identique à ``mettre_en_stock_mobile``)."""
    if row.get("statut") != FINISHED_MANUFACTURING_STATUS:
        return "wrong_status", "Statut fin de fabrication requis."
    if not row.get("date_fab") or not row.get("ordre_fabrication"):
        return "incomplete_sheet", "Fiche fin fabrication incomplete."
    return None, ""


def _validate_return_sav(row: dict[str, Any]) -> tuple[str | None, str]:
    """Précondition retour SAV (addendum C4) : le produit doit être EXPÉDIÉ."""
    if row.get("statut") != SHIPPED_STATUS:
        return "wrong_status", "Seul un produit expedie peut etre retourne en SAV."
    return None, ""


def transition_statut_lot(
    db: Session, user: User, target: str, items: list[Any], motif: str = ""
) -> tuple[int, dict[str, Any]]:
    """Transition de statut d'un lot homogène — TOUT-OU-RIEN (ne commit pas).

    Cibles 1.2 :
    - ``"stock"`` : entrée en stock d'un lot « Produit fabriqué » (préconditions de
      ``mettre_en_stock_mobile`` : actif, statut fin de fab, fiche complète) ;
    - ``"return_sav"`` (addendum C4) : retour SAV d'un lot EXPÉDIÉ → statut ``SAV``,
      avec un ``motif`` OPTIONNEL (texte libre borné) journalisé par produit. Un
      ``motif`` par item l'emporte sur le ``motif`` global du lot.

    Si UN SEUL produit échoue la validation, AUCUNE écriture n'est faite : la
    réponse renvoie ``status="rejected"`` et détaille chaque élément (fautif →
    ``error`` ; valide mais non appliqué → ``not_applied``). Sinon la transition
    est appliquée et ``status="ok"``.

    Les écritures et journaux restent en attente de ``commit`` (possédé par
    ``execute_idempotent``) → l'opération et sa clé d'idempotence persistent
    ensemble ou pas du tout.
    """
    clean_target = str(target or "").strip().lower()
    if clean_target not in _SUPPORTED_TARGETS:
        from app.core.security import ApiError

        raise ApiError(
            400,
            f"Cible de transition non supportee : {clean_target or '(vide)'}.",
            "batch_target_unsupported",
        )

    batch_motif = str(motif or "").strip()[:_MOTIF_MAX_LEN]
    validator = _validate_stock if clean_target == "stock" else _validate_return_sav
    products = ProductRepository(db)

    # 1) Validation de TOUT le lot AVANT la moindre écriture (atomicité).
    #    ``valid`` collecte (serial, motif résolu) pour l'application.
    validations: list[tuple[Any, str, bool, str | None, str]] = []
    valid: list[tuple[str, str]] = []
    all_valid = True
    for client_item_id, serial, raw in _iter_items(items):
        if not serial:
            all_valid = False
            validations.append((client_item_id, "", False, "invalid_serial", "Numero manquant ou invalide."))
            continue
        product = products.find_active_by_serial(serial)
        row = product_dict(product) if product else None
        if product is None or row is None:
            all_valid = False
            validations.append((client_item_id, serial, False, "not_found", "Produit introuvable."))
            continue
        error_code, message = validator(row)
        if error_code:
            all_valid = False
            validations.append((client_item_id, serial, False, error_code, message))
            continue
        item_motif = str((raw.get("motif") if isinstance(raw, dict) else "") or "").strip()
        validations.append((client_item_id, serial, True, None, ""))
        valid.append((serial, (item_motif or batch_motif)[:_MOTIF_MAX_LEN]))

    # 2a) Rejet global : aucune écriture, on détaille chaque élément.
    if not all_valid:
        results = [
            _result(
                client_item_id,
                serial,
                "error" if not ok else "not_applied",
                error_code if not ok else None,
                message if not ok else "Non applique : le lot a ete rejete (tout-ou-rien).",
            )
            for client_item_id, serial, ok, error_code, message in validations
        ]
        return 200, {"status": "rejected", "results": results}

    # 2b) Lot entièrement valide : application (une opération par cible).
    if clean_target == "stock":
        valid_serials = [serial for serial, _m in valid]
        applied = products.set_emplacement(valid_serials, STOCK_LOCATION, user)
        ProductLogger(db).log(
            user, "*", "stock_entry", None, {"serials": valid_serials, "count": applied, "batch": target}
        )
        ok_message = "Entre en stock."
    else:  # return_sav
        logger = ProductLogger(db)
        applied = 0
        for serial, item_motif in valid:
            old_snapshot = product_dict(products.find_active_by_serial(serial))
            applied += products.update_status(serial, SAV_STATUS, user)
            db.flush()
            # Journalisation par produit : transition Expédié → SAV + motif.
            logger.log(
                user,
                serial,
                "status_changed",
                old_snapshot,
                {"statut": SAV_STATUS, "from": SHIPPED_STATUS, "motif": item_motif, "reason": "return_sav"},
            )
        ok_message = "Retour SAV enregistre."

    results = [
        _result(client_item_id, serial, "ok", None, ok_message)
        for client_item_id, serial, _ok, _ec, _msg in validations
    ]
    return 200, {"status": "ok", "applied": applied, "results": results}
