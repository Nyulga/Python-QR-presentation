"""Entités et objets-résultats du domaine portail client.

Couche : domaine pur (stdlib uniquement — dataclasses gelées, aucune dépendance
framework/ORM). Les entités reflètent les tables de la base ``apsys_qr_portal``
(chaîne ``alembic/portal``) mais n'en dépendent pas : ce sont les repositories
(infrastructure) qui font la correspondance ligne SQL ↔ entité.

Convention temporelle du portail : tous les horodatages écrits par
l'application sont en **UTC naïf** (cf. ``rules.utc_now``) ; les colonnes à
défaut ``CURRENT_TIMESTAMP`` (``created_at``/``updated_at``) sont purement
informatives et ne participent à aucune décision métier.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any


@dataclass(frozen=True, slots=True)
class PortalOrganization:
    """Entreprise cliente du portail (table ``portal_organizations``)."""

    id: int
    public_key: str
    display_name: str
    status: str
    created_by_user_id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class PortalAccount:
    """Compte de connexion client (table ``portal_accounts``).

    ``organization_status`` est dénormalisé par les repositories (JOIN sur
    ``portal_organizations``) : une entreprise désactivée doit bloquer la
    connexion et invalider les sessions de TOUS ses comptes, sans requête
    supplémentaire dans les services.
    """

    id: int
    organization_id: int
    username_normalized: str
    password_hash: str
    status: str
    force_password_change: bool
    failed_login_count: int
    locked_until: datetime | None
    password_changed_at: datetime | None
    session_version: int
    last_login_at: datetime | None
    organization_status: str = "active"
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class PortalSession:
    """Session serveur (table ``portal_sessions``) — le token n'apparaît JAMAIS ici.

    Seul son hash SHA-256 est connu du serveur ; le token en clair ne vit que
    dans le cookie du navigateur client.
    """

    id: int
    account_id: int
    token_hash: str
    session_version: int
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    revoked_at: datetime | None = None
    user_agent_hash: str | None = None
    ip_hash: str | None = None


@dataclass(frozen=True, slots=True)
class PortalAssetAccess:
    """Droit d'accès explicite d'une entreprise à un asset (table ``portal_asset_access``).

    ``portal_asset_id`` est l'identifiant OPAQUE exposé dans les URL du portail
    (jamais la série). Refus par défaut : sans ligne active ici, un asset est
    invisible pour le portail.
    """

    id: int
    portal_asset_id: str
    organization_id: int
    asset_type: str
    normalized_serial: str
    is_active: bool
    source_asset_reference: str | None = None
    granted_at: datetime | None = None
    revoked_at: datetime | None = None
    source_sync_reference: str | None = None


@dataclass(frozen=True, slots=True)
class PortalOrganizationClient:
    """Rattachement d'une entreprise portail à un nom de fiche client intranet.

    Table ``portal_organization_clients`` (migration 0002). Le lien est fait par
    NOM (aucune FK inter-bases : le registre ``clients`` vit dans la base
    principale, cette table dans ``apsys_qr_portal``). ``client_name`` conserve
    la saisie d'origine (affichage) ; ``client_name_normalized`` (casse/espaces
    normalisés par le MÊME normaliseur que le registre intranet) porte l'index
    et la contrainte d'unicité par entreprise, et sert la correspondance de
    l'auto-grant post-synchro. Plusieurs noms par entreprise (orthographes
    multiples des classeurs Legacy).
    """

    id: int
    organization_id: int
    client_name: str
    client_name_normalized: str
    is_active: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class PortalSavRequestPhoto:
    """Photo jointe à une demande SAV client (table ``portal_sav_request_photos``).

    ``content_type`` est le type CONSTATÉ par signature (magic bytes) au dépôt,
    jamais celui annoncé par le client. ``content`` n'est chargé que par les
    lectures qui en ont besoin (relève/affichage intranet) : les listes le
    laissent à ``None`` pour ne pas trimballer des mégaoctets inutiles.

    ``transferred_at`` marque la recopie de la photo en pièce jointe du dossier
    RMA, À LA CONVERSION (une demande client ne crée aucun dossier — D9 — donc
    aucune pièce jointe ne peut exister avant ce geste humain).
    """

    id: int
    request_id: int
    content_type: str
    size_bytes: int
    original_filename: str | None = None
    content: bytes | None = None
    transferred_at: datetime | None = None
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class PortalSavRequestDraft:
    """Demande SAV VALIDÉE, prête à être déposée (table ``portal_sav_requests``).

    Objet de transfert produit par le cas d'usage de dépôt après TOUS ses
    contrôles (rattachement du produit à l'entreprise vérifié côté serveur
    depuis la session, champs bornés, photos reniflées). Le repository ne
    revalide rien : il écrit.
    """

    public_key: str
    organization_id: int
    account_id: int
    portal_asset_id: str
    normalized_serial: str
    contact_name: str
    contact_email: str
    contact_phone: str | None
    problem_description: str
    submitted_at: datetime
    photos: tuple[PortalSavRequestPhoto, ...] = ()


@dataclass(frozen=True, slots=True)
class PortalSavRequest:
    """Demande SAV déposée depuis l'espace client (table ``portal_sav_requests``).

    ⛔ D9 : cette entité ne porte NI numéro RMA, NI statut d'avancement métier —
    seulement son état de RELÈVE (``pending``/``collected``). Le client n'en voit
    jamais rien : après dépôt, le portail affiche « Demande reçue » et rien de
    plus (décision PO P-2).

    ``collected_demande_id`` référence ``demandes_sav.id`` de la base PRINCIPALE
    (aucune FK inter-bases).
    """

    id: int
    public_key: str
    organization_id: int
    account_id: int
    portal_asset_id: str
    normalized_serial: str
    contact_name: str
    contact_email: str
    contact_phone: str | None
    problem_description: str
    photo_count: int
    collect_state: str
    submitted_at: datetime
    collected_at: datetime | None = None
    collected_demande_id: int | None = None


@dataclass(frozen=True, slots=True)
class PortalAuditEvent:
    """Événement d'audit portail (table ``portal_audit_logs``).

    INTERDITS ici (spec §6.1) : mot de passe, hash de mot de passe, token de
    session, cookie, token QR, numéro de série en clair non nécessaire —
    utiliser ``rules.mask_serial`` dans ``metadata`` le cas échéant.
    """

    event_type: str
    outcome: str
    account_id: int | None = None
    organization_id: int | None = None
    asset_type: str | None = None
    portal_asset_id: str | None = None
    request_id: str | None = None
    ip_hash: str | None = None
    user_agent_hash: str | None = None
    metadata: dict[str, Any] | None = None


class AuthenticationOutcome(Enum):
    """Issue INTERNE d'une tentative de connexion (audit / décision de flux).

    ⚠️ Distinction interne uniquement : la présentation doit toujours afficher
    le MÊME message générique (« Identifiant ou mot de passe incorrect. »)
    pour ``INVALID_CREDENTIALS``, ``LOCKED`` et ``DISABLED`` — ne jamais
    révéler l'existence, l'état ou le verrouillage d'un compte.
    """

    SUCCESS = "success"
    INVALID_CREDENTIALS = "invalid_credentials"
    LOCKED = "locked"
    DISABLED = "disabled"


@dataclass(frozen=True, slots=True)
class AuthenticationResult:
    """Résultat d'authentification retourné par ``PortalAuthenticationService``."""

    outcome: AuthenticationOutcome
    account: PortalAccount | None = None
    must_change_password: bool = False

    @property
    def is_success(self) -> bool:
        return self.outcome is AuthenticationOutcome.SUCCESS


class PasswordChangeOutcome(Enum):
    """Issue d'un changement de mot de passe par le client."""

    SUCCESS = "success"
    INVALID_CURRENT = "invalid_current"
    WEAK_PASSWORD = "weak_password"


@dataclass(frozen=True, slots=True)
class PasswordChangeResult:
    """Résultat de changement de mot de passe (+ griefs de politique si faible)."""

    outcome: PasswordChangeOutcome
    policy_errors: list[str] = field(default_factory=list)

    @property
    def is_success(self) -> bool:
        return self.outcome is PasswordChangeOutcome.SUCCESS


@dataclass(frozen=True, slots=True)
class SessionContext:
    """Contexte d'une session VALIDÉE : la session et son compte (frais)."""

    session: PortalSession
    account: PortalAccount
