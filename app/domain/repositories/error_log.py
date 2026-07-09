"""Repository du journal des bugs (table ``error_logs``).

Cote ecriture : consomme par le handler d'exception (best-effort, ne doit jamais
relever d'erreur). Cote lecture : consomme par la page superadmin "Journal des
bugs".
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import delete, func, or_, select, update

from app.domain.models import ErrorLog, ErrorLogOccurrence, utc_now

# Champs alimentes a la creation d'un bug groupe (par `record_occurrence`). Les
# champs du workflow de resolution (resolved_by_*, resolution_comment,
# fixed_in_version, liens GitHub, ignored_reason, duplicate_of_error_id) ne sont
# ecrits que par `set_resolved` / les cas d'usage dedies (Lot 4).
_RECORD_FIELDS = (
    "request_id",
    "level",
    "source",
    "method",
    "path",
    "status_code",
    "exc_type",
    "message",
    "traceback",
    "username",
    "client_ip",
    "severity",
    "category",
    "status",
    "fingerprint",
    "occurrence_count",
    "first_seen_at",
    "last_seen_at",
    "environment",
    "app_version",
    "commit_sha",
    "route_name",
    "query_string_redacted",
    "request_body_redacted",
    "user_id",
    "user_role",
    "user_agent",
    "referer",
)

# Champs d'une occurrence detaillee (une ligne par apparition reelle). Copies du
# meme payload que le bug groupe ; `error_log_id` et `created_at` sont poses par
# le repository / la base.
_OCCURRENCE_FIELDS = (
    "request_id",
    "method",
    "path",
    "status_code",
    "message",
    "traceback",
    "username",
    "user_id",
    "user_role",
    "client_ip",
    "user_agent",
    "referer",
    "query_string_redacted",
    "request_body_redacted",
)


class ErrorLogRepository:
    """Acces a la table error_logs."""

    def __init__(self, db: Any) -> None:
        self.db = db

    # --- ecriture (handler d'exception) ---
    def record(self, payload: dict[str, Any]) -> None:
        """Insere un bug groupe sans regroupement. N'appelle pas commit.

        Primitive bas niveau conservee pour les tests et usages simples ; le
        chemin de production passe par ``record_occurrence`` (regroupement).
        """

        self.db.add(ErrorLog(**{key: payload.get(key) for key in _RECORD_FIELDS}))

    def find_active_group_for_update(self, fingerprint: str | None) -> ErrorLog | None:
        """Renvoie le bug groupe *actif* (non resolu) d'une empreinte, verrou pose.

        ``FOR UPDATE`` serialise les incrementations concurrentes sur MariaDB
        (InnoDB) ; sur SQLite la clause est ignoree (tests mono-thread). Un bug
        resolu n'est PAS renvoye : sa reapparition creera un nouveau groupe
        ouvert (detection de regression, cf. `record_occurrence`).
        """

        if not fingerprint:
            return None
        stmt = (
            select(ErrorLog)
            .where(ErrorLog.fingerprint == fingerprint, ErrorLog.resolved.is_(False))
            .order_by(ErrorLog.id.desc())
            .limit(1)
            .with_for_update()
        )
        return self.db.scalars(stmt).first()

    def record_occurrence(self, payload: dict[str, Any]) -> int:
        """Enregistre une occurrence en la rattachant au bug groupe de son empreinte.

        - cherche le groupe actif (non resolu) de l'empreinte ; s'il existe,
          incremente ``occurrence_count`` et met a jour ``last_seen_at`` ;
        - sinon cree un nouveau bug groupe (un bug resolu qui reapparait cree
          donc un nouveau groupe ouvert) ;
        - dans tous les cas, insere une ligne d'occurrence detaillee.

        N'appelle pas commit (le handler/cas d'usage porte la transaction).
        Retour : l'``id`` du bug groupe concerne. Toutes les valeurs textuelles
        du payload sont deja redactees en amont (`build_error_record`).
        """

        now = payload.get("last_seen_at") or utc_now()
        fingerprint = payload.get("fingerprint")
        group = self.find_active_group_for_update(fingerprint) if fingerprint else None
        if group is None:
            group = ErrorLog(**{key: payload.get(key) for key in _RECORD_FIELDS})
            # Coherence de la premiere apparition, quel que soit le payload recu.
            group.occurrence_count = 1
            group.first_seen_at = group.first_seen_at or now
            group.last_seen_at = now
            self.db.add(group)
            self.db.flush()  # obtenir group.id pour rattacher l'occurrence
        else:
            group.occurrence_count = int(group.occurrence_count or 0) + 1
            group.last_seen_at = now
        self.db.add(
            ErrorLogOccurrence(
                error_log_id=group.id,
                **{key: payload.get(key) for key in _OCCURRENCE_FIELDS},
            )
        )
        return int(group.id)

    # --- lecture (page superadmin) ---
    def _to_dict(self, row: ErrorLog) -> dict[str, Any]:
        return {
            "id": row.id,
            "request_id": row.request_id,
            "level": row.level,
            "source": row.source,
            "method": row.method,
            "path": row.path,
            "status_code": row.status_code,
            "exc_type": row.exc_type,
            "message": row.message,
            "traceback": row.traceback,
            "username": row.username,
            "client_ip": row.client_ip,
            "resolved": bool(row.resolved),
            "created_at": row.created_at,
            "severity": row.severity,
            "category": row.category,
            "status": row.status,
            "fingerprint": row.fingerprint,
            "occurrence_count": row.occurrence_count,
            "first_seen_at": row.first_seen_at,
            "last_seen_at": row.last_seen_at,
            "environment": row.environment,
            "app_version": row.app_version,
            "commit_sha": row.commit_sha,
            "route_name": row.route_name,
            "query_string_redacted": row.query_string_redacted,
            "request_body_redacted": row.request_body_redacted,
            "user_id": row.user_id,
            "user_role": row.user_role,
            "user_agent": row.user_agent,
            "referer": row.referer,
            "resolved_by_user_id": row.resolved_by_user_id,
            "resolved_by_username": row.resolved_by_username,
            "resolved_at": row.resolved_at,
            "resolution_comment": row.resolution_comment,
            "fixed_in_version": row.fixed_in_version,
            "linked_github_issue": row.linked_github_issue,
            "linked_github_pr": row.linked_github_pr,
            "linked_commit_sha": row.linked_commit_sha,
            "ignored_reason": row.ignored_reason,
            "duplicate_of_error_id": row.duplicate_of_error_id,
        }

    def _filtered(self, only_unresolved: bool, source: str, query: str):
        stmt = select(ErrorLog)
        if only_unresolved:
            stmt = stmt.where(ErrorLog.resolved.is_(False))
        if source:
            stmt = stmt.where(ErrorLog.source == source)
        if query:
            like = f"%{query.strip()[:100]}%"
            stmt = stmt.where(
                or_(
                    ErrorLog.path.like(like),
                    ErrorLog.exc_type.like(like),
                    ErrorLog.message.like(like),
                    ErrorLog.request_id.like(like),
                )
            )
        return stmt

    def list_recent(
        self,
        limit: int = 100,
        offset: int = 0,
        *,
        only_unresolved: bool = False,
        source: str = "",
        query: str = "",
    ) -> list[dict[str, Any]]:
        stmt = (
            self._filtered(only_unresolved, source, query)
            .order_by(ErrorLog.id.desc())
            .limit(max(1, min(int(limit or 100), 500)))
            .offset(max(0, int(offset or 0)))
        )
        return [self._to_dict(row) for row in self.db.scalars(stmt).all()]

    def count(self, *, only_unresolved: bool = False, source: str = "", query: str = "") -> int:
        stmt = self._filtered(only_unresolved, source, query).order_by(None)
        return int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)

    def find(self, error_id: int) -> dict[str, Any] | None:
        row = self.db.get(ErrorLog, int(error_id))
        return self._to_dict(row) if row else None

    def set_resolved(
        self,
        error_id: int,
        resolved: bool = True,
        *,
        resolved_by_user_id: int | None = None,
        resolved_by_username: str | None = None,
    ) -> int:
        """Marque une entree resolue/rouverte.

        Synchronise `resolved` (compatibilite historique) et `status` ("resolved"
        ou "open"), et memorise qui a resolu + quand. Rouvrir efface l'auteur et
        la date de resolution (une reouverture n'a pas de "resolveur").
        """
        values: dict[str, Any] = {
            "resolved": resolved,
            "status": "resolved" if resolved else "open",
            "resolved_at": utc_now() if resolved else None,
            "resolved_by_user_id": resolved_by_user_id if resolved else None,
            "resolved_by_username": resolved_by_username if resolved else None,
        }
        result = self.db.execute(
            update(ErrorLog).where(ErrorLog.id == int(error_id)).values(**values)
        )
        return int(result.rowcount or 0)

    # --- lecture des occurrences (detail d'un bug) ---
    def _occurrence_to_dict(self, row: ErrorLogOccurrence) -> dict[str, Any]:
        return {
            "id": row.id,
            "error_log_id": row.error_log_id,
            "request_id": row.request_id,
            "method": row.method,
            "path": row.path,
            "status_code": row.status_code,
            "message": row.message,
            "traceback": row.traceback,
            "username": row.username,
            "user_id": row.user_id,
            "user_role": row.user_role,
            "client_ip": row.client_ip,
            "user_agent": row.user_agent,
            "referer": row.referer,
            "query_string_redacted": row.query_string_redacted,
            "request_body_redacted": row.request_body_redacted,
            "created_at": row.created_at,
        }

    def list_occurrences(self, error_log_id: int, limit: int = 20) -> list[dict[str, Any]]:
        """Occurrences detaillees d'un bug, les plus recentes d'abord."""

        stmt = (
            select(ErrorLogOccurrence)
            .where(ErrorLogOccurrence.error_log_id == int(error_log_id))
            .order_by(ErrorLogOccurrence.id.desc())
            .limit(max(1, min(int(limit or 20), 200)))
        )
        return [self._occurrence_to_dict(row) for row in self.db.scalars(stmt).all()]

    def count_occurrences(self, error_log_id: int) -> int:
        """Nombre de lignes d'occurrence *conservees* pour un bug.

        Peut etre inferieur a ``ErrorLog.occurrence_count`` (total cumule) apres
        purge des occurrences anciennes.
        """

        return int(
            self.db.scalar(
                select(func.count())
                .select_from(ErrorLogOccurrence)
                .where(ErrorLogOccurrence.error_log_id == int(error_log_id))
            )
            or 0
        )

    def purge_occurrences_for(self, error_log_id: int) -> int:
        """Supprime toutes les occurrences detaillees d'un bug (garde le groupe)."""

        result = self.db.execute(
            delete(ErrorLogOccurrence).where(
                ErrorLogOccurrence.error_log_id == int(error_log_id)
            )
        )
        return int(result.rowcount or 0)

    # --- purge / retention ---
    def purge_all(self) -> int:
        """Vide entierement le journal (occurrences puis bugs groupes)."""

        # Occurrences d'abord : ne pas dependre du CASCADE (desactive sous SQLite).
        self.db.execute(delete(ErrorLogOccurrence))
        result = self.db.execute(delete(ErrorLog))
        return int(result.rowcount or 0)

    def trim_to(self, max_rows: int) -> int:
        """Ne conserve que les ``max_rows`` bugs groupes les plus recents."""

        max_rows = max(0, int(max_rows or 0))
        if not max_rows:
            return 0
        threshold = self.db.scalar(
            select(ErrorLog.id).order_by(ErrorLog.id.desc()).limit(1).offset(max_rows)
        )
        if not threshold:
            return 0
        # Occurrences des groupes supprimes (id <= seuil) d'abord, sans CASCADE.
        self.db.execute(
            delete(ErrorLogOccurrence).where(ErrorLogOccurrence.error_log_id <= threshold)
        )
        result = self.db.execute(delete(ErrorLog).where(ErrorLog.id <= threshold))
        return int(result.rowcount or 0)

    def trim_groups_older_than_days(self, days: int) -> int:
        """Supprime les bugs groupes inactifs depuis plus de ``days`` jours.

        « Inactif » = derniere apparition (``last_seen_at``, a defaut
        ``created_at``) anterieure au seuil. 0 = desactive. Supprime aussi les
        occurrences rattachees (sans dependre du CASCADE).
        """

        days = max(0, int(days or 0))
        if not days:
            return 0
        cutoff = utc_now() - timedelta(days=days)
        last_activity = func.coalesce(ErrorLog.last_seen_at, ErrorLog.created_at)
        doomed_ids = select(ErrorLog.id).where(last_activity < cutoff)
        self.db.execute(
            delete(ErrorLogOccurrence).where(
                ErrorLogOccurrence.error_log_id.in_(doomed_ids)
            )
        )
        result = self.db.execute(delete(ErrorLog).where(last_activity < cutoff))
        return int(result.rowcount or 0)

    def trim_occurrences_older_than_days(self, days: int) -> int:
        """Supprime les occurrences detaillees de plus de ``days`` jours.

        Les bugs groupes, eux, sont conserves plus longtemps (cf.
        ``trim_groups_older_than_days``). 0 = desactive.
        """

        days = max(0, int(days or 0))
        if not days:
            return 0
        cutoff = utc_now() - timedelta(days=days)
        result = self.db.execute(
            delete(ErrorLogOccurrence).where(ErrorLogOccurrence.created_at < cutoff)
        )
        return int(result.rowcount or 0)
