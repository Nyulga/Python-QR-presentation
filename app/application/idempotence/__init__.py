"""Cas d'usage transverse : execution IDEMPOTENTE d'une operation mobile (C4).

Couche : application. Module metier : API mobile (endpoints batch mutants).
Porte la transaction (SKILL §10) : l'operation metier et la ligne d'idempotence
sont ecrites puis validees ENSEMBLE (``commit`` unique) — atomicite stricte.

Contrat (decisions figees avec Codex, docs/api/MOBILE_API_1_2.md) :
- en-tete ``Idempotency-Key`` UUID, scope ``(utilisateur, endpoint)``, retention
  7 jours (``settings.idempotency_retention_days``) ;
- rejeu (meme cle + meme corps) → reponse d'origine renvoyee TELLE QUELLE
  (octets stockes, jamais recalcules) ;
- meme cle + corps different → 409 ``idempotency_payload_mismatch`` ;
- cle expiree → 409 ``idempotency_key_expired`` (jamais de re-execution
  silencieuse) ;
- cle absente → operation executee normalement, sans persistance d'idempotence.

Concurrence : l'unicite ``(scope, endpoint, cle)`` serialise deux rejeux
simultanes. Le perdant (``IntegrityError`` au commit) annule ses propres
ecritures puis rejoue la reponse deja persistee par le gagnant — jamais de
double application.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import ApiError
from app.domain.models import User
from app.domain.repositories import IdempotencyRepository


@dataclass
class IdempotentOutcome:
    """Reponse prete a envoyer : ``body`` est la chaine JSON exacte a renvoyer.

    ``replayed`` : vrai si la reponse provient d'une execution anterieure (rejeu),
    faux si l'operation vient d'etre executee. La route serialise ``body`` tel
    quel (``Response(body, media_type="application/json")``) pour garantir une
    reponse IDENTIQUE OCTET A OCTET entre l'appel d'origine et son rejeu.
    """

    status_code: int
    body: str
    replayed: bool


def _utcnow_naive() -> datetime:
    """UTC sans fuseau : la colonne ``DateTime`` est naive (MySQL/SQLite) — on
    compare donc naive a naive, jamais aware a naive (qui leverait TypeError)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def canonical_request_hash(payload: Any) -> str:
    """Empreinte sha256 STABLE du corps de requete (independante de l'ordre des cles).

    Sert a detecter un rejeu avec un corps different (409 mismatch). La
    canonisation (``sort_keys``) rend l'empreinte insensible a l'ordre de
    serialisation cote client.
    """
    canonical = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _dump_response(response: Any) -> str:
    """Serialise la reponse UNE seule fois (stockee + renvoyee a l'identique)."""
    return json.dumps(response, ensure_ascii=False, separators=(",", ":"), default=str)


def _validate_key(raw_key: str) -> str:
    """Normalise/valide l'en-tete ``Idempotency-Key`` (UUID). 400 sinon."""
    clean = str(raw_key or "").strip()
    try:
        # Accepte tout UUID valide (v4 attendu cote APK) ; rejette le reste.
        return str(uuid.UUID(clean))
    except (ValueError, AttributeError, TypeError):
        raise ApiError(
            400, "Idempotency-Key invalide (UUID attendu).", "idempotency_key_invalid"
        ) from None


def execute_idempotent(
    db: Session,
    *,
    user: User,
    endpoint: str,
    idempotency_key: str | None,
    request_payload: Any,
    operation: Callable[[], tuple[int, Any]],
) -> IdempotentOutcome:
    """Execute ``operation`` une seule fois par ``(utilisateur, endpoint, cle)``.

    ``operation`` renvoie ``(status_code, reponse)`` et NE DOIT PAS committer :
    cette fonction possede la transaction et valide l'operation + la ligne
    d'idempotence en un seul ``commit``. Toute ``ApiError`` levee par
    ``operation`` (erreur de protocole/validation) se propage SANS etre persistee.
    """
    repo = IdempotencyRepository(db)
    now = _utcnow_naive()

    if not idempotency_key:
        # Pas d'en-tete : execution normale, aucune persistance d'idempotence.
        status_code, response = operation()
        db.commit()
        return IdempotentOutcome(status_code, _dump_response(response), replayed=False)

    key = _validate_key(idempotency_key)
    request_hash = canonical_request_hash(request_payload)

    existing = repo.find(user.id, endpoint, key)
    if existing is not None:
        if existing.expires_at <= now:
            raise ApiError(
                409,
                "Cle d'idempotence expiree : relance l'operation avec une nouvelle cle.",
                "idempotency_key_expired",
            )
        if existing.request_hash != request_hash:
            raise ApiError(
                409,
                "Cle d'idempotence deja utilisee avec un corps different.",
                "idempotency_payload_mismatch",
            )
        # Rejeu legitime : on renvoie la reponse d'origine, octet a octet.
        return IdempotentOutcome(existing.status_code, existing.response_json, replayed=True)

    # Premiere execution pour cette cle.
    status_code, response = operation()
    body = _dump_response(response)
    expires_at = now + timedelta(days=int(get_settings().idempotency_retention_days))
    # Ménage best-effort des cles perimees (dans la meme transaction).
    repo.purge_expired(now)
    try:
        repo.store(
            scope_user_id=user.id,
            endpoint=endpoint,
            key=key,
            request_hash=request_hash,
            status_code=status_code,
            response_json=body,
            expires_at=expires_at,
        )
        db.commit()
    except IntegrityError:
        # Rejeu concurrent : un autre appel a persiste la meme cle entre notre
        # lecture et notre ecriture. On annule NOS ecritures (aucune double
        # application) et on rejoue la reponse deja gagnante.
        db.rollback()
        winner = repo.find(user.id, endpoint, key)
        if winner is None:  # pragma: no cover - course impossible en pratique
            raise
        return IdempotentOutcome(winner.status_code, winner.response_json, replayed=True)

    return IdempotentOutcome(status_code, body, replayed=False)
