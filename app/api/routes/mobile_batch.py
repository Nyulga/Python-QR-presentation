"""API JSON : endpoints BATCH de l'application mobile 1.2 (durcissement C4).

Couche présentation de l'API mobile. Nouveau routeur (monté sur ``/api``, DISTINCT
du sous-paquet ``app.api.routes.mobile`` dont le contrat de routes est figé par
test) : ajouter ici n'impacte PAS l'APK 1.1.2. Les opérations, transactions et
l'atomicité vivent dans ``app/application/mobile_batch`` et
``app/application/idempotence`` (SKILL §10/§15) ; la route se limite au parsing,
à l'en-tête ``Idempotency-Key`` et à la réponse.

Contrat complet : docs/api/MOBILE_API_1_2.md.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import Response

from app.application.idempotence import execute_idempotent
from app.application.mobile_batch import transition_statut_lot, verifier_scans_lot
from app.api.routes.request_parsing import request_data
from app.core.auth import require_api_user
from app.core.database import get_db
from app.core.security import ApiError, verify_api_csrf

router = APIRouter()


def _items(data: dict) -> list:
    items = data.get("items")
    if not isinstance(items, list):
        raise ApiError(400, "Liste 'items' manquante.")
    if not items:
        raise ApiError(400, "Liste 'items' vide.")
    return items


@router.post("/mobile/batch/scan/check", name="api_mobile_batch_scan_check")
async def mobile_batch_scan_check(request: Request, db: Session = Depends(get_db)):
    """Vérifie un LOT de numéros scannés en un appel (capacité ``batch.scan_check``).

    LECTURE seule → succès PARTIEL : ``{status, results:[…]}`` avec un résultat par
    élément, dans l'ordre d'entrée, chaque numéro valide portant son payload de
    scan sous ``data``. Remplace les N appels séquentiels à ``/mobile/scan/check``.
    """
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_api_user(request, db, permission="scan.utiliser")
    status_code, response = verifier_scans_lot(db, user, _items(data))
    return Response(
        content=__dumps(response), status_code=status_code, media_type="application/json"
    )


@router.post("/mobile/batch/status", name="api_mobile_batch_status")
async def mobile_batch_status(request: Request, db: Session = Depends(get_db)):
    """Transition de statut d'un lot homogène — TOUT-OU-RIEN (capacité
    ``batch.status_transition``), idempotente.

    Corps JSON : ``target`` (``"stock"`` ou ``"return_sav"`` en 1.2), ``items``
    (``client_item_id`` + ``serial`` [+ ``motif`` optionnel pour ``return_sav``]),
    ``motif`` optionnel de lot. En-tête ``Idempotency-Key`` (UUID) OPTIONNEL : un
    rejeu à l'identique renvoie la réponse d'origine ; même clé + corps différent →
    409 ``idempotency_payload_mismatch`` ; clé expirée → 409
    ``idempotency_key_expired``. Un seul élément invalide ⇒ AUCUNE écriture
    (``status="rejected"``).
    """
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_api_user(request, db, permission="scan.utiliser")
    items = _items(data)
    target = str(data.get("target") or "stock").strip().lower()
    motif = str(data.get("motif") or "")
    idempotency_key = request.headers.get("Idempotency-Key")

    outcome = execute_idempotent(
        db,
        user=user,
        endpoint="mobile.batch.status",
        idempotency_key=idempotency_key,
        # Empreinte SÉMANTIQUE (hors csrf_token / en-têtes volatils) : ce qui doit
        # rendre deux rejeux « identiques » ou « en conflit » (motif inclus).
        request_payload={"target": target, "items": items, "motif": motif},
        operation=lambda: transition_statut_lot(db, user, target, items, motif),
    )
    return Response(
        content=outcome.body,
        status_code=outcome.status_code,
        media_type="application/json",
        headers={"X-Idempotent-Replayed": "true" if outcome.replayed else "false"},
    )


def __dumps(response: object) -> str:
    # Sérialisation unique (cohérente avec l'idempotence) ; import local pour
    # garder le module de route mince.
    import json

    return json.dumps(response, ensure_ascii=False, separators=(",", ":"), default=str)
