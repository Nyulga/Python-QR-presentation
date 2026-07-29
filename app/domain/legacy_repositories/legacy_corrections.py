"""Repository SQL des signalements et corrections Legacy.

Couche : infrastructure. Base ``apsys_qr_legacy`` uniquement (tables
``legacy_error_reports`` et ``legacy_row_corrections``, révision Legacy 0002) —
SQL explicite (``text()``), aucun ORM, jamais la base principale, le miroir ou le
portail. Legacy est STRICTEMENT interne : rien d'ici ne sort de l'entreprise.

Deux responsabilités, volontairement dans le même module parce qu'elles partagent
le même vocabulaire d'états et la même clé de rattachement :

- **la file des signalements** : dépôt (tout lecteur), traitement (rôle portant
  ``legacy.corriger``), comptage pour le badge de menu ;
- **les corrections** : application d'une valeur corrigée (qui écrit dans
  ``legacy_rows`` ET archive l'originale ici), et surtout la **réapplication après
  réimportation** (``reapply_corrections``), appelée DANS la transaction de
  ``replace_import`` — c'est le cœur du lot.

Contrat transactionnel :
- ``apply_correction`` ouvre SA transaction : l'écriture de la ligne
  ``legacy_rows`` et l'archivage de la valeur d'origine sont indissociables ;
- ``reapply_corrections`` reçoit une connexion DÉJÀ en transaction (celle de
  ``replace_import``) et n'en ouvre aucune : si elle échoue, la réimportation
  entière est annulée. On ne laisse jamais un jeu de données à moitié corrigé.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.core.security import normalize_serial
from app.domain.legacy.columns import (
    SHEET_MAX,
    clamp_indexed_value,
    indexed_field_for_column,
)
from app.domain.legacy.corrections import (
    CORRECTION_APPLIED,
    CORRECTION_ORPHANED,
    CORRECTION_SUPERSEDED,
    REPORT_PENDING,
    REPORT_STATUSES,
    decide_reapplication,
    row_fingerprint,
)
from app.domain.legacy.entities import (
    LegacyErrorReport,
    LegacyReapplyReport,
    LegacyRowCorrection,
)

# Colonnes d'une ligne Legacy telles que lues ici (mêmes que le repository des
# imports, plus l'empreinte d'origine ajoutée par la révision 0002).
_ROW_COLUMNS = (
    "id, import_id, sheet, serial, reference, designation, client, data, original_fingerprint"
)

_CORRECTION_COLUMNS = (
    "id, import_id, sheet, match_serial, row_fingerprint, column_name, "
    "original_value, corrected_value, status, orphan_reason, "
    "corrected_by_username, corrected_at, report_id"
)

_REPORT_COLUMNS = (
    "id, import_id, sheet, serial, row_id, description, status, "
    "reported_by_username, reported_at, treated_by_username, treated_at, resolution_note"
)

# Codes de retour de ``apply_correction`` (traduits en message par la route).
CORRECTION_OK = "ok"
CORRECTION_ROW_NOT_FOUND = "row_not_found"
CORRECTION_UNKNOWN_COLUMN = "unknown_column"
CORRECTION_UNCHANGED = "unchanged"


def _load_json(raw: Any, default: Any) -> Any:
    """Décode une colonne JSON (le driver peut renvoyer du texte ou du natif).

    Copie locale volontaire de l'utilitaire de ``legacy_imports`` : ce module est
    importé PAR celui-là (``replace_import`` appelle ``reapply_corrections``), donc
    l'importer en retour créerait un cycle.
    """
    if raw is None:
        return default
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except (TypeError, ValueError):
            return default
    return raw


def _cell(value: Any) -> str:
    return "" if value is None else str(value)


def _map_correction(row: Any) -> LegacyRowCorrection:
    return LegacyRowCorrection(
        id=int(row["id"]),
        import_id=int(row["import_id"]),
        sheet=row["sheet"],
        match_serial=row["match_serial"],
        row_fingerprint=str(row["row_fingerprint"]),
        column_name=str(row["column_name"]),
        original_value=_cell(row["original_value"]),
        corrected_value=_cell(row["corrected_value"]),
        status=str(row["status"]),
        orphan_reason=row["orphan_reason"],
        corrected_by_username=row["corrected_by_username"],
        corrected_at=row["corrected_at"],
        report_id=int(row["report_id"]) if row["report_id"] is not None else None,
    )


def _map_report(row: Any) -> LegacyErrorReport:
    return LegacyErrorReport(
        id=int(row["id"]),
        import_id=int(row["import_id"]),
        sheet=row["sheet"],
        serial=row["serial"],
        row_id=int(row["row_id"]) if row["row_id"] is not None else None,
        description=_cell(row["description"]),
        status=str(row["status"]),
        reported_by_username=row["reported_by_username"],
        reported_at=row["reported_at"],
        treated_by_username=row["treated_by_username"],
        treated_at=row["treated_at"],
        resolution_note=row["resolution_note"],
    )


# ─────────────────────────── réapplication (cœur du lot) ───────────────────────────


def _apply_row_update(
    conn: Any, row_id: int, data: dict[str, Any], headers: list[str], changed: dict[str, str]
) -> None:
    """Écrit les colonnes corrigées d'UNE ligne : ``data`` + colonnes indexées.

    Une seule requête par ligne, même si plusieurs colonnes de cette ligne sont
    corrigées : les valeurs sont fusionnées dans ``data`` par l'appelant.

    Les colonnes INDEXÉES (``serial``/``reference``/``designation``/``client``)
    sont mises à jour quand l'entête corrigée est celle qui les alimente — c'est
    ce qui rend la ligne cherchable par sa valeur CORRIGÉE, tout l'objet du choix
    d'architecture du lot. Le n° de série est normalisé comme à l'import
    (``normalize_serial``), les autres tronqués à la longueur de leur colonne.
    """
    assignments = ["data = :data"]
    params: dict[str, Any] = {"id": row_id, "data": json.dumps(data, ensure_ascii=False)}
    for column, value in changed.items():
        field_name = indexed_field_for_column(headers, column)
        if field_name is None:
            continue
        if field_name == "serial":
            params["serial"] = clamp_indexed_value("serial", normalize_serial(value))
            assignments.append("serial = :serial")
        else:
            params[field_name] = clamp_indexed_value(field_name, value)
            assignments.append(f"{field_name} = :{field_name}")
    conn.execute(
        text(
            # Les assignations sont construites EN INTERNE (noms de colonnes issus
            # du registre ``columns.py``, jamais d'une saisie) ; toutes les valeurs
            # passent en paramètres liés.
            f"UPDATE legacy_rows SET {', '.join(assignments)} WHERE id = :id"  # nosec B608
        ),
        params,
    )


def reapply_corrections(
    conn: Any, import_id: int, headers_by_sheet: dict[str, list[str]]
) -> LegacyReapplyReport:
    """Repose les corrections d'un jeu de données sur les lignes réimportées.

    Appelée par ``replace_import`` DANS sa transaction, juste après la réinsertion
    des lignes. Aucune correction n'est jamais supprimée : chacune finit
    ``applied`` (reposée), ``resorbed`` (le classeur porte déjà la valeur) ou
    ``orphaned`` avec un motif (cf. ``app.domain.legacy.corrections``).

    Déroulé, et pourquoi il est en deux temps :

    1. **on résout d'abord** la ligne cible de chaque correction, par requête, sans
       rien écrire. Indispensable : si l'on appliquait au fur et à mesure, une
       correction portant sur le n° de série déplacerait la clé de rattachement des
       corrections suivantes de la MÊME ligne, qui seraient alors déclarées
       orphelines à tort ;
    2. **on écrit ensuite**, groupé par ligne cible (une seule requête par ligne,
       même pour plusieurs colonnes corrigées), puis on met les statuts à jour.

    L'empreinte ``row_fingerprint`` d'une correction dont la ligne a été retrouvée
    est RAFRAÎCHIE sur celle de la ligne fraîche : elle reste ainsi un lien valide
    vers la génération courante de la ligne (affichage de la fiche), tandis que
    ``match_serial`` — le n° de série du classeur — reste la clé de SURVIE d'une
    réimportation à l'autre.
    """
    pending = conn.execute(
        text(
            f"SELECT {_CORRECTION_COLUMNS} FROM legacy_row_corrections "  # nosec B608 — liste de colonnes constante
            "WHERE import_id = :id AND status = :applied ORDER BY id ASC"
        ),
        {"id": import_id, "applied": CORRECTION_APPLIED},
    ).mappings().all()
    if not pending:
        return LegacyReapplyReport()

    corrections = [_map_correction(row) for row in pending]

    # --- 1) résolution (lectures seules) -------------------------------------
    # ``resolutions`` : (correction, statut visé, motif, id de ligne cible, data cible)
    resolutions: list[tuple[LegacyRowCorrection, str, str | None, int | None, dict[str, Any]]] = []
    for correction in corrections:
        if correction.match_serial:
            candidates = conn.execute(
                text(
                    f"SELECT {_ROW_COLUMNS} FROM legacy_rows "  # nosec B608 — liste de colonnes constante
                    "WHERE import_id = :id AND sheet <=> :sheet AND serial = :serial"
                ),
                {"id": import_id, "sheet": correction.sheet, "serial": correction.match_serial},
            ).mappings().all()
        else:
            candidates = conn.execute(
                text(
                    f"SELECT {_ROW_COLUMNS} FROM legacy_rows "  # nosec B608 — liste de colonnes constante
                    "WHERE import_id = :id AND sheet <=> :sheet "
                    "AND original_fingerprint = :fingerprint"
                ),
                {
                    "id": import_id,
                    "sheet": correction.sheet,
                    "fingerprint": correction.row_fingerprint,
                },
            ).mappings().all()
        payloads = [_load_json(candidate["data"], {}) for candidate in candidates]
        payloads = [payload if isinstance(payload, dict) else {} for payload in payloads]
        status, reason = decide_reapplication(
            column_name=correction.column_name,
            original_value=correction.original_value,
            corrected_value=correction.corrected_value,
            candidates=payloads,
        )
        target_id = int(candidates[0]["id"]) if len(candidates) == 1 else None
        target_fingerprint = (
            candidates[0]["original_fingerprint"] if len(candidates) == 1 else None
        )
        resolutions.append(
            (
                correction,
                status,
                reason,
                target_id,
                {
                    "data": payloads[0] if len(candidates) == 1 else {},
                    "fingerprint": target_fingerprint,
                },
            )
        )

    # --- 2) écriture des lignes corrigées ------------------------------------
    # Regroupement par ligne cible : plusieurs colonnes corrigées d'une même ligne
    # partagent un seul UPDATE, et le ``data`` fusionné ne perd aucune correction.
    per_row: dict[int, tuple[dict[str, Any], str | None, dict[str, str]]] = {}
    for correction, status, _reason, target_id, target in resolutions:
        if status != CORRECTION_APPLIED or target_id is None:
            continue
        data, sheet, changed = per_row.setdefault(
            target_id, (dict(target["data"]), correction.sheet, {})
        )
        data[correction.column_name] = correction.corrected_value
        changed[correction.column_name] = correction.corrected_value
    for target_id, (data, sheet, changed) in per_row.items():
        _apply_row_update(conn, target_id, data, list(headers_by_sheet.get(sheet or "", [])), changed)

    # --- 3) mise à jour des statuts ------------------------------------------
    counters = {"reapplied": 0, "orphaned": 0, "resorbed": 0}
    for correction, status, reason, _target_id, target in resolutions:
        fingerprint = target["fingerprint"] or correction.row_fingerprint
        conn.execute(
            text(
                """
                UPDATE legacy_row_corrections
                SET status = :status, orphan_reason = :reason, row_fingerprint = :fingerprint
                WHERE id = :id
                """
            ),
            {
                "status": status,
                "reason": reason,
                "fingerprint": fingerprint,
                "id": correction.id,
            },
        )
        if status == CORRECTION_APPLIED:
            counters["reapplied"] += 1
        elif status == CORRECTION_ORPHANED:
            counters["orphaned"] += 1
        else:
            counters["resorbed"] += 1
    return LegacyReapplyReport(
        reapplied=counters["reapplied"],
        orphaned=counters["orphaned"],
        resorbed=counters["resorbed"],
    )


class SqlLegacyCorrectionRepository:
    """Accès SQL aux signalements et corrections Legacy (base dédiée)."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    # ------------------------------------------------------ signalements

    def create_report(
        self,
        *,
        import_id: int,
        sheet: str | None,
        serial: str | None,
        row_id: int | None,
        description: str,
        reported_by_username: str | None,
    ) -> int:
        """Enregistre un signalement (état ``pending``) et renvoie son id."""
        with self._engine.begin() as conn:
            result = conn.execute(
                text(
                    """
                    INSERT INTO legacy_error_reports
                      (import_id, sheet, serial, row_id, description,
                       reported_by_username, status)
                    VALUES (:import_id, :sheet, :serial, :row_id, :description,
                            :username, :status)
                    """
                ),
                {
                    "import_id": int(import_id),
                    "sheet": (sheet or None),
                    "serial": (serial or None),
                    "row_id": (int(row_id) if row_id else None),
                    "description": description,
                    "username": reported_by_username,
                    "status": REPORT_PENDING,
                },
            )
            return int(result.lastrowid)

    def get_report(self, report_id: int) -> LegacyErrorReport | None:
        with self._engine.connect() as conn:
            row = conn.execute(
                text(
                    f"SELECT {_REPORT_COLUMNS} FROM legacy_error_reports "  # nosec B608 — liste de colonnes constante
                    "WHERE id = :id"
                ),
                {"id": int(report_id or 0)},
            ).mappings().first()
        return _map_report(row) if row else None

    @staticmethod
    def _report_where(status: str) -> tuple[str, dict[str, Any]]:
        clean = str(status or "").strip()
        if clean in REPORT_STATUSES:
            return "status = :status", {"status": clean}
        return "1=1", {}

    def count_reports(self, status: str = "") -> int:
        where, params = self._report_where(status)
        with self._engine.connect() as conn:
            total = conn.execute(
                text(f"SELECT COUNT(*) FROM legacy_error_reports WHERE {where}"),  # nosec B608 — clause interne, valeurs paramétrées
                params,
            ).scalar()
        return int(total or 0)

    def list_reports(
        self, status: str = "", limit: int = 100, offset: int = 0
    ) -> list[LegacyErrorReport]:
        where, params = self._report_where(status)
        params["limit"] = max(1, min(int(limit or 100), 500))
        params["offset"] = max(0, int(offset or 0))
        with self._engine.connect() as conn:
            rows = conn.execute(
                text(
                    f"SELECT {_REPORT_COLUMNS} FROM legacy_error_reports "  # nosec B608 — clause interne, valeurs paramétrées
                    f"WHERE {where} ORDER BY id DESC LIMIT :limit OFFSET :offset"
                ),
                params,
            ).mappings().all()
        return [_map_report(row) for row in rows]

    def treat_report(
        self,
        report_id: int,
        *,
        status: str,
        resolution_note: str,
        treated_by_username: str | None,
    ) -> bool:
        """Passe un signalement à ``treated`` / ``rejected``. False si id inconnu.

        Le motif est stocké tel quel ; c'est la route qui impose qu'un REJET en
        porte un (un rejet sans explication ne vaut rien pour qui a signalé).
        """
        if status not in (REPORT_STATUSES - {REPORT_PENDING}):
            return False
        with self._engine.begin() as conn:
            result = conn.execute(
                text(
                    """
                    UPDATE legacy_error_reports
                    SET status = :status,
                        resolution_note = :note,
                        treated_by_username = :username,
                        treated_at = CURRENT_TIMESTAMP
                    WHERE id = :id
                    """
                ),
                {
                    "status": status,
                    "note": (resolution_note or None),
                    "username": treated_by_username,
                    "id": int(report_id or 0),
                },
            )
        return bool(result.rowcount)

    # ------------------------------------------------------ corrections

    def corrections_for_row(
        self, *, import_id: int, sheet: str | None, fingerprint: str | None
    ) -> list[LegacyRowCorrection]:
        """Toutes les corrections attachées à une ligne (tous états, plus récente d'abord).

        Le rattachement se fait par ``row_fingerprint``, rafraîchie à chaque
        réimportation réussie : elle désigne donc bien la génération COURANTE de la
        ligne. Une ligne dont ``original_fingerprint`` est ``NULL`` a été insérée
        avant ce lot et n'a jamais été corrigée — aucune correction possible.
        """
        if not fingerprint:
            return []
        with self._engine.connect() as conn:
            rows = conn.execute(
                text(
                    f"SELECT {_CORRECTION_COLUMNS} FROM legacy_row_corrections "  # nosec B608 — liste de colonnes constante
                    "WHERE import_id = :id AND sheet <=> :sheet AND row_fingerprint = :fingerprint "
                    "ORDER BY id DESC"
                ),
                {"id": int(import_id), "sheet": sheet, "fingerprint": fingerprint},
            ).mappings().all()
        return [_map_correction(row) for row in rows]

    def list_corrections(
        self, *, statuses: tuple[str, ...] = (), limit: int = 200
    ) -> list[LegacyRowCorrection]:
        """Corrections filtrées par état (vide = toutes), plus récentes d'abord."""
        params: dict[str, Any] = {"limit": max(1, min(int(limit or 200), 500))}
        where = "1=1"
        if statuses:
            keys = []
            for index, status in enumerate(statuses):
                key = f"s{index}"
                params[key] = status
                keys.append(f":{key}")
            where = f"status IN ({', '.join(keys)})"
        with self._engine.connect() as conn:
            rows = conn.execute(
                text(
                    f"SELECT {_CORRECTION_COLUMNS} FROM legacy_row_corrections "  # nosec B608 — clause interne, valeurs paramétrées
                    f"WHERE {where} ORDER BY id DESC LIMIT :limit"
                ),
                params,
            ).mappings().all()
        return [_map_correction(row) for row in rows]

    def count_corrections(self, *, statuses: tuple[str, ...]) -> int:
        params: dict[str, Any] = {}
        keys = []
        for index, status in enumerate(statuses):
            key = f"s{index}"
            params[key] = status
            keys.append(f":{key}")
        if not keys:
            return 0
        with self._engine.connect() as conn:
            total = conn.execute(
                text(
                    # ``keys`` ne contient que des noms de paramètres liés
                    # (``:s0``, ``:s1``…) générés ici : aucune valeur n'entre dans
                    # le texte de la requête.
                    "SELECT COUNT(*) FROM legacy_row_corrections "
                    f"WHERE status IN ({', '.join(keys)})"  # nosec B608
                ),
                params,
            ).scalar()
        return int(total or 0)

    def apply_correction(
        self,
        *,
        row_id: int,
        column_name: str,
        new_value: str,
        corrected_by_username: str | None,
        report_id: int | None = None,
    ) -> tuple[str, int | None]:
        """Corrige UNE colonne d'UNE ligne, atomiquement. Renvoie ``(code, id)``.

        Codes : ``ok`` / ``row_not_found`` / ``unknown_column`` / ``unchanged``.

        Ce que fait la transaction, dans l'ordre :

        1. verrouille la ligne (``FOR UPDATE``) — une réimportation concurrente ne
           peut pas la faire disparaître entre la lecture et l'écriture ;
        2. refuse une colonne qui n'existe ni dans ``data`` ni dans les entêtes de
           la feuille (aucune colonne ne peut être inventée par le formulaire) ;
        3. fige l'empreinte d'origine de la ligne si elle manquait (ligne insérée
           avant ce lot : son ``data`` courant EST le contenu du classeur, puisque
           aucune correction n'existait) — à faire AVANT d'écrire la valeur
           corrigée, sinon l'empreinte ne serait plus celle du classeur ;
        4. remplace la correction précédente de la même colonne (état
           ``superseded``, jamais effacée) en HÉRITANT de sa ``original_value`` :
           la valeur du classeur reste la référence, même après plusieurs passes ;
        5. insère la nouvelle correction puis écrit la valeur dans ``legacy_rows``.
        """
        clean_column = str(column_name or "").strip()
        value = str(new_value if new_value is not None else "")
        if not clean_column:
            return CORRECTION_UNKNOWN_COLUMN, None

        with self._engine.begin() as conn:
            row = conn.execute(
                text(
                    f"SELECT {_ROW_COLUMNS} FROM legacy_rows "  # nosec B608 — liste de colonnes constante
                    "WHERE id = :id FOR UPDATE"
                ),
                {"id": int(row_id or 0)},
            ).mappings().first()
            if row is None:
                return CORRECTION_ROW_NOT_FOUND, None

            data = _load_json(row["data"], {})
            if not isinstance(data, dict):
                data = {}
            import_id = int(row["import_id"])
            sheet = row["sheet"]

            headers_raw = conn.execute(
                text("SELECT headers FROM legacy_imports WHERE id = :id"), {"id": import_id}
            ).scalar()
            headers_by_sheet = _load_json(headers_raw, {})
            if not isinstance(headers_by_sheet, dict):
                headers_by_sheet = {}
            headers = [str(h) for h in (headers_by_sheet.get(sheet or "") or [])]

            # Colonne inconnue = payload forgé : on refuse plutôt que d'ajouter une
            # colonne fantôme au classeur.
            if clean_column not in data and clean_column not in headers:
                return CORRECTION_UNKNOWN_COLUMN, None

            current = _cell(data.get(clean_column))
            if current == value:
                return CORRECTION_UNCHANGED, None

            fingerprint = row["original_fingerprint"] or row_fingerprint(sheet, data)
            if not row["original_fingerprint"]:
                conn.execute(
                    text(
                        "UPDATE legacy_rows SET original_fingerprint = :fingerprint "
                        "WHERE id = :id"
                    ),
                    {"fingerprint": fingerprint, "id": int(row["id"])},
                )

            previous = conn.execute(
                text(
                    f"SELECT {_CORRECTION_COLUMNS} FROM legacy_row_corrections "  # nosec B608 — liste de colonnes constante
                    "WHERE import_id = :id AND sheet <=> :sheet "
                    "AND row_fingerprint = :fingerprint AND column_name = :column "
                    "AND status = :applied AND corrected_value = :current "
                    "ORDER BY id DESC LIMIT 1"
                ),
                {
                    "id": import_id,
                    "sheet": sheet,
                    "fingerprint": fingerprint,
                    "column": clean_column,
                    "applied": CORRECTION_APPLIED,
                    "current": current,
                },
            ).mappings().first()

            # ``original_value`` = TOUJOURS la valeur du classeur. Si une correction
            # précédente existe, on hérite de la sienne (sinon la réapplication se
            # comparerait à une valeur intermédiaire, jamais présente dans le
            # classeur, et serait déclarée orpheline à tort).
            original_value = _cell(previous["original_value"]) if previous else current
            if previous is not None:
                conn.execute(
                    text(
                        "UPDATE legacy_row_corrections SET status = :superseded WHERE id = :id"
                    ),
                    {"superseded": CORRECTION_SUPERSEDED, "id": int(previous["id"])},
                )

            # ``match_serial`` = n° de série DU CLASSEUR pour cette ligne, JAMAIS un
            # n° corrigé : après réimportation, la ligne fraîche porte la valeur du
            # fichier, c'est donc à elle qu'il faut se comparer.
            #
            # Trois situations, et les trois comptent :
            # - la feuille n'a pas de colonne n° de série -> pas de clé de série ;
            # - c'est justement le n° de série qu'on corrige -> la valeur du
            #   classeur est celle qu'on archive à l'instant (``original_value``) ;
            # - le n° de série de CETTE ligne a DÉJÀ été corrigé auparavant ->
            #   ``legacy_rows.serial`` porte la valeur corrigée, pas celle du
            #   classeur : on va rechercher l'originale dans la correction qui l'a
            #   remplacée. Sans ce cas, une seconde correction sur la même ligne
            #   serait rattachée à un n° absent du fichier et déclarée orpheline à
            #   tort dès la réimportation suivante.
            serial_header = None
            if headers:
                serial_header = next(
                    (
                        header
                        for header in headers
                        if indexed_field_for_column(headers, header) == "serial"
                    ),
                    None,
                )
            if serial_header is None:
                match_serial = row["serial"]
            elif serial_header == clean_column:
                match_serial = normalize_serial(original_value)[:190] or None
            else:
                workbook_serial = conn.execute(
                    text(
                        """
                        SELECT original_value FROM legacy_row_corrections
                        WHERE import_id = :id AND sheet <=> :sheet
                          AND row_fingerprint = :fingerprint
                          AND column_name = :serial_column AND status = :applied
                        ORDER BY id DESC LIMIT 1
                        """
                    ),
                    {
                        "id": import_id,
                        "sheet": sheet,
                        "fingerprint": fingerprint,
                        "serial_column": serial_header,
                        "applied": CORRECTION_APPLIED,
                    },
                ).scalar()
                if workbook_serial is None:
                    match_serial = row["serial"]
                else:
                    match_serial = normalize_serial(_cell(workbook_serial))[:190] or None

            result = conn.execute(
                text(
                    """
                    INSERT INTO legacy_row_corrections
                      (import_id, sheet, match_serial, row_fingerprint, column_name,
                       original_value, corrected_value, status, corrected_by_username,
                       report_id)
                    VALUES (:import_id, :sheet, :match_serial, :fingerprint, :column,
                            :original, :corrected, :status, :username, :report_id)
                    """
                ),
                {
                    "import_id": import_id,
                    "sheet": (str(sheet)[:SHEET_MAX] if sheet else None),
                    "match_serial": match_serial,
                    "fingerprint": fingerprint,
                    "column": clean_column,
                    "original": original_value,
                    "corrected": value,
                    "status": CORRECTION_APPLIED,
                    "username": corrected_by_username,
                    "report_id": (int(report_id) if report_id else None),
                },
            )
            correction_id = int(result.lastrowid)

            data[clean_column] = value
            _apply_row_update(conn, int(row["id"]), data, headers, {clean_column: value})

        return CORRECTION_OK, correction_id
