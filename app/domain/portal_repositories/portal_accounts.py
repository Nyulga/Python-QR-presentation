"""Repository SQL des comptes clients (table ``portal_accounts``).

Couche : infrastructure (implémente ``PortalAccountRepositoryPort``).
Base : ``apsys_qr_portal`` — SQL explicite, pas d'ORM.

Décisions clés :
- chaque lecture JOINt ``portal_organizations`` pour dénormaliser
  ``organization_status`` : une entreprise désactivée bloque connexion ET
  sessions de tous ses comptes sans requête supplémentaire dans les services ;
- ``set_password`` incrémente ``session_version`` DANS LE MÊME UPDATE que le
  hash : l'invalidation globale des sessions est atomique par construction
  (spec §10.2) — c'est la raison d'être de cette colonne ;
- côté public, le compte SQL ``apsys_portal_public`` n'a que SELECT/UPDATE sur
  cette table (pas d'INSERT/DELETE) : ``create`` n'est atteignable que depuis
  l'intranet (``apsys_portal_admin``).

Correctif Lot 6 (revue post-mission) : ``create()`` capture désormais la
violation de la contrainte UNIQUE (``uq_portal_accounts_username``) et la
traduit en ``UsernameAlreadyExistsError`` — la vérification préalable côté
service (``get_by_username``) laisse une fenêtre de concurrence (deux
créations quasi simultanées du même identifiant) où seule la contrainte SQL
tranche réellement ; sans cette capture, la seconde création levait une
``IntegrityError`` SQLAlchemy brute jusqu'à la route (500 générique).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from app.domain.portal.entities import PortalAccount
from app.domain.portal.errors import UsernameAlreadyExistsError

_SELECT = """
    SELECT a.id, a.organization_id, a.username_normalized, a.password_hash,
           a.status, a.force_password_change, a.failed_login_count,
           a.locked_until, a.password_changed_at, a.session_version,
           a.last_login_at, a.created_at, a.updated_at,
           o.status AS organization_status
    FROM portal_accounts a
    JOIN portal_organizations o ON o.id = a.organization_id
"""


def _map(row: Any) -> PortalAccount:
    return PortalAccount(
        id=int(row["id"]),
        organization_id=int(row["organization_id"]),
        username_normalized=str(row["username_normalized"]),
        password_hash=str(row["password_hash"]),
        status=str(row["status"]),
        force_password_change=bool(row["force_password_change"]),
        failed_login_count=int(row["failed_login_count"]),
        locked_until=row["locked_until"],
        password_changed_at=row["password_changed_at"],
        session_version=int(row["session_version"]),
        last_login_at=row["last_login_at"],
        organization_status=str(row["organization_status"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class SqlPortalAccountRepository:
    """Accès SQL aux comptes clients."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def get_by_id(self, account_id: int) -> PortalAccount | None:
        with self._engine.connect() as conn:
            row = conn.execute(
                text(_SELECT + " WHERE a.id = :id"), {"id": account_id}
            ).mappings().first()
        return _map(row) if row else None

    def get_by_username(self, username_normalized: str) -> PortalAccount | None:
        with self._engine.connect() as conn:
            row = conn.execute(
                text(_SELECT + " WHERE a.username_normalized = :u"),
                {"u": username_normalized},
            ).mappings().first()
        return _map(row) if row else None

    def create(
        self,
        *,
        organization_id: int,
        username_normalized: str,
        password_hash: str,
        force_password_change: bool,
    ) -> PortalAccount:
        """Insère le compte (statut ``active``, ``session_version=1``).

        L'unicité de ``username_normalized`` est garantie par la contrainte
        UNIQUE de la base ; l'appelant (administration) vérifie AVANT pour un
        message métier propre en chemin normal, mais c'est la contrainte SQL
        qui tranche réellement en cas de course (deux créations quasi
        simultanées du même identifiant) — traduite ici en
        ``UsernameAlreadyExistsError`` plutôt que de laisser fuiter
        l'``IntegrityError`` SQLAlchemy brute jusqu'à la route.
        """
        try:
            with self._engine.begin() as conn:
                result = conn.execute(
                    text(
                        """
                        INSERT INTO portal_accounts
                          (organization_id, username_normalized, password_hash,
                           force_password_change)
                        VALUES (:org, :u, :h, :force)
                        """
                    ),
                    {
                        "org": organization_id,
                        "u": username_normalized,
                        "h": password_hash,
                        "force": force_password_change,
                    },
                )
                new_id = int(result.lastrowid)
                row = conn.execute(
                    text(_SELECT + " WHERE a.id = :id"), {"id": new_id}
                ).mappings().first()
        except IntegrityError as exc:
            raise UsernameAlreadyExistsError(
                f"Identifiant déjà utilisé : {username_normalized}"
            ) from exc
        assert row is not None
        return _map(row)

    def record_login_failure(self, account_id: int, *, lock_until: datetime | None) -> None:
        """Échec de connexion : incrémente le compteur, pose le verrou si fourni.

        UPDATE unique (atomique). ``lock_until=None`` laisse le verrou existant
        inchangé (CASE) — on ne raccourcit jamais un verrouillage en cours.
        """
        with self._engine.begin() as conn:
            conn.execute(
                text(
                    """
                    UPDATE portal_accounts
                    SET failed_login_count = failed_login_count + 1,
                        locked_until = CASE WHEN :lu IS NULL THEN locked_until ELSE :lu END
                    WHERE id = :id
                    """
                ),
                {"id": account_id, "lu": lock_until},
            )

    def record_login_success(self, account_id: int, *, at: datetime) -> None:
        """Connexion réussie : remet compteur/verrou à zéro, trace la date."""
        with self._engine.begin() as conn:
            conn.execute(
                text(
                    """
                    UPDATE portal_accounts
                    SET failed_login_count = 0, locked_until = NULL, last_login_at = :at
                    WHERE id = :id
                    """
                ),
                {"id": account_id, "at": at},
            )

    def set_password(
        self,
        account_id: int,
        *,
        password_hash: str,
        force_password_change: bool,
        changed_at: datetime,
    ) -> None:
        """Nouveau hash + ``session_version += 1`` : UN SEUL UPDATE.

        Toute session existante devient invalide instantanément (comparaison de
        version au moment de la validation). Remet aussi compteur/verrou à zéro
        (un mot de passe fraîchement posé repart sain).
        """
        with self._engine.begin() as conn:
            conn.execute(
                text(
                    """
                    UPDATE portal_accounts
                    SET password_hash = :h,
                        force_password_change = :force,
                        password_changed_at = :at,
                        session_version = session_version + 1,
                        failed_login_count = 0,
                        locked_until = NULL
                    WHERE id = :id
                    """
                ),
                {
                    "id": account_id,
                    "h": password_hash,
                    "force": force_password_change,
                    "at": changed_at,
                },
            )

    def set_status(
        self, account_id: int, status: str, *, bump_session_version: bool
    ) -> bool:
        """Change le statut ; le bump de version tue les sessions (désactivation).

        SQL entièrement statique (pas de fragment construit — bandit B608) :
        le bump conditionnel passe par un paramètre 0/1 dans l'expression.
        """
        with self._engine.begin() as conn:
            result = conn.execute(
                text(
                    """
                    UPDATE portal_accounts
                    SET status = :s,
                        session_version = session_version + :bump
                    WHERE id = :id
                    """
                ),
                {"s": status, "id": account_id, "bump": 1 if bump_session_version else 0},
            )
        return bool(result.rowcount)

    def list_for_organization(self, organization_id: int) -> list[PortalAccount]:
        with self._engine.connect() as conn:
            rows = conn.execute(
                text(_SELECT + " WHERE a.organization_id = :org ORDER BY a.username_normalized"),
                {"org": organization_id},
            ).mappings().all()
        return [_map(row) for row in rows]
