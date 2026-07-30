"""Repository SQL de la boîte aux lettres SAV du portail (migration portail 0003).

Couche : infrastructure (implémente ``PortalSavRequestRepositoryPort``).
Base : ``apsys_qr_portal`` — SQL explicite, pas d'ORM (comme tous les
repositories portail).

Deux comptes SQL, deux surfaces :
- ``apsys_portal_public`` (application publique) : ``SELECT, INSERT`` sur
  ``portal_sav_requests``, ``INSERT`` seul sur ``portal_sav_request_photos`` —
  il ne peut donc appeler QUE ``count_submitted_since`` et ``deposit`` ;
- ``apsys_portal_admin`` (intranet) : DML complet — relève et marquage.

⛔ Décision PO D9 : rien ici ne crée de dossier RMA. ``collect_one`` ne fait que
recopier une demande dans la base principale et marquer son transit.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from sqlalchemy import bindparam, text
from sqlalchemy.engine import Engine

from app.domain.portal.entities import (
    PortalSavRequest,
    PortalSavRequestDraft,
    PortalSavRequestPhoto,
)
from app.domain.portal.rules import (
    COLLECT_STATE_COLLECTED,
    COLLECT_STATE_PENDING,
    utc_now,
)

_SELECT_REQUEST = """
    SELECT id, public_key, organization_id, account_id, portal_asset_id,
           normalized_serial, contact_name, contact_email, contact_phone,
           problem_description, photo_count, collect_state, submitted_at,
           collected_at, collected_demande_id
    FROM portal_sav_requests
"""

# Deux requêtes LITTÉRALES et complètes (jamais assemblées) : la variante sans
# ``content`` sert les listes et l'aperçu intranet, celle avec le binaire ne
# sert que la relève / le téléchargement d'UNE photo.
_SELECT_PHOTOS = """
    SELECT id, request_id, content_type, size_bytes, original_filename,
           transferred_at, created_at
    FROM portal_sav_request_photos
    WHERE request_id = :rid
      AND (:pending_only = 0 OR transferred_at IS NULL)
    ORDER BY id ASC
"""
_SELECT_PHOTOS_WITH_CONTENT = """
    SELECT id, request_id, content, content_type, size_bytes, original_filename,
           transferred_at, created_at
    FROM portal_sav_request_photos
    WHERE request_id = :rid
      AND (:pending_only = 0 OR transferred_at IS NULL)
    ORDER BY id ASC
"""


def _map_request(row: Any) -> PortalSavRequest:
    return PortalSavRequest(
        id=int(row["id"]),
        public_key=str(row["public_key"]),
        organization_id=int(row["organization_id"]),
        account_id=int(row["account_id"]),
        portal_asset_id=str(row["portal_asset_id"]),
        normalized_serial=str(row["normalized_serial"]),
        contact_name=str(row["contact_name"]),
        contact_email=str(row["contact_email"]),
        contact_phone=row["contact_phone"],
        problem_description=str(row["problem_description"] or ""),
        photo_count=int(row["photo_count"] or 0),
        collect_state=str(row["collect_state"]),
        submitted_at=row["submitted_at"],
        collected_at=row["collected_at"],
        collected_demande_id=(
            int(row["collected_demande_id"])
            if row["collected_demande_id"] is not None
            else None
        ),
    )


def _map_photo(row: Any, *, with_content: bool) -> PortalSavRequestPhoto:
    return PortalSavRequestPhoto(
        id=int(row["id"]),
        request_id=int(row["request_id"]),
        content_type=str(row["content_type"]),
        size_bytes=int(row["size_bytes"] or 0),
        original_filename=row["original_filename"],
        content=bytes(row["content"]) if with_content else None,
        transferred_at=row["transferred_at"],
        created_at=row["created_at"],
    )


class SqlPortalSavRequestRepository:
    """Accès SQL aux demandes SAV déposées depuis l'espace client."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    # ------------------------------------------------------------ côté PUBLIC

    def count_submitted_since(self, account_id: int, *, since: datetime) -> int:
        """Compteur du quota par compte (fenêtre glissante, en base).

        En base et non en mémoire, contrairement aux limiteurs de débit : un
        quota QUOTIDIEN doit survivre au redémarrage du conteneur public.
        """
        with self._engine.connect() as conn:
            total = conn.execute(
                text(
                    """
                    SELECT COUNT(*) FROM portal_sav_requests
                    WHERE account_id = :acc AND submitted_at >= :since
                    """
                ),
                {"acc": account_id, "since": since},
            ).scalar()
        return int(total or 0)

    def deposit(self, draft: PortalSavRequestDraft) -> PortalSavRequest:
        """Insère la demande ET ses photos dans UNE seule transaction."""
        with self._engine.begin() as conn:
            result = conn.execute(
                text(
                    """
                    INSERT INTO portal_sav_requests
                      (public_key, organization_id, account_id, portal_asset_id,
                       normalized_serial, contact_name, contact_email,
                       contact_phone, problem_description, photo_count,
                       collect_state, submitted_at)
                    VALUES (:key, :org, :acc, :pid, :serial, :name, :email,
                            :phone, :problem, :photos, :state, :at)
                    """
                ),
                {
                    "key": draft.public_key,
                    "org": draft.organization_id,
                    "acc": draft.account_id,
                    "pid": draft.portal_asset_id,
                    "serial": draft.normalized_serial,
                    "name": draft.contact_name,
                    "email": draft.contact_email,
                    "phone": draft.contact_phone,
                    "problem": draft.problem_description,
                    "photos": len(draft.photos),
                    "state": COLLECT_STATE_PENDING,
                    "at": draft.submitted_at,
                },
            )
            request_id = int(result.lastrowid or 0)
            for photo in draft.photos:
                conn.execute(
                    text(
                        """
                        INSERT INTO portal_sav_request_photos
                          (request_id, content, content_type, size_bytes,
                           original_filename, created_at)
                        VALUES (:rid, :content, :ctype, :size, :name, :at)
                        """
                    ),
                    {
                        "rid": request_id,
                        "content": photo.content or b"",
                        "ctype": photo.content_type,
                        "size": photo.size_bytes,
                        "name": photo.original_filename,
                        "at": draft.submitted_at,
                    },
                )
        return PortalSavRequest(
            id=request_id,
            public_key=draft.public_key,
            organization_id=draft.organization_id,
            account_id=draft.account_id,
            portal_asset_id=draft.portal_asset_id,
            normalized_serial=draft.normalized_serial,
            contact_name=draft.contact_name,
            contact_email=draft.contact_email,
            contact_phone=draft.contact_phone,
            problem_description=draft.problem_description,
            photo_count=len(draft.photos),
            collect_state=COLLECT_STATE_PENDING,
            submitted_at=draft.submitted_at,
        )

    # ----------------------------------------------------------- côté INTRANET

    def claim_next_pending(self, *, limit: int) -> list[PortalSavRequest]:
        """Demandes à relever, les plus anciennes d'abord (sans verrou)."""
        with self._engine.connect() as conn:
            rows = (
                conn.execute(
                    text(
                        _SELECT_REQUEST
                        + " WHERE collect_state = :state ORDER BY id ASC LIMIT :limit"
                    ),
                    {"state": COLLECT_STATE_PENDING, "limit": max(1, min(int(limit), 500))},
                )
                .mappings()
                .all()
            )
        return [_map_request(row) for row in rows]

    def collect_one(
        self,
        request_id: int,
        *,
        persist_to_intranet: Callable[[PortalSavRequest], int],
    ) -> PortalSavRequest | None:
        """Relève UNE demande : verrou → écriture intranet → marquage.

        Contrat détaillé (et son arbitrage « deux bases, pas de transaction
        distribuée ») : ``PortalSavRequestRepositoryPort.collect_one``.

        Le verrou de ligne est tenu PENDANT l'appel à ``persist_to_intranet``,
        qui écrit dans une AUTRE base : c'est ce qui sérialise deux relèves
        concurrentes. Aucun risque d'interblocage croisé — l'écriture intranet
        ne prend jamais de verrou sur la base portail.
        """
        with self._engine.begin() as conn:
            row = (
                conn.execute(
                    text(_SELECT_REQUEST + " WHERE id = :id FOR UPDATE"),
                    {"id": request_id},
                )
                .mappings()
                .first()
            )
            if row is None:
                return None
            request = _map_request(row)
            if request.collect_state != COLLECT_STATE_PENDING:
                return None  # déjà relevée par un autre passage : no-op

            demande_id = int(persist_to_intranet(request))
            collected_at = utc_now()
            conn.execute(
                text(
                    """
                    UPDATE portal_sav_requests
                    SET collect_state = :collected,
                        collected_at = :at,
                        collected_demande_id = :did
                    WHERE id = :id AND collect_state = :pending
                    """
                ),
                {
                    "collected": COLLECT_STATE_COLLECTED,
                    "at": collected_at,
                    "did": demande_id,
                    "id": request_id,
                    "pending": COLLECT_STATE_PENDING,
                },
            )
        return PortalSavRequest(
            id=request.id,
            public_key=request.public_key,
            organization_id=request.organization_id,
            account_id=request.account_id,
            portal_asset_id=request.portal_asset_id,
            normalized_serial=request.normalized_serial,
            contact_name=request.contact_name,
            contact_email=request.contact_email,
            contact_phone=request.contact_phone,
            problem_description=request.problem_description,
            photo_count=request.photo_count,
            collect_state=COLLECT_STATE_COLLECTED,
            submitted_at=request.submitted_at,
            collected_at=collected_at,
            collected_demande_id=demande_id,
        )

    def get_by_demande_id(self, demande_id: int) -> PortalSavRequest | None:
        """Demande portail à l'origine d'une ligne ``demandes_sav`` donnée."""
        with self._engine.connect() as conn:
            row = (
                conn.execute(
                    text(_SELECT_REQUEST + " WHERE collected_demande_id = :did LIMIT 1"),
                    {"did": demande_id},
                )
                .mappings()
                .first()
            )
        return _map_request(row) if row else None

    def photo_counts_by_demande_ids(self, demande_ids: list[int]) -> dict[int, int]:
        """``demandes_sav.id -> photo_count`` en UNE requête (liste intranet).

        Liste vide → aucune requête (un ``IN ()`` vide est une erreur de syntaxe
        sur MariaDB). Les identifiants sont convertis en entiers puis passés en
        paramètres liés étendus — jamais concaténés.
        """
        clean = sorted({int(value) for value in demande_ids if value})
        if not clean:
            return {}
        with self._engine.connect() as conn:
            rows = (
                conn.execute(
                    text(
                        """
                        SELECT collected_demande_id, photo_count
                        FROM portal_sav_requests
                        WHERE collected_demande_id IN :ids
                        """
                    ).bindparams(bindparam("ids", expanding=True)),
                    {"ids": clean},
                )
                .mappings()
                .all()
            )
        return {
            int(row["collected_demande_id"]): int(row["photo_count"] or 0)
            for row in rows
            if row["collected_demande_id"] is not None
        }

    def photos_of(
        self, request_id: int, *, with_content: bool, pending_transfer_only: bool = False
    ) -> list[PortalSavRequestPhoto]:
        """Photos d'une demande, binaire chargé UNIQUEMENT si demandé.

        Les DEUX variantes sont écrites en toutes lettres (aucun fragment SQL
        assemblé en Python — bandit B608) ; le filtre optionnel passe par un
        prédicat paramétré.
        """
        statement = _SELECT_PHOTOS_WITH_CONTENT if with_content else _SELECT_PHOTOS
        with self._engine.connect() as conn:
            rows = (
                conn.execute(
                    text(statement),
                    {"rid": request_id, "pending_only": 1 if pending_transfer_only else 0},
                )
                .mappings()
                .all()
            )
        return [_map_photo(row, with_content=with_content) for row in rows]

    def mark_photo_transferred(self, photo_id: int, *, at: datetime) -> bool:
        """Marque la photo recopiée dans le dossier RMA. ``False`` si déjà marquée."""
        with self._engine.begin() as conn:
            result = conn.execute(
                text(
                    """
                    UPDATE portal_sav_request_photos
                    SET transferred_at = :at
                    WHERE id = :id AND transferred_at IS NULL
                    """
                ),
                {"at": at, "id": photo_id},
            )
        return bool(result.rowcount)
