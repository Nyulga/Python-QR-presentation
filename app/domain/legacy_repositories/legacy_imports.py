"""Repository SQL des imports Legacy (``legacy_imports`` / ``legacy_rows`` /
``legacy_upload_staging``).

Couche : infrastructure. Base ``apsys_qr_legacy`` (moteur dédié
``app/domain/legacy_db.py``) — SQL explicite (``text()``), pas d'ORM (cohérent
avec la chaîne ``alembic/legacy``). Ne lit ni n'écrit JAMAIS la base principale.

Contrat transactionnel : chaque méthode d'écriture ouvre SA transaction
(``engine.begin()``) — un import (métadonnées + lignes) est atomique ; un
remplacement (suppression des anciennes lignes + insertion des nouvelles +
mise à jour des métadonnées + RÉAPPLICATION DES CORRECTIONS) l'est aussi et ne
touche QUE le jeu de données visé. Si la réapplication échoue, la réimportation
entière est annulée : on ne laisse jamais un jeu de données à moitié corrigé.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.domain.legacy.corrections import row_fingerprint
from app.domain.legacy.entities import (
    LegacyImport,
    LegacyReapplyReport,
    LegacyRow,
    LegacyStagedUpload,
)
from app.domain.legacy_repositories.legacy_corrections import reapply_corrections

# Insertion des lignes par paquets (executemany) pour ne pas construire une
# requête géante ni tout garder en mémoire côté driver sur un gros fichier.
_ROWS_CHUNK = 500

_INSERT_ROW = text(
    """
    INSERT INTO legacy_rows
      (import_id, sheet, serial, reference, designation, client, data, original_fingerprint)
    VALUES (:import_id, :sheet, :serial, :reference, :designation, :client, :data,
            :original_fingerprint)
    """
)

# Colonnes d'une ligne Legacy lues par ce repository. ``original_fingerprint``
# (révision Legacy 0002) est l'empreinte du contenu DU CLASSEUR, posée à
# l'insertion et jamais recalculée ensuite : c'est la clé de rattachement des
# corrections pour les lignes SANS numéro de série.
_ROW_COLUMNS = (
    "id, import_id, sheet, serial, reference, designation, client, data, original_fingerprint"
)


def _headers_json(headers: dict[str, list[str]]) -> str:
    clean = {str(sheet): [str(h) for h in cols] for sheet, cols in headers.items()}
    return json.dumps(clean, ensure_ascii=False)


def _row_params(import_id: int, row: dict[str, Any]) -> dict[str, Any]:
    """Convertit une ligne préparée (application) en paramètres SQL.

    ``original_fingerprint`` est calculée ICI, au moment de l'insertion : le
    ``data`` inséré est par construction le contenu du classeur (aucune correction
    n'y a encore été appliquée), donc l'empreinte est bien celle de l'original.
    """
    sheet = row.get("sheet") or None
    data = row.get("data") or {}
    return {
        "import_id": import_id,
        "sheet": sheet,
        "serial": (row.get("serial") or None),
        "reference": (row.get("reference") or None),
        "designation": (row.get("designation") or None),
        "client": (row.get("client") or None),
        "data": json.dumps(data, ensure_ascii=False),
        "original_fingerprint": row_fingerprint(sheet, data),
    }


def _load_json(raw: Any, default: Any) -> Any:
    if raw is None:
        return default
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except (TypeError, ValueError):
            return default
    return raw


def _map_import(row: Any) -> LegacyImport:
    headers = _load_json(row["headers"], {})
    if not isinstance(headers, dict):
        headers = {}
    return LegacyImport(
        id=int(row["id"]),
        name=str(row["name"]),
        filename=str(row["filename"]),
        row_count=int(row["row_count"]),
        headers={str(sheet): [str(h) for h in (cols or [])] for sheet, cols in headers.items()},
        imported_by_username=row["imported_by_username"],
        imported_at=row["imported_at"],
    )


def _map_row(row: Any) -> LegacyRow:
    data = _load_json(row["data"], {})
    if not isinstance(data, dict):
        data = {}
    return LegacyRow(
        id=int(row["id"]),
        import_id=int(row["import_id"]),
        sheet=row["sheet"],
        serial=row["serial"],
        reference=row["reference"],
        designation=row["designation"],
        client=row["client"],
        data=data,
        original_fingerprint=row["original_fingerprint"],
    )


_SELECT_IMPORT = """
    SELECT id, name, filename, row_count, headers, imported_by_username, imported_at
    FROM legacy_imports
"""


class SqlLegacyImportRepository:
    """Accès SQL aux jeux de données Legacy, à leurs lignes et au staging d'upload."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def _insert_rows(self, conn: Any, import_id: int, rows: list[dict[str, Any]]) -> None:
        for start in range(0, len(rows), _ROWS_CHUNK):
            chunk = rows[start : start + _ROWS_CHUNK]
            conn.execute(_INSERT_ROW, [_row_params(import_id, row) for row in chunk])

    def create_import(
        self,
        *,
        name: str,
        filename: str,
        imported_by_username: str | None,
        headers: dict[str, list[str]],
        rows: list[dict[str, Any]],
    ) -> LegacyImport:
        """Insère un jeu de données (métadonnées + lignes) de façon atomique."""
        with self._engine.begin() as conn:
            result = conn.execute(
                text(
                    """
                    INSERT INTO legacy_imports
                      (name, filename, imported_by_username, row_count, headers)
                    VALUES (:name, :filename, :username, :row_count, :headers)
                    """
                ),
                {
                    "name": name,
                    "filename": filename,
                    "username": imported_by_username,
                    "row_count": len(rows),
                    "headers": _headers_json(headers),
                },
            )
            import_id = int(result.lastrowid)
            self._insert_rows(conn, import_id, rows)
            created = conn.execute(
                text(_SELECT_IMPORT + " WHERE id = :id"), {"id": import_id}
            ).mappings().first()
        assert created is not None  # inséré dans la même transaction
        return _map_import(created)

    def replace_import(
        self,
        import_id: int,
        *,
        filename: str,
        imported_by_username: str | None,
        headers: dict[str, list[str]],
        rows: list[dict[str, Any]],
    ) -> LegacyReapplyReport | None:
        """Remplace le contenu d'UN jeu de données (nom conservé), atomiquement.

        Ne touche QUE le jeu de données visé (P2). ``None`` si l'id est inconnu ;
        sinon le **bilan de la réapplication des corrections** (décision D1) —
        combien ont été reposées, combien sont devenues orphelines, combien se sont
        résorbées. L'appelant DOIT afficher le nombre d'orphelines : une
        réimportation qui perd des corrections en silence est exactement le défaut
        que ce lot corrige.

        ⚠️ La réapplication se fait dans CETTE transaction, après la réinsertion
        des lignes : si elle échoue, le ``DELETE`` + ``INSERT`` sont annulés avec
        elle et le jeu de données reste dans son état d'avant.
        """
        with self._engine.begin() as conn:
            exists = conn.execute(
                text("SELECT id FROM legacy_imports WHERE id = :id"), {"id": import_id}
            ).first()
            if exists is None:
                return None
            conn.execute(
                text("DELETE FROM legacy_rows WHERE import_id = :id"), {"id": import_id}
            )
            conn.execute(
                text(
                    """
                    UPDATE legacy_imports
                    SET filename = :filename,
                        imported_by_username = :username,
                        imported_at = CURRENT_TIMESTAMP,
                        row_count = :row_count,
                        headers = :headers
                    WHERE id = :id
                    """
                ),
                {
                    "filename": filename,
                    "username": imported_by_username,
                    "row_count": len(rows),
                    "headers": _headers_json(headers),
                    "id": import_id,
                },
            )
            self._insert_rows(conn, import_id, rows)
            report = reapply_corrections(conn, import_id, headers)
        return report

    def delete_import(self, import_id: int) -> bool:
        """Supprime un jeu de données (ses lignes partent en cascade). False si inconnu."""
        with self._engine.begin() as conn:
            result = conn.execute(
                text("DELETE FROM legacy_imports WHERE id = :id"), {"id": import_id}
            )
        return bool(result.rowcount)

    def get_import(self, import_id: int) -> LegacyImport | None:
        with self._engine.connect() as conn:
            row = conn.execute(
                text(_SELECT_IMPORT + " WHERE id = :id"), {"id": import_id}
            ).mappings().first()
        return _map_import(row) if row else None

    def list_imports(self) -> list[LegacyImport]:
        with self._engine.connect() as conn:
            rows = conn.execute(
                text(_SELECT_IMPORT + " ORDER BY imported_at DESC, id DESC")
            ).mappings().all()
        return [_map_import(row) for row in rows]

    def count_rows(self, import_id: int) -> int:
        """Nombre de lignes réellement stockées pour un import (tests / cohérence)."""
        with self._engine.connect() as conn:
            total = conn.execute(
                text("SELECT COUNT(*) FROM legacy_rows WHERE import_id = :id"),
                {"id": import_id},
            ).scalar()
        return int(total or 0)

    def list_rows(self, import_id: int, limit: int = 100, offset: int = 0) -> list[LegacyRow]:
        """Lignes d'un import (pour la consultation du Lot 4C / vérifications)."""
        safe_limit = max(1, min(int(limit or 100), 500))
        safe_offset = max(0, int(offset or 0))
        with self._engine.connect() as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT id, import_id, sheet, serial, reference, designation, client,
                           data, original_fingerprint
                    FROM legacy_rows
                    WHERE import_id = :id
                    ORDER BY id ASC
                    LIMIT :limit OFFSET :offset
                    """
                ),
                {"id": import_id, "limit": safe_limit, "offset": safe_offset},
            ).mappings().all()
        return [_map_row(row) for row in rows]

    # ------------------------------------------------------- consultation (4C)

    @staticmethod
    def _search_where(query: str, import_id: int, sheet: str) -> tuple[str, dict[str, Any]]:
        """Construit la clause WHERE de recherche (colonnes INDEXÉES uniquement).

        Recherche sur ``serial``/``reference``/``designation``/``client`` (toutes
        indexées) ; filtres facultatifs par jeu de données et par feuille. Renvoie
        ``(clause, paramètres)``.
        """
        clauses: list[str] = ["1=1"]
        params: dict[str, Any] = {}
        clean = str(query or "").strip()
        if clean:
            params["like"] = f"%{clean}%"
            clauses.append(
                "(serial LIKE :like OR reference LIKE :like "
                "OR designation LIKE :like OR client LIKE :like)"
            )
        if import_id:
            params["import_id"] = int(import_id)
            clauses.append("import_id = :import_id")
        clean_sheet = str(sheet or "").strip()
        if clean_sheet:
            params["sheet"] = clean_sheet
            clauses.append("sheet = :sheet")
        return " AND ".join(clauses), params

    def count_search(self, query: str = "", import_id: int = 0, sheet: str = "") -> int:
        where, params = self._search_where(query, import_id, sheet)
        with self._engine.connect() as conn:
            total = conn.execute(
                text(f"SELECT COUNT(*) FROM legacy_rows WHERE {where}"),  # nosec B608 — clause construite en interne, valeurs paramétrées
                params,
            ).scalar()
        return int(total or 0)

    def search_rows(
        self, query: str = "", import_id: int = 0, sheet: str = "", limit: int = 100, offset: int = 0
    ) -> list[LegacyRow]:
        """Recherche paginée de lignes Legacy (consultation lecture seule, Lot 4C)."""
        where, params = self._search_where(query, import_id, sheet)
        params["limit"] = max(1, min(int(limit or 100), 500))
        params["offset"] = max(0, int(offset or 0))
        with self._engine.connect() as conn:
            rows = conn.execute(
                text(
                    f"SELECT {_ROW_COLUMNS} "  # nosec B608 — liste de colonnes constante
                    f"FROM legacy_rows WHERE {where} "  # nosec B608 — clause interne, valeurs paramétrées
                    "ORDER BY id ASC LIMIT :limit OFFSET :offset"
                ),
                params,
            ).mappings().all()
        return [_map_row(row) for row in rows]

    def get_row(self, row_id: int) -> LegacyRow | None:
        """Une ligne Legacy par son id (vue détail de la consultation)."""
        with self._engine.connect() as conn:
            row = conn.execute(
                text(
                    f"SELECT {_ROW_COLUMNS} "  # nosec B608 — liste de colonnes constante
                    "FROM legacy_rows WHERE id = :id"
                ),
                {"id": int(row_id or 0)},
            ).mappings().first()
        return _map_row(row) if row else None

    # --------------------------------------------------------- staging d'upload

    def stage_upload(
        self,
        *,
        token: str,
        name: str,
        filename: str,
        content: bytes,
        uploaded_by_username: str | None,
    ) -> None:
        """Range un fichier uploadé en attente de validation (flux 2 temps)."""
        with self._engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO legacy_upload_staging
                      (token, name, filename, content, uploaded_by_username)
                    VALUES (:token, :name, :filename, :content, :username)
                    """
                ),
                {
                    "token": token,
                    "name": name,
                    "filename": filename,
                    "content": content,
                    "username": uploaded_by_username,
                },
            )

    def get_staged_upload(self, token: str) -> LegacyStagedUpload | None:
        with self._engine.connect() as conn:
            row = conn.execute(
                text(
                    """
                    SELECT token, name, filename, content, uploaded_by_username, uploaded_at
                    FROM legacy_upload_staging WHERE token = :token
                    """
                ),
                {"token": token},
            ).mappings().first()
        if row is None:
            return None
        return LegacyStagedUpload(
            token=str(row["token"]),
            name=str(row["name"]),
            filename=str(row["filename"]),
            content=bytes(row["content"]),
            uploaded_by_username=row["uploaded_by_username"],
            uploaded_at=row["uploaded_at"],
        )

    def delete_staged_upload(self, token: str) -> None:
        with self._engine.begin() as conn:
            conn.execute(
                text("DELETE FROM legacy_upload_staging WHERE token = :token"),
                {"token": token},
            )

    def purge_expired_staging(self, ttl_minutes: int) -> int:
        """Supprime les fichiers en attente plus vieux que le TTL. Best-effort.

        Compare à l'horloge de la BASE (``NOW()``) et non à celle de l'app :
        ``uploaded_at`` est posé par ``CURRENT_TIMESTAMP`` côté serveur, aucun
        écart d'horloge possible.
        """
        minutes = max(1, int(ttl_minutes))
        with self._engine.begin() as conn:
            result = conn.execute(
                text(
                    "DELETE FROM legacy_upload_staging "
                    "WHERE uploaded_at < (NOW() - INTERVAL :mins MINUTE)"
                ),
                {"mins": minutes},
            )
        return int(result.rowcount or 0)
