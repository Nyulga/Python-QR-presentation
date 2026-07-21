"""Ports (contrats) des repositories du portail client — DIP spec §14.

Couche : domaine pur. Les cas d'usage (``app/application/portal/``) dépendent
EXCLUSIVEMENT de ces ``Protocol`` — jamais de SQLAlchemy, de FastAPI ni d'une
implémentation concrète. Les implémentations SQL vivent dans
``app/domain/portal_repositories/portal_*.py`` (moteur base portail dédiée,
paquet délibérément séparé de ``app/domain/repositories/`` — cf. son propre
docstring — pour ne jamais coupler l'application publique à la base principale).

Interfaces volontairement SÉPARÉES (ISP) : pas de « repository universel ».

Contrat transactionnel : CHAQUE méthode d'écriture est atomique par elle-même
(une transaction par appel côté implémentation). Les flux critiques du portail
tiennent en UNE écriture grâce au schéma (ex. ``set_password`` incrémente
``session_version`` dans le MÊME UPDATE, invalidant toutes les sessions) —
aucun Unit of Work multi-repositories n'est donc nécessaire en V1.

Contrat des lectures : renvoyer ``None`` (jamais lever) quand l'objet n'existe
pas — le refus générique est une règle centrale du portail.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol

from app.domain.portal.entities import (
    PortalAccount,
    PortalAssetAccess,
    PortalAuditEvent,
    PortalOrganization,
    PortalOrganizationClient,
    PortalSession,
)


class PortalOrganizationRepositoryPort(Protocol):
    """Persistance des entreprises portail."""

    def get_by_id(self, organization_id: int) -> PortalOrganization | None: ...

    def get_by_public_key(self, public_key: str) -> PortalOrganization | None: ...

    def create(
        self,
        *,
        public_key: str,
        display_name: str,
        created_by_user_id: int | None,
    ) -> PortalOrganization: ...

    def set_status(self, organization_id: int, status: str) -> bool:
        """Renvoie False si l'entreprise n'existe pas (aucune ligne touchée)."""
        ...

    def list_all(self) -> list[PortalOrganization]: ...


class PortalAccountRepositoryPort(Protocol):
    """Persistance des comptes clients (avec statut d'entreprise dénormalisé)."""

    def get_by_id(self, account_id: int) -> PortalAccount | None: ...

    def get_by_username(self, username_normalized: str) -> PortalAccount | None: ...

    def create(
        self,
        *,
        organization_id: int,
        username_normalized: str,
        password_hash: str,
        force_password_change: bool,
    ) -> PortalAccount:
        """Lève ``app.domain.portal.errors.UsernameAlreadyExistsError`` si
        l'identifiant existe déjà — y compris pour une création concurrente
        qui passerait la vérification préalable de l'appelant (contrainte
        UNIQUE de la base comme filet ultime, traduite par l'implémentation)."""
        ...

    def record_login_failure(
        self, account_id: int, *, lock_until: datetime | None
    ) -> None:
        """Incrémente le compteur d'échecs ; pose ``locked_until`` si fourni."""
        ...

    def record_login_success(self, account_id: int, *, at: datetime) -> None:
        """Remet le compteur à zéro, lève le verrou, trace ``last_login_at``."""
        ...

    def set_password(
        self,
        account_id: int,
        *,
        password_hash: str,
        force_password_change: bool,
        changed_at: datetime,
    ) -> None:
        """Change le hash ET incrémente ``session_version`` dans le MÊME UPDATE.

        C'est l'invalidation globale des sessions (spec §10.2) : atomique par
        construction, aucune session existante ne survit au changement.
        """
        ...

    def set_status(
        self, account_id: int, status: str, *, bump_session_version: bool
    ) -> bool:
        """Change le statut ; ``bump_session_version=True`` tue les sessions."""
        ...

    def list_for_organization(self, organization_id: int) -> list[PortalAccount]: ...


class PortalSessionRepositoryPort(Protocol):
    """Persistance des sessions serveur (hash de token uniquement)."""

    def create(
        self,
        *,
        account_id: int,
        token_hash: str,
        session_version: int,
        created_at: datetime,
        expires_at: datetime,
        user_agent_hash: str | None,
        ip_hash: str | None,
    ) -> PortalSession: ...

    def get_by_token_hash(self, token_hash: str) -> PortalSession | None: ...

    def touch(self, session_id: int, *, last_seen_at: datetime) -> None: ...

    def revoke(self, session_id: int, *, at: datetime) -> None: ...

    def revoke_all_for_account(self, account_id: int, *, at: datetime) -> int:
        """Révoque toutes les sessions vivantes du compte ; renvoie le nombre."""
        ...

    def delete_expired(self, *, now: datetime) -> int:
        """Purge (DELETE) les sessions expirées ou révoquées ; renvoie le nombre."""
        ...


class PortalAssetAccessRepositoryPort(Protocol):
    """Persistance des droits d'accès produit/bundle."""

    def get_by_portal_asset_id(self, portal_asset_id: str) -> PortalAssetAccess | None: ...

    def find_active_for_org_by_serial(
        self, organization_id: int, normalized_serial: str
    ) -> PortalAssetAccess | None:
        """Droit ACTIF de cette entreprise sur cette série (tout type d'asset)."""
        ...

    def find_any_active_by_serial(
        self, asset_type: str, normalized_serial: str
    ) -> PortalAssetAccess | None:
        """Droit ACTIF de N'IMPORTE quelle entreprise (contrôle d'unicité A8)."""
        ...

    def grant(
        self,
        *,
        organization_id: int,
        asset_type: str,
        normalized_serial: str,
        portal_asset_id: str,
        source_asset_reference: str | None,
        granted_at: datetime,
    ) -> PortalAssetAccess:
        """Crée le droit — ou RÉACTIVE la ligne révoquée (même org/type/série).

        En cas de réactivation, le ``portal_asset_id`` HISTORIQUE est conservé
        (identifiant stable) ; celui passé en paramètre n'est utilisé qu'à la
        création. Idempotent si un droit ACTIF existe déjà pour CETTE
        organisation (aucune écriture, la ligne existante est retournée telle
        quelle).

        L'implémentation DOIT vérifier l'unicité globale (arbitrage A8 : une
        seule organisation active à la fois sur un même ``(asset_type,
        normalized_serial)``) de façon ATOMIQUE avec l'écriture (même
        transaction, verrou) — pas par un appel séparé de l'appelant, qui
        laisserait une fenêtre de concurrence. Lève
        ``app.domain.portal.errors.AssetAlreadyGrantedError`` si une AUTRE
        organisation détient déjà un droit actif sur cette clé.
        """
        ...

    def grant_from_sync(
        self,
        *,
        organization_id: int,
        asset_type: str,
        normalized_serial: str,
        portal_asset_id: str,
        source_sync_reference: str,
        granted_at: datetime,
    ) -> PortalAssetAccess | None:
        """UPSERT ADDITIF issu de la synchro miroir (rattachement automatique).

        Sémantique DIFFÉRENTE de ``grant`` (attribution manuelle) sur deux
        points VOULUS (mission « rattachement portail », §4) :

        - une ligne RÉVOQUÉE de cette entreprise n'est JAMAIS réactivée (une
          révocation manuelle est définitive du point de vue de la synchro) —
          là où ``grant`` la réactive ;
        - AUCUN contrôle d'unicité globale A8 : la synchro est purement
          additive (un produit ré-expédié à un autre client crée le droit chez
          la nouvelle entreprise SANS retirer l'ancien ; le retrait reste une
          décision manuelle, §2.3).

        Clé d'idempotence : ``(organization_id, asset_type, normalized_serial)``
        (contrainte UNIQUE de la table). Renvoie la ligne CRÉÉE, ou ``None`` si
        rien de neuf n'a été posé : droit déjà ACTIF, ligne RÉVOQUÉE laissée en
        l'état, ou création concurrente perdue (le gagnant a déjà posé la
        ligne). L'implémentation gère le conflit d'unicité de façon ATOMIQUE
        (verrou + transaction propre) : deux synchros simultanées ne créent
        jamais qu'une seule ligne.
        """
        ...

    def revoke(self, access_id: int, *, organization_id: int, at: datetime) -> bool:
        """Désactive le droit ; False si inconnu, déjà inactif, OU appartenant
        à une AUTRE organisation que ``organization_id`` (l'appartenance doit
        être vérifiée par l'implémentation, pas seulement par l'appelant)."""
        ...

    def list_for_organization(
        self, organization_id: int, *, active_only: bool
    ) -> list[PortalAssetAccess]: ...

    def count_active_for_organization(self, organization_id: int) -> int: ...


class PortalOrganizationClientRepositoryPort(Protocol):
    """Persistance des rattachements entreprise ↔ noms de fiches client.

    Table ``portal_organization_clients`` (base portail, migration 0002).
    Écrite par l'écran intranet « Accès clients » (Lot 2) ; lue par
    l'auto-grant post-synchro (``list_active_normalized``).
    """

    def list_for_organization(
        self, organization_id: int, *, active_only: bool
    ) -> list[PortalOrganizationClient]:
        """Rattachements d'une entreprise (écran intranet)."""
        ...

    def list_active_normalized(self) -> list[PortalOrganizationClient]:
        """Rattachements ACTIFS d'entreprises ACTIVES (JOIN sur le statut).

        C'est l'index de correspondance de l'auto-grant : une entreprise
        désactivée ou un rattachement désactivé n'ouvre AUCUN droit.
        """
        ...

    def add(
        self,
        *,
        organization_id: int,
        client_name: str,
        client_name_normalized: str,
    ) -> PortalOrganizationClient:
        """Rattache un nom de fiche client à une entreprise.

        Idempotent sur ``(organization_id, client_name_normalized)`` : si le
        rattachement existe déjà, il est RÉACTIVÉ (``is_active`` remis à 1) et
        son libellé d'origine rafraîchi, plutôt que de lever sur la contrainte
        UNIQUE — l'appelant (Lot 2) réajoute un nom précédemment retiré sans
        erreur.
        """
        ...

    def deactivate(self, mapping_id: int, *, organization_id: int) -> bool:
        """Désactive un rattachement ; False si inconnu, déjà inactif, ou
        appartenant à une AUTRE entreprise (appartenance vérifiée en base)."""
        ...


class PortalAuditRepositoryPort(Protocol):
    """Persistance du journal d'audit portail (append-only côté public)."""

    def record(self, event: PortalAuditEvent, *, created_at: datetime) -> None: ...

    def list_recent(
        self,
        *,
        organization_id: int | None,
        account_id: int | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        """Lecture ADMIN (intranet, Lot 5). Le compte public n'a pas ce droit SQL."""
        ...
