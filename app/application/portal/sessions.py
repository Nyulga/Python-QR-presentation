"""Cycle de vie des sessions serveur du portail client.

Couche : application (SRP spec §14 — ``PortalSessionService``).
Dépendances : ports sessions/comptes + règles pures (tokens).

Modèle (spec §10.2) :
- le NAVIGATEUR porte le token aléatoire (cookie HttpOnly, Lot 3) ; le serveur
  n'en stocke que le hash SHA-256 ;
- expiration ABSOLUE : ``absolute_seconds`` (8 h) après création ;
- INACTIVITÉ : ``inactivity_seconds`` (30 min) glissants via ``last_seen_at`` ;
- ``session_version`` : la session n'est valide que si sa version égale celle
  du compte — tout changement/réinitialisation de mot de passe ou
  désactivation (bump atomique côté compte) invalide TOUT, sans parcourir les
  sessions ;
- compte ou entreprise non actifs ⇒ session refusée (et révoquée au passage).

La validation retourne ``None`` sans distinction de cause : la route (Lot 3)
redirige simplement vers la connexion.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

from app.domain.portal.entities import PortalAccount, SessionContext
from app.domain.portal.ports import (
    PortalAccountRepositoryPort,
    PortalSessionRepositoryPort,
)
from app.domain.portal.rules import (
    ACCOUNT_STATUS_ACTIVE,
    EVENT_LOGOUT,
    ORGANIZATION_STATUS_ACTIVE,
    OUTCOME_SUCCESS,
    generate_session_token,
    hash_session_token,
    utc_now,
)

from .audit import PortalAuditService


class PortalSessionService:
    """Crée, valide, tourne et révoque les sessions serveur du portail."""

    def __init__(
        self,
        sessions: PortalSessionRepositoryPort,
        accounts: PortalAccountRepositoryPort,
        audit: PortalAuditService,
        *,
        inactivity_seconds: int = 30 * 60,
        absolute_seconds: int = 8 * 60 * 60,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._sessions = sessions
        self._accounts = accounts
        self._audit = audit
        self._inactivity = timedelta(seconds=max(60, int(inactivity_seconds)))
        self._absolute = timedelta(seconds=max(60, int(absolute_seconds)))
        self._clock = clock

    # ------------------------------------------------------------------ création

    def open_session(
        self,
        account_id: int,
        *,
        ip_hash: str | None = None,
        user_agent_hash: str | None = None,
    ) -> str | None:
        """Ouvre une session et renvoie le token CLAIR (à poser en cookie).

        Le compte est TOUJOURS relu (jamais un objet passé par l'appelant) :
        la session embarque ainsi la ``session_version`` COURANTE — c'est ce
        qui rend la rotation post-changement-de-mot-de-passe correcte.
        Renvoie ``None`` si le compte n'est plus utilisable (défense en
        profondeur ; l'appelant vient normalement d'authentifier).
        """
        account = self._accounts.get_by_id(account_id)
        if (
            account is None
            or account.status != ACCOUNT_STATUS_ACTIVE
            or account.organization_status != ORGANIZATION_STATUS_ACTIVE
        ):
            return None
        token = generate_session_token()
        now = self._clock()
        self._sessions.create(
            account_id=account.id,
            token_hash=hash_session_token(token),
            session_version=account.session_version,
            created_at=now,
            expires_at=now + self._absolute,
            user_agent_hash=user_agent_hash,
            ip_hash=ip_hash,
        )
        return token

    # ---------------------------------------------------------------- validation

    def validate(self, token: str | None) -> SessionContext | None:
        """Valide un token de cookie. ``None`` = session refusée (cause muette).

        Toute anomalie durable (version périmée, compte/entreprise inactifs)
        révoque la ligne au passage — simple hygiène : la sécurité ne dépend
        pas de cette révocation mais des comparaisons faites ici à CHAQUE appel.
        """
        if not token:
            return None
        session = self._sessions.get_by_token_hash(hash_session_token(token))
        if session is None or session.revoked_at is not None:
            return None
        now = self._clock()
        if session.expires_at <= now:
            return None
        if session.last_seen_at + self._inactivity <= now:
            self._sessions.revoke(session.id, at=now)
            return None
        account = self._accounts.get_by_id(session.account_id)
        if not self._account_usable(account, session.session_version):
            self._sessions.revoke(session.id, at=now)
            return None
        assert account is not None  # garanti par ``_account_usable``
        self._sessions.touch(session.id, last_seen_at=now)
        return SessionContext(session=session, account=account)

    @staticmethod
    def _account_usable(account: PortalAccount | None, session_version: int) -> bool:
        """Le compte permet-il encore d'honorer une session de cette version ?"""
        return (
            account is not None
            and account.status == ACCOUNT_STATUS_ACTIVE
            and account.organization_status == ORGANIZATION_STATUS_ACTIVE
            and account.session_version == session_version
        )

    # ------------------------------------------------------- rotation / clôture

    def rotate(
        self,
        token: str | None,
        account_id: int,
        *,
        ip_hash: str | None = None,
        user_agent_hash: str | None = None,
    ) -> str | None:
        """Remplace la session courante par une NEUVE (rotation, spec §10.2).

        Utilisée après connexion et après changement de mot de passe : révoque
        l'ancienne ligne (si encore vivante) puis ouvre une session sur l'état
        FRAIS du compte (nouvelle ``session_version`` incluse).
        """
        if token:
            old = self._sessions.get_by_token_hash(hash_session_token(token))
            if old is not None and old.revoked_at is None:
                self._sessions.revoke(old.id, at=self._clock())
        return self.open_session(
            account_id, ip_hash=ip_hash, user_agent_hash=user_agent_hash
        )

    def close(
        self,
        token: str | None,
        *,
        request_id: str | None = None,
        ip_hash: str | None = None,
        user_agent_hash: str | None = None,
    ) -> bool:
        """Déconnexion : révoque la session du token. True si une session vivait."""
        if not token:
            return False
        session = self._sessions.get_by_token_hash(hash_session_token(token))
        if session is None or session.revoked_at is not None:
            return False
        self._sessions.revoke(session.id, at=self._clock())
        self._audit.record(
            EVENT_LOGOUT,
            OUTCOME_SUCCESS,
            account_id=session.account_id,
            request_id=request_id,
            ip_hash=ip_hash,
            user_agent_hash=user_agent_hash,
        )
        return True

    def revoke_all_for_account(self, account_id: int) -> int:
        """Révoque toutes les sessions vivantes du compte (admin / réinitialisation)."""
        return self._sessions.revoke_all_for_account(account_id, at=self._clock())

    # ------------------------------------------------------------------ entretien

    def purge_expired(self) -> int:
        """Purge physique des sessions mortes (jamais indispensable à la sécurité)."""
        return self._sessions.delete_expired(now=self._clock())
