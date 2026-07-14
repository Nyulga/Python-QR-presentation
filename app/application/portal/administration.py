"""Administration des entreprises et comptes du portail (superadmin intranet).

Couche : application (SRP spec §14 — ``PortalAccountAdministrationService``).
Consommée UNIQUEMENT par l'intranet (section « Accès clients », Lot 5) via le
compte SQL ``apsys_portal_admin`` — jamais par les routes publiques.

Règles portées ici (spec §13/§10.1) :
- mot de passe TEMPORAIRE généré aléatoirement (conforme politique), renvoyé
  UNE SEULE FOIS à l'appelant pour affichage — jamais journalisé, jamais relu ;
- tout nouveau compte (et toute réinitialisation) impose le changement de mot
  de passe à la première connexion (``force_password_change``) ;
- désactivation (compte OU entreprise) : effet immédiat sur les sessions —
  bump de ``session_version`` côté compte, contrôle du statut d'entreprise à
  chaque validation de session côté ``PortalSessionService`` ;
- chaque action est auditée dans ``portal_audit_logs`` ; l'écho au journal
  interne intranet (noms ``portal_*`` de la spec §13) est posé par les routes
  du Lot 5 (arbitrage A4).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from app.core.security import hash_password
from app.domain.portal.entities import PortalAccount, PortalOrganization
from app.domain.portal.errors import (
    AccountNotFoundError,
    OrganizationNotFoundError,
    UsernameAlreadyExistsError,
    UsernameInvalidError,
)
from app.domain.portal.ports import (
    PortalAccountRepositoryPort,
    PortalOrganizationRepositoryPort,
    PortalSessionRepositoryPort,
)
from app.domain.portal.rules import (
    ACCOUNT_STATUS_ACTIVE,
    ACCOUNT_STATUS_DISABLED,
    EVENT_ACCOUNT_CREATED,
    EVENT_ACCOUNT_STATUS,
    EVENT_ORGANIZATION_CREATED,
    EVENT_ORGANIZATION_STATUS,
    EVENT_PASSWORD_RESET,
    ORGANIZATION_STATUS_ACTIVE,
    ORGANIZATION_STATUS_DISABLED,
    OUTCOME_SUCCESS,
    generate_opaque_id,
    generate_temporary_password,
    is_valid_username,
    normalize_username,
    utc_now,
)

from .audit import PortalAuditService


class PortalAccountAdministrationService:
    """Crée et administre entreprises et comptes clients (superadmin)."""

    def __init__(
        self,
        organizations: PortalOrganizationRepositoryPort,
        accounts: PortalAccountRepositoryPort,
        sessions: PortalSessionRepositoryPort,
        audit: PortalAuditService,
        *,
        hash_password_func: Callable[[str], str] = hash_password,
        temp_password_factory: Callable[[], str] = generate_temporary_password,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._organizations = organizations
        self._accounts = accounts
        self._sessions = sessions
        self._audit = audit
        self._hash_password = hash_password_func
        self._temp_password = temp_password_factory
        self._clock = clock

    # ------------------------------------------------------------- entreprises

    def create_organization(
        self, display_name: str, *, created_by_user_id: int | None = None
    ) -> PortalOrganization:
        """Crée une entreprise portail (``public_key`` UUID4 non séquentiel)."""
        name = str(display_name or "").strip()
        if not name:
            raise ValueError("Le nom de l'entreprise est obligatoire.")
        organization = self._organizations.create(
            public_key=generate_opaque_id(),
            display_name=name,
            created_by_user_id=created_by_user_id,
        )
        self._audit.record(
            EVENT_ORGANIZATION_CREATED,
            OUTCOME_SUCCESS,
            organization_id=organization.id,
            metadata={"display_name": name, "acting_user_id": created_by_user_id},
        )
        return organization

    def set_organization_status(
        self, organization_id: int, *, active: bool, acting_user_id: int | None = None
    ) -> None:
        """Active/désactive une entreprise.

        La désactivation bloque IMMÉDIATEMENT connexions et sessions de tous
        ses comptes : le statut d'entreprise est vérifié à chaque
        authentification et à chaque validation de session (dénormalisé par le
        repository comptes) — aucun parcours des comptes nécessaire.
        """
        status = ORGANIZATION_STATUS_ACTIVE if active else ORGANIZATION_STATUS_DISABLED
        if not self._organizations.set_status(organization_id, status):
            raise OrganizationNotFoundError(f"Entreprise portail inconnue : {organization_id}")
        self._audit.record(
            EVENT_ORGANIZATION_STATUS,
            OUTCOME_SUCCESS,
            organization_id=organization_id,
            metadata={"status": status, "acting_user_id": acting_user_id},
        )

    # ------------------------------------------------------------------ comptes

    def create_account(
        self,
        organization_id: int,
        username_raw: str,
        *,
        created_by_user_id: int | None = None,
    ) -> tuple[PortalAccount, str]:
        """Crée un compte client et renvoie ``(compte, mot de passe temporaire)``.

        Le mot de passe temporaire n'est CONNU que de la valeur de retour :
        l'UI l'affiche une seule fois puis il n'existe plus qu'en hash Argon2id.
        """
        if self._organizations.get_by_id(organization_id) is None:
            raise OrganizationNotFoundError(f"Entreprise portail inconnue : {organization_id}")
        username = normalize_username(username_raw)
        if not is_valid_username(username):
            raise UsernameInvalidError(
                "Identifiant invalide : 3 à 100 caractères parmi a-z 0-9 . _ -, "
                "commençant par une lettre ou un chiffre."
            )
        if self._accounts.get_by_username(username) is not None:
            raise UsernameAlreadyExistsError(f"Identifiant déjà utilisé : {username}")

        temporary_password = self._temp_password()
        account = self._accounts.create(
            organization_id=organization_id,
            username_normalized=username,
            password_hash=self._hash_password(temporary_password),
            force_password_change=True,
        )
        self._audit.record(
            EVENT_ACCOUNT_CREATED,
            OUTCOME_SUCCESS,
            account_id=account.id,
            organization_id=organization_id,
            metadata={"username": username, "acting_user_id": created_by_user_id},
        )
        return account, temporary_password

    def reset_password(
        self, account_id: int, *, acting_user_id: int | None = None
    ) -> tuple[PortalAccount, str]:
        """Réinitialise le mot de passe (superadmin, V1 sans email — spec §10.1).

        Nouveau temporaire + ``force_password_change`` + invalidation GLOBALE
        des sessions (bump atomique de ``session_version`` dans
        ``set_password``) ; la révocation des lignes est un simple confort.
        """
        account = self._accounts.get_by_id(account_id)
        if account is None:
            raise AccountNotFoundError(f"Compte portail inconnu : {account_id}")
        temporary_password = self._temp_password()
        self._accounts.set_password(
            account.id,
            password_hash=self._hash_password(temporary_password),
            force_password_change=True,
            changed_at=self._clock(),
        )
        self._sessions.revoke_all_for_account(account.id, at=self._clock())
        self._audit.record(
            EVENT_PASSWORD_RESET,
            OUTCOME_SUCCESS,
            account_id=account.id,
            organization_id=account.organization_id,
            metadata={"acting_user_id": acting_user_id},
        )
        refreshed = self._accounts.get_by_id(account.id)
        return (refreshed or account), temporary_password

    def set_account_status(
        self, account_id: int, *, active: bool, acting_user_id: int | None = None
    ) -> None:
        """Active/désactive un compte ; la désactivation tue ses sessions."""
        account = self._accounts.get_by_id(account_id)
        if account is None:
            raise AccountNotFoundError(f"Compte portail inconnu : {account_id}")
        status = ACCOUNT_STATUS_ACTIVE if active else ACCOUNT_STATUS_DISABLED
        # Bump de version UNIQUEMENT à la désactivation : les sessions mortes
        # ne ressuscitent pas à la réactivation (elles restent d'une version
        # antérieure ou révoquées) — le client se reconnecte simplement.
        self._accounts.set_status(account_id, status, bump_session_version=not active)
        if not active:
            self._sessions.revoke_all_for_account(account_id, at=self._clock())
        self._audit.record(
            EVENT_ACCOUNT_STATUS,
            OUTCOME_SUCCESS,
            account_id=account_id,
            organization_id=account.organization_id,
            metadata={"status": status, "acting_user_id": acting_user_id},
        )
