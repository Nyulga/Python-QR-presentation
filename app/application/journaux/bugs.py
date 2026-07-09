"""Cas d'usage : journal des erreurs (bugs) — workflow de résolution, purge, export.

Couche : application. Module métier : administration / observabilité.
Portent la transaction. Effets de bord : écritures BD (journal d'erreurs) + commit.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.domain.repositories import ErrorLogRepository


class DuplicateTargetError(ValueError):
    """Le bug cible d'un marquage « doublon » est invalide (inexistant ou lui-même)."""


def resoudre_bug(
    db: Session,
    error_id: int,
    resolved: bool,
    *,
    resolved_by_user_id: int | None = None,
    resolved_by_username: str | None = None,
    resolution_comment: str | None = None,
    fixed_in_version: str | None = None,
) -> None:
    """Marque une entrée du journal d'erreurs comme résolue/rouverte, puis commit.

    En résolution, mémorise qui a résolu et quand (``resolved_by_*``,
    ``resolved_at``), et peut enregistrer un commentaire de résolution et/ou la
    version corrigée. En réouverture, ces champs sont effacés (et le bug perd
    tout statut « ignoré »/« doublon » antérieur).
    """
    ErrorLogRepository(db).set_resolved(
        error_id,
        resolved,
        resolved_by_user_id=resolved_by_user_id,
        resolved_by_username=resolved_by_username,
        resolution_comment=resolution_comment,
        fixed_in_version=fixed_in_version,
    )
    db.commit()


def marquer_en_cours(db: Session, error_id: int) -> None:
    """Marque un bug comme « en cours de traitement », puis commit."""
    ErrorLogRepository(db).mark_in_progress(error_id)
    db.commit()


def ignorer_bug(db: Session, error_id: int, reason: str | None) -> None:
    """Marque un bug comme ignoré (avec raison), puis commit."""
    ErrorLogRepository(db).mark_ignored(error_id, reason)
    db.commit()


def marquer_doublon(db: Session, error_id: int, duplicate_of_error_id: int) -> None:
    """Marque ``error_id`` comme doublon de ``duplicate_of_error_id``, puis commit.

    Refuse un bug cible inexistant ou un auto-doublon (lève ``DuplicateTargetError``
    avant toute écriture — la route peut afficher un message clair sans rollback).
    """
    error_id = int(error_id)
    duplicate_of_error_id = int(duplicate_of_error_id)
    if error_id == duplicate_of_error_id:
        raise DuplicateTargetError("Un bug ne peut pas être doublon de lui-même.")
    repo = ErrorLogRepository(db)
    if repo.find(duplicate_of_error_id) is None:
        raise DuplicateTargetError("Bug cible introuvable.")
    repo.mark_duplicate(error_id, duplicate_of_error_id)
    db.commit()


def mettre_a_jour_liens(
    db: Session,
    error_id: int,
    *,
    fixed_in_version: str | None = None,
    linked_github_issue: str | None = None,
    linked_github_pr: str | None = None,
    linked_commit_sha: str | None = None,
) -> None:
    """Met à jour version corrigée / liens GitHub d'un bug, indépendamment du statut, puis commit."""
    ErrorLogRepository(db).update_links(
        error_id,
        fixed_in_version=fixed_in_version,
        linked_github_issue=linked_github_issue,
        linked_github_pr=linked_github_pr,
        linked_commit_sha=linked_commit_sha,
    )
    db.commit()


def purger_bugs(db: Session) -> int:
    """Purge tout le journal d'erreurs, puis commit. Retour : nombre d'entrées supprimées."""
    count = ErrorLogRepository(db).purge_all()
    db.commit()
    return count


def purger_resolus_anciens(db: Session, days: int) -> int:
    """Purge les bugs résolus depuis plus de ``days`` jours, puis commit."""
    count = ErrorLogRepository(db).purge_resolved_older_than_days(days)
    db.commit()
    return count


def purger_ignores(db: Session) -> int:
    """Purge tous les bugs marqués ignorés, puis commit."""
    count = ErrorLogRepository(db).purge_ignored()
    db.commit()
    return count


def purger_occurrences(db: Session, error_id: int) -> int:
    """Purge les occurrences détaillées d'un bug (le bug groupé est conservé), puis commit."""
    count = ErrorLogRepository(db).purge_occurrences_for(error_id)
    db.commit()
    return count


def _fmt_dt(value: Any) -> str:
    if not isinstance(value, datetime):
        return "—"
    return value.strftime("%Y-%m-%d %H:%M UTC")


def generer_rapport_developpeur(
    entry: dict[str, Any], occurrences: list[dict[str, Any]] | None = None
) -> str:
    """Génère le rapport Markdown « développeur » d'un bug (spec §9.3).

    Fonction pure (aucune écriture, aucun commit) : lecture seule sur des
    données déjà rédigées (``entry``/``occurrences`` viennent du repository).
    Le contenu peut être partagé tel quel (assistant IA, ticket) sans exposer
    de secret. ``Request ID dernière occurrence`` provient de la 1ère ligne
    d'``occurrences`` (déjà triée plus-récent-d'abord) si disponible, sinon du
    bug groupé lui-même (occurrences purgées ou bug à occurrence unique).
    """
    occurrences = occurrences or []
    last_request_id = occurrences[0]["request_id"] if occurrences else entry.get("request_id")
    route = f"{entry.get('method') or ''} {entry.get('path') or ''}".strip() or "—"
    lines = [
        f"## Bug #{entry.get('id')} — {entry.get('exc_type') or 'Exception'}",
        "",
        f"Gravité : {entry.get('severity') or '—'}",
        f"Catégorie : {entry.get('category') or '—'}",
        f"Statut : {entry.get('status') or '—'}",
        f"Occurrences : {entry.get('occurrence_count') or 1}",
        f"Première apparition : {_fmt_dt(entry.get('first_seen_at') or entry.get('created_at'))}",
        f"Dernière apparition : {_fmt_dt(entry.get('last_seen_at') or entry.get('created_at'))}",
        f"Version : {entry.get('app_version') or '—'}",
        f"Source : {entry.get('source') or '—'}",
        f"Route : {route}",
        f"Request ID dernière occurrence : {last_request_id or '—'}",
        "",
        "### Message",
        entry.get("message") or "—",
        "",
        "### Traceback",
        "```",
        entry.get("traceback") or "—",
        "```",
        "",
        "### Contexte rédigé",
        f"- Environnement : {entry.get('environment') or '—'}",
        f"- Commit : {entry.get('commit_sha') or '—'}",
        f"- Route (nom) : {entry.get('route_name') or '—'}",
        f"- Utilisateur : {entry.get('username') or '—'} ({entry.get('user_role') or '—'})",
        f"- Query string : {entry.get('query_string_redacted') or '—'}",
        f"- Corps de requête : {entry.get('request_body_redacted') or '—'}",
    ]
    return "\n".join(lines)
