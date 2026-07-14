"""Authentification du portail client (connexion + changement de mot de passe).

Couche : application (SRP spec §14 — ``PortalAuthenticationService``).
Dépendances : ports du domaine + primitives de mot de passe injectées
(par défaut celles du projet : Argon2id via ``app/core/security``).

Règles de sécurité portées ici :
- réponse GÉNÉRIQUE unique quelle que soit la cause (compte inconnu, désactivé,
  verrouillé, entreprise désactivée, mauvais mot de passe) — la distinction
  n'existe que dans l'audit interne (``AuthenticationOutcome``) ;
- anti-énumération TEMPORELLE : le hash est TOUJOURS vérifié, même pour un
  compte inconnu (hash factice — ``verify_password_or_dummy``, audit A21) ;
- verrouillage temporaire après ``max_failed_attempts`` échecs consécutifs
  (``lockout_seconds``) ; le compteur ne se réinitialise QUE sur succès ou
  pose d'un nouveau mot de passe — après un verrouillage expiré, un nouvel
  échec re-verrouille immédiatement (choix assumé V1, anti-bruteforce strict) ;
- l'invalidation des sessions au changement de mot de passe est ATOMIQUE :
  ``set_password`` incrémente ``session_version`` dans le même UPDATE.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

from app.core.security import (
    hash_password,
    validate_password_strength,
    verify_password_or_dummy,
)
from app.domain.portal.entities import (
    AuthenticationOutcome,
    AuthenticationResult,
    PasswordChangeOutcome,
    PasswordChangeResult,
)
from app.domain.portal.ports import PortalAccountRepositoryPort
from app.domain.portal.rules import (
    ACCOUNT_STATUS_ACTIVE,
    EVENT_LOGIN,
    EVENT_PASSWORD_CHANGE,
    ORGANIZATION_STATUS_ACTIVE,
    OUTCOME_DENIED,
    OUTCOME_SUCCESS,
    normalize_username,
    utc_now,
)

from .audit import PortalAuditService


class PortalAuthenticationService:
    """Vérifie les identifiants clients et gère le changement de mot de passe."""

    def __init__(
        self,
        accounts: PortalAccountRepositoryPort,
        audit: PortalAuditService,
        *,
        max_failed_attempts: int = 5,
        lockout_seconds: int = 15 * 60,
        verify_password: Callable[[str, str | None], bool] = verify_password_or_dummy,
        hash_password_func: Callable[[str], str] = hash_password,
        password_policy: Callable[[str], list[str]] = validate_password_strength,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._accounts = accounts
        self._audit = audit
        self._max_failed_attempts = max(1, int(max_failed_attempts))
        self._lockout_seconds = max(1, int(lockout_seconds))
        self._verify_password = verify_password
        self._hash_password = hash_password_func
        self._password_policy = password_policy
        self._clock = clock

    def authenticate(
        self,
        username_raw: str,
        password: str,
        *,
        ip_hash: str | None = None,
        user_agent_hash: str | None = None,
        request_id: str | None = None,
    ) -> AuthenticationResult:
        """Tente une connexion. Ne lève jamais : résultat typé, générique dehors."""
        username = normalize_username(username_raw)
        account = self._accounts.get_by_username(username) if username else None

        # Vérification SYSTÉMATIQUE (hash factice si compte inconnu) : le temps
        # de réponse ne révèle pas l'existence d'un identifiant (audit A21).
        password_ok = self._verify_password(
            password, account.password_hash if account else None
        )
        now = self._clock()

        def _denied(reason: str, outcome: AuthenticationOutcome) -> AuthenticationResult:
            self._audit.record(
                EVENT_LOGIN,
                OUTCOME_DENIED,
                account_id=account.id if account else None,
                organization_id=account.organization_id if account else None,
                request_id=request_id,
                ip_hash=ip_hash,
                user_agent_hash=user_agent_hash,
                # L'identifiant TENTÉ est journalisé (détection d'attaque) ;
                # jamais le mot de passe ni son hash.
                metadata={"reason": reason, "username": username},
            )
            return AuthenticationResult(outcome=outcome)

        if account is None:
            return _denied("unknown_account", AuthenticationOutcome.INVALID_CREDENTIALS)
        if account.status != ACCOUNT_STATUS_ACTIVE:
            return _denied("account_" + account.status, AuthenticationOutcome.DISABLED)
        if account.organization_status != ORGANIZATION_STATUS_ACTIVE:
            return _denied("organization_disabled", AuthenticationOutcome.DISABLED)
        if account.locked_until is not None and account.locked_until > now:
            # Pendant un verrouillage : refus SANS incrément (pas d'extension
            # infinie du verrou par l'attaquant lui-même).
            return _denied("locked", AuthenticationOutcome.LOCKED)
        if not password_ok:
            # Lecture puis écriture non transactionnelles : acceptable en
            # mono-worker (déploiement imposé par la mission §11) — au pire un
            # verrouillage posé une itération plus tard.
            failures = account.failed_login_count + 1
            lock_until = (
                now + timedelta(seconds=self._lockout_seconds)
                if failures >= self._max_failed_attempts
                else None
            )
            self._accounts.record_login_failure(account.id, lock_until=lock_until)
            reason = "bad_password_locked" if lock_until else "bad_password"
            return _denied(reason, AuthenticationOutcome.INVALID_CREDENTIALS)

        self._accounts.record_login_success(account.id, at=now)
        self._audit.record(
            EVENT_LOGIN,
            OUTCOME_SUCCESS,
            account_id=account.id,
            organization_id=account.organization_id,
            request_id=request_id,
            ip_hash=ip_hash,
            user_agent_hash=user_agent_hash,
        )
        return AuthenticationResult(
            outcome=AuthenticationOutcome.SUCCESS,
            account=account,
            must_change_password=account.force_password_change,
        )

    def change_password(
        self,
        account_id: int,
        current_password: str,
        new_password: str,
        *,
        ip_hash: str | None = None,
        user_agent_hash: str | None = None,
        request_id: str | None = None,
    ) -> PasswordChangeResult:
        """Changement de mot de passe PAR LE CLIENT (session déjà validée).

        Exige le mot de passe actuel ; applique la politique du projet (12+/4
        classes) ; refuse la réutilisation à l'identique ; pose le nouveau hash
        en levant ``force_password_change`` et en invalidant TOUTES les
        sessions (bump atomique de ``session_version`` côté repository).
        La rotation de session de l'appelant est du ressort du
        ``PortalSessionService`` (route Lot 3).
        """
        account = self._accounts.get_by_id(account_id)
        current_ok = self._verify_password(
            current_password, account.password_hash if account else None
        )
        active = (
            account is not None
            and account.status == ACCOUNT_STATUS_ACTIVE
            and account.organization_status == ORGANIZATION_STATUS_ACTIVE
        )
        if not (active and current_ok):
            self._audit.record(
                EVENT_PASSWORD_CHANGE,
                OUTCOME_DENIED,
                account_id=account.id if account else None,
                organization_id=account.organization_id if account else None,
                request_id=request_id,
                ip_hash=ip_hash,
                user_agent_hash=user_agent_hash,
                metadata={"reason": "invalid_current" if account else "unknown_account"},
            )
            return PasswordChangeResult(outcome=PasswordChangeOutcome.INVALID_CURRENT)

        policy_errors = list(self._password_policy(new_password))
        if new_password == current_password:
            policy_errors.append("different de l'actuel")
        if policy_errors:
            # Refus de politique : PAS d'événement d'audit (aucun signal de
            # sécurité — et surtout aucun détail du mot de passe nulle part).
            return PasswordChangeResult(
                outcome=PasswordChangeOutcome.WEAK_PASSWORD, policy_errors=policy_errors
            )

        assert account is not None  # garanti par ``active`` ci-dessus
        self._accounts.set_password(
            account.id,
            password_hash=self._hash_password(new_password),
            force_password_change=False,
            changed_at=self._clock(),
        )
        self._audit.record(
            EVENT_PASSWORD_CHANGE,
            OUTCOME_SUCCESS,
            account_id=account.id,
            organization_id=account.organization_id,
            request_id=request_id,
            ip_hash=ip_hash,
            user_agent_hash=user_agent_hash,
        )
        return PasswordChangeResult(outcome=PasswordChangeOutcome.SUCCESS)
