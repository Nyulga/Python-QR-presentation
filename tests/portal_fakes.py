"""Doubles en mémoire du portail client — PARTAGÉS entre modules de test.

Pas un fichier de tests (pas de ``test_*``) : fournit les fakes aux tests de
services (``test_portal_services``) et aux tests HTTP (``test_portal_web_*``).

Règle d'or : chaque fake reflète EXACTEMENT la sémantique du repository SQL
correspondant (``app/domain/portal_repositories/portal_*.py``) — notamment
``set_password`` qui incrémente ``session_version`` (invalidation globale des
sessions) et la dénormalisation du statut d'entreprise dans les lectures de
comptes. Les tests d'intégration MariaDB (``test_portal_repositories``)
prouvent ces sémantiques côté SQL ; les fakes les imitent.
"""

from __future__ import annotations

from app.domain.portal.errors import AssetAlreadyGrantedError, UsernameAlreadyExistsError

from datetime import datetime, timedelta

from app.domain.portal.entities import (
    PortalAccount,
    PortalAssetAccess,
    PortalAuditEvent,
    PortalOrganization,
    PortalOrganizationClient,
    PortalSession,
)


class MutableClock:
    """Horloge contrôlée par les tests (UTC naïf, comme ``rules.utc_now``)."""

    def __init__(self, start: datetime) -> None:
        self.value = start

    def now(self) -> datetime:
        return self.value

    def advance(self, **kwargs: float) -> None:
        self.value = self.value + timedelta(**kwargs)


def fake_hash(password: str) -> str:
    """Hachage factice INSTANTANÉ (Argon2 réel = trop lent pour l'unitaire)."""

    return f"h:{password}"


class FakeOrganizationRepository:
    def __init__(self) -> None:
        self.rows: dict[int, dict] = {}
        self._seq = 0

    def _entity(self, row: dict) -> PortalOrganization:
        return PortalOrganization(**row)

    def create(self, *, public_key, display_name, created_by_user_id):
        self._seq += 1
        row = {
            "id": self._seq,
            "public_key": public_key,
            "display_name": display_name,
            "status": "active",
            "created_by_user_id": created_by_user_id,
            "created_at": None,
            "updated_at": None,
        }
        self.rows[self._seq] = row
        return self._entity(row)

    def get_by_id(self, organization_id):
        row = self.rows.get(organization_id)
        return self._entity(row) if row else None

    def get_by_public_key(self, public_key):
        for row in self.rows.values():
            if row["public_key"] == public_key:
                return self._entity(row)
        return None

    def set_status(self, organization_id, status):
        if organization_id not in self.rows:
            return False
        self.rows[organization_id]["status"] = status
        return True

    def list_all(self):
        return [self._entity(row) for row in self.rows.values()]


class FakeAccountRepository:
    """Comptes en mémoire — reflète le JOIN ``organization_status`` du SQL."""

    def __init__(self, organizations: FakeOrganizationRepository) -> None:
        self._organizations = organizations
        self.rows: dict[int, dict] = {}
        self._seq = 0

    def _entity(self, row: dict) -> PortalAccount:
        org = self._organizations.rows.get(row["organization_id"])
        return PortalAccount(
            id=row["id"],
            organization_id=row["organization_id"],
            username_normalized=row["username_normalized"],
            password_hash=row["password_hash"],
            status=row["status"],
            force_password_change=row["force_password_change"],
            failed_login_count=row["failed_login_count"],
            locked_until=row["locked_until"],
            password_changed_at=row["password_changed_at"],
            session_version=row["session_version"],
            last_login_at=row["last_login_at"],
            organization_status=org["status"] if org else "disabled",
        )

    def create(self, *, organization_id, username_normalized, password_hash, force_password_change):
        # Miroir de la contrainte UNIQUE réelle (filet ultime, cf. correctif
        # Lot 6) : une création concurrente du même identifiant doit lever la
        # même erreur ici que côté SQL, pas silencieusement écraser la ligne.
        if any(r["username_normalized"] == username_normalized for r in self.rows.values()):
            raise UsernameAlreadyExistsError(f"Identifiant déjà utilisé : {username_normalized}")
        self._seq += 1
        row = {
            "id": self._seq,
            "organization_id": organization_id,
            "username_normalized": username_normalized,
            "password_hash": password_hash,
            "status": "active",
            "force_password_change": force_password_change,
            "failed_login_count": 0,
            "locked_until": None,
            "password_changed_at": None,
            "session_version": 1,
            "last_login_at": None,
        }
        self.rows[self._seq] = row
        return self._entity(row)

    def get_by_id(self, account_id):
        row = self.rows.get(account_id)
        return self._entity(row) if row else None

    def get_by_username(self, username_normalized):
        for row in self.rows.values():
            if row["username_normalized"] == username_normalized:
                return self._entity(row)
        return None

    def record_login_failure(self, account_id, *, lock_until):
        row = self.rows[account_id]
        row["failed_login_count"] += 1
        if lock_until is not None:  # CASE du SQL : None laisse le verrou en place
            row["locked_until"] = lock_until

    def record_login_success(self, account_id, *, at):
        row = self.rows[account_id]
        row["failed_login_count"] = 0
        row["locked_until"] = None
        row["last_login_at"] = at

    def set_password(self, account_id, *, password_hash, force_password_change, changed_at):
        row = self.rows[account_id]
        row["password_hash"] = password_hash
        row["force_password_change"] = force_password_change
        row["password_changed_at"] = changed_at
        row["session_version"] += 1  # invalidation globale — même UPDATE en SQL
        row["failed_login_count"] = 0
        row["locked_until"] = None

    def set_status(self, account_id, status, *, bump_session_version):
        row = self.rows.get(account_id)
        if row is None:
            return False
        row["status"] = status
        if bump_session_version:
            row["session_version"] += 1
        return True

    def list_for_organization(self, organization_id):
        return [
            self._entity(row)
            for row in self.rows.values()
            if row["organization_id"] == organization_id
        ]


class FakeSessionRepository:
    def __init__(self) -> None:
        self.rows: dict[int, dict] = {}
        self._seq = 0

    def _entity(self, row: dict) -> PortalSession:
        return PortalSession(**row)

    def create(self, *, account_id, token_hash, session_version, created_at, expires_at,
               user_agent_hash, ip_hash):
        self._seq += 1
        row = {
            "id": self._seq,
            "account_id": account_id,
            "token_hash": token_hash,
            "session_version": session_version,
            "created_at": created_at,
            "last_seen_at": created_at,
            "expires_at": expires_at,
            "revoked_at": None,
            "user_agent_hash": user_agent_hash,
            "ip_hash": ip_hash,
        }
        self.rows[self._seq] = row
        return self._entity(row)

    def get_by_token_hash(self, token_hash):
        for row in self.rows.values():
            if row["token_hash"] == token_hash:
                return self._entity(row)
        return None

    def touch(self, session_id, *, last_seen_at):
        self.rows[session_id]["last_seen_at"] = last_seen_at

    def revoke(self, session_id, *, at):
        row = self.rows[session_id]
        if row["revoked_at"] is None:
            row["revoked_at"] = at

    def revoke_all_for_account(self, account_id, *, at):
        count = 0
        for row in self.rows.values():
            if row["account_id"] == account_id and row["revoked_at"] is None:
                row["revoked_at"] = at
                count += 1
        return count

    def delete_expired(self, *, now):
        doomed = [
            sid
            for sid, row in self.rows.items()
            if row["expires_at"] < now or row["revoked_at"] is not None
        ]
        for sid in doomed:
            del self.rows[sid]
        return len(doomed)


class FakeAssetAccessRepository:
    def __init__(self) -> None:
        self.rows: dict[int, dict] = {}
        self._seq = 0

    def _entity(self, row: dict) -> PortalAssetAccess:
        return PortalAssetAccess(**row)

    def get_by_portal_asset_id(self, portal_asset_id):
        for row in self.rows.values():
            if row["portal_asset_id"] == portal_asset_id:
                return self._entity(row)
        return None

    def find_active_for_org_by_serial(self, organization_id, normalized_serial):
        candidates = sorted(
            (
                row
                for row in self.rows.values()
                if row["organization_id"] == organization_id
                and row["normalized_serial"] == normalized_serial
                and row["is_active"]
            ),
            key=lambda row: row["asset_type"],
        )
        return self._entity(candidates[0]) if candidates else None

    def find_any_active_by_serial(self, asset_type, normalized_serial):
        for row in self.rows.values():
            if (
                row["asset_type"] == asset_type
                and row["normalized_serial"] == normalized_serial
                and row["is_active"]
            ):
                return self._entity(row)
        return None

    def grant(self, *, organization_id, asset_type, normalized_serial, portal_asset_id,
              source_asset_reference, granted_at):
        # Miroir du verrou FOR UPDATE réel (correctif Lot 6) : un droit ACTIF
        # détenu par une AUTRE organisation sur cette clé bloque l'écriture —
        # même sans concurrence réelle possible dans un fake synchrone, cela
        # garantit que les tests de services exercent la MÊME règle qu'en SQL.
        conflict = next(
            (
                r
                for r in self.rows.values()
                if r["asset_type"] == asset_type
                and r["normalized_serial"] == normalized_serial
                and r["is_active"]
                and r["organization_id"] != organization_id
            ),
            None,
        )
        if conflict is not None:
            raise AssetAlreadyGrantedError(
                f"Série {normalized_serial} déjà attribuée activement à "
                f"l'entreprise id={conflict['organization_id']}."
            )
        for row in self.rows.values():
            if (
                row["organization_id"] == organization_id
                and row["asset_type"] == asset_type
                and row["normalized_serial"] == normalized_serial
            ):
                if row["is_active"]:
                    return self._entity(row)  # idempotent : aucune écriture
                # Réactivation : le portal_asset_id HISTORIQUE est conservé.
                row.update(
                    is_active=True,
                    revoked_at=None,
                    granted_at=granted_at,
                    source_asset_reference=source_asset_reference,
                )
                return self._entity(row)
        self._seq += 1
        row = {
            "id": self._seq,
            "portal_asset_id": portal_asset_id,
            "organization_id": organization_id,
            "asset_type": asset_type,
            "normalized_serial": normalized_serial,
            "is_active": True,
            "source_asset_reference": source_asset_reference,
            "granted_at": granted_at,
            "revoked_at": None,
            "source_sync_reference": None,
        }
        self.rows[self._seq] = row
        return self._entity(row)

    def grant_from_sync(self, *, organization_id, asset_type, normalized_serial,
                        portal_asset_id, source_sync_reference, granted_at):
        # Miroir de la sémantique SQL (mission « rattachement ») : additif pur,
        # ne réactive JAMAIS un révoqué, aucun contrôle d'unicité globale. Toute
        # ligne préexistante de cette entreprise (active OU révoquée) → None
        # (rien de neuf) ; sinon insertion. La preuve concurrence vit côté SQL.
        for row in self.rows.values():
            if (
                row["organization_id"] == organization_id
                and row["asset_type"] == asset_type
                and row["normalized_serial"] == normalized_serial
            ):
                return None
        self._seq += 1
        row = {
            "id": self._seq,
            "portal_asset_id": portal_asset_id,
            "organization_id": organization_id,
            "asset_type": asset_type,
            "normalized_serial": normalized_serial,
            "is_active": True,
            "source_asset_reference": None,
            "granted_at": granted_at,
            "revoked_at": None,
            "source_sync_reference": source_sync_reference,
        }
        self.rows[self._seq] = row
        return self._entity(row)

    def revoke(self, access_id, *, organization_id, at):
        row = self.rows.get(access_id)
        if row is None or not row["is_active"] or row["organization_id"] != organization_id:
            return False
        row["is_active"] = False
        row["revoked_at"] = at
        return True

    def list_for_organization(self, organization_id, *, active_only):
        return [
            self._entity(row)
            for row in self.rows.values()
            if row["organization_id"] == organization_id
            and (not active_only or row["is_active"])
        ]

    def count_active_for_organization(self, organization_id):
        return len(self.list_for_organization(organization_id, active_only=True))


class FakeOrganizationClientRepository:
    """Rattachements en mémoire — reflète le JOIN de statut d'entreprise du SQL.

    ``list_active_normalized`` filtre sur le statut d'entreprise via le dépôt
    d'organisations fourni (comme le JOIN ``portal_organizations`` réel) : une
    entreprise désactivée n'ouvre aucun droit.
    """

    def __init__(self, organizations: FakeOrganizationRepository | None = None) -> None:
        self._organizations = organizations
        self.rows: dict[int, dict] = {}
        self._seq = 0

    def _entity(self, row: dict) -> PortalOrganizationClient:
        return PortalOrganizationClient(**row)

    def list_for_organization(self, organization_id, *, active_only):
        return [
            self._entity(row)
            for row in self.rows.values()
            if row["organization_id"] == organization_id
            and (not active_only or row["is_active"])
        ]

    def list_active_normalized(self):
        result = []
        for row in self.rows.values():
            if not row["is_active"]:
                continue
            if self._organizations is not None:
                org = self._organizations.rows.get(row["organization_id"])
                if org is None or org["status"] != "active":
                    continue
            result.append(self._entity(row))
        return result

    def add(self, *, organization_id, client_name, client_name_normalized):
        for row in self.rows.values():
            if (
                row["organization_id"] == organization_id
                and row["client_name_normalized"] == client_name_normalized
            ):
                row["is_active"] = True  # réactivation idempotente (ON DUPLICATE KEY)
                row["client_name"] = client_name
                return self._entity(row)
        self._seq += 1
        row = {
            "id": self._seq,
            "organization_id": organization_id,
            "client_name": client_name,
            "client_name_normalized": client_name_normalized,
            "is_active": True,
            "created_at": None,
            "updated_at": None,
        }
        self.rows[self._seq] = row
        return self._entity(row)

    def deactivate(self, mapping_id, *, organization_id):
        row = self.rows.get(mapping_id)
        if row is None or not row["is_active"] or row["organization_id"] != organization_id:
            return False
        row["is_active"] = False
        return True


class FakeAuditRepository:
    def __init__(self) -> None:
        self.events: list[PortalAuditEvent] = []

    def record(self, event, *, created_at):
        self.events.append(event)

    def list_recent(self, *, organization_id, account_id, limit):
        return []


class ExplodingAuditRepository(FakeAuditRepository):
    """Simule un journal d'audit en panne (contrat best-effort)."""

    def record(self, event, *, created_at):
        raise RuntimeError("audit KO")
