"""Auto-grant portail : pose des droits d'accès depuis la synchro miroir.

Couche : application (SRP spec §14 — ``PortalAutoGrantService``). Cas d'usage de
la mission « rattachement automatique portail ↔ fiches client ».

Règle métier (fiche §4, additive only) : pour chaque produit publié au miroir
dont le nom de client correspond à un rattachement ACTIF d'une entreprise
ACTIVE, on pose le droit d'accès portail manquant. Jamais de retrait, jamais de
réactivation d'un droit révoqué — la révocation reste une décision manuelle.

Dépendances : UNIQUEMENT les ports du domaine + primitives injectées. Le
normaliseur de NOMS CLIENT est INJECTÉ (jamais importé ici) : il vit dans le
registre intranet (``ClientRepository.normalize``) — hors du périmètre pur du
paquet portail (garde-fou ``tests/test_portal_architecture.py``) —, la
composition intranet le fournit (``app/application/settings/portal_auto_grant.py``).
Le normaliseur de SÉRIE reste ``app.core.security.normalize_serial`` (primitive
partagée du projet, comme dans ``asset_access``), pour poser exactement la même
clé que les attributions manuelles.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime

from app.core.security import normalize_serial as default_normalize_serial
from app.domain.portal.ports import (
    PortalAssetAccessRepositoryPort,
    PortalOrganizationClientRepositoryPort,
)
from app.domain.portal.rules import (
    ASSET_TYPE_PRODUCT,
    EVENT_ASSET_AUTO_GRANTED,
    OUTCOME_SUCCESS,
    generate_opaque_id,
    mask_serial,
    utc_now,
)

from .audit import PortalAuditService


@dataclass(frozen=True, slots=True)
class AutoGrantSummary:
    """Bilan d'un passage d'auto-grant : total posé + détail par entreprise."""

    granted: int = 0
    per_organization: dict[int, int] = field(default_factory=dict)


class PortalAutoGrantService:
    """Pose les droits portail manquants à partir des produits publiés au miroir."""

    def __init__(
        self,
        mappings: PortalOrganizationClientRepositoryPort,
        access: PortalAssetAccessRepositoryPort,
        audit: PortalAuditService,
        *,
        normalize_client: Callable[[str], str],
        normalize_serial: Callable[[object], str] = default_normalize_serial,
        clock: Callable[[], datetime] = utc_now,
        generate_id: Callable[[], str] = generate_opaque_id,
    ) -> None:
        self._mappings = mappings
        self._access = access
        self._audit = audit
        self._normalize_client = normalize_client
        self._normalize_serial = normalize_serial
        self._clock = clock
        self._generate_id = generate_id

    def grant_for_published(
        self,
        published: Iterable[tuple[str, str]],
        *,
        sync_reference: str,
    ) -> AutoGrantSummary:
        """Pose les droits manquants pour les produits publiés au miroir.

        ``published`` = itérable de ``(nom_client, série)`` bruts du run de
        synchro (la série et le client réels du produit, pas la valeur masquée
        d'affichage). ``sync_reference`` trace le run dans
        ``portal_asset_access.source_sync_reference`` et l'audit.

        Coût nul si aucun rattachement actif (no-op silencieux). Idempotent :
        un second passage ne pose rien de neuf (droits déjà actifs). Chaque
        droit RÉELLEMENT posé est audité (``asset_access.auto_granted``, série
        masquée) ; le décompte global est renvoyé pour l'événement système
        intranet, émis par la composition.
        """
        mappings = self._mappings.list_active_normalized()
        if not mappings:
            return AutoGrantSummary()

        organizations_by_client: dict[str, set[int]] = {}
        for mapping in mappings:
            organizations_by_client.setdefault(
                mapping.client_name_normalized, set()
            ).add(mapping.organization_id)

        granted = 0
        per_organization: dict[int, int] = {}
        already_seen: set[tuple[int, str]] = set()
        for raw_client, raw_serial in published:
            client_key = self._normalize_client(raw_client)
            if not client_key:
                continue
            organization_ids = organizations_by_client.get(client_key)
            if not organization_ids:
                continue
            serial_key = self._normalize_serial(raw_serial)
            if not serial_key:
                continue
            # ``sorted`` : ordre déterministe (audit/tests) quand un client est
            # rattaché à plusieurs entreprises.
            for organization_id in sorted(organization_ids):
                dedup_key = (organization_id, serial_key)
                if dedup_key in already_seen:
                    continue
                already_seen.add(dedup_key)
                row = self._access.grant_from_sync(
                    organization_id=organization_id,
                    asset_type=ASSET_TYPE_PRODUCT,
                    normalized_serial=serial_key,
                    portal_asset_id=self._generate_id(),
                    source_sync_reference=sync_reference,
                    granted_at=self._clock(),
                )
                if row is None:
                    continue  # déjà actif, révoqué (non réactivé) ou race perdue
                granted += 1
                per_organization[organization_id] = (
                    per_organization.get(organization_id, 0) + 1
                )
                self._audit.record(
                    EVENT_ASSET_AUTO_GRANTED,
                    OUTCOME_SUCCESS,
                    organization_id=organization_id,
                    asset_type=ASSET_TYPE_PRODUCT,
                    portal_asset_id=row.portal_asset_id,
                    metadata={
                        "serial_masked": mask_serial(serial_key),
                        "sync_reference": sync_reference,
                    },
                )
        return AutoGrantSummary(granted=granted, per_organization=per_organization)
