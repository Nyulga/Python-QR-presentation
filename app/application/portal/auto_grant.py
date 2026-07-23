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
    EVENT_ASSET_AUTO_GRANT_AMBIGUOUS,
    EVENT_ASSET_AUTO_GRANTED,
    OUTCOME_DENIED,
    OUTCOME_SUCCESS,
    generate_opaque_id,
    mask_serial,
    utc_now,
)

from .audit import PortalAuditService


@dataclass(frozen=True, slots=True)
class AutoGrantSummary:
    """Bilan d'un passage d'auto-grant : total posé + détail par entreprise.

    ``ambiguous`` (clé client normalisée → ids d'entreprises ACTIVES triés) et
    ``ambiguous_serials_skipped`` (clé client normalisée → nb de séries
    distinctes NON posées) rendent le blocage exploitable par la composition
    intranet SANS recalcul : elle émet un événement système d'alerte par client
    ambigu. Un client à exactement 1 entreprise ne figure JAMAIS ici (les deux
    dicts restent vides dans le cas nominal — bilan bit-à-bit identique à avant).
    """

    granted: int = 0
    per_organization: dict[int, int] = field(default_factory=dict)
    ambiguous: dict[str, tuple[int, ...]] = field(default_factory=dict)
    ambiguous_serials_skipped: dict[str, int] = field(default_factory=dict)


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

        Rattachement AMBIGU (décision PO P0-1) : si un nom client normalisé est
        rattaché à **≥ 2 entreprises ACTIVES**, on ne pose AUCUN droit pour ce
        client au run (aucune entreprise, aucune série) — l'arbitrage revient à
        l'admin (attribution manuelle ou détachement du rattachement en trop).
        Le blocage ne touche QUE les nouveaux auto-grants : les droits déjà
        posés (mono-entreprise à l'époque, ou attribués manuellement) restent
        intacts. Un audit ``asset_access.auto_grant_ambiguous`` est écrit UNE
        fois par client ambigu du run (pas par série), et le bilan porte le
        détail par client pour l'alerte système intranet.
        """
        mappings = self._mappings.list_active_normalized()
        if not mappings:
            return AutoGrantSummary()

        organizations_by_client: dict[str, set[int]] = {}
        for mapping in mappings:
            organizations_by_client.setdefault(
                mapping.client_name_normalized, set()
            ).add(mapping.organization_id)

        # Clés client rattachées à ≥ 2 entreprises actives → blocage total.
        ambiguous_keys = {
            key for key, ids in organizations_by_client.items() if len(ids) >= 2
        }

        granted = 0
        per_organization: dict[int, int] = {}
        already_seen: set[tuple[int, str]] = set()
        # Séries DISTINCTES sautées pour chaque client ambigu réellement publié
        # au run (un client ambigu sans produit publié n'alerte pas).
        ambiguous_serials: dict[str, set[str]] = {}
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
            if client_key in ambiguous_keys:
                # Aucun droit posé : on collecte pour l'alerte, on ne grant pas.
                ambiguous_serials.setdefault(client_key, set()).add(serial_key)
                continue
            # ``sorted`` : ordre déterministe (audit/tests) quand un client est
            # rattaché à plusieurs orthographes pour UNE seule entreprise.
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

        ambiguous: dict[str, tuple[int, ...]] = {}
        ambiguous_serials_skipped: dict[str, int] = {}
        for client_key in sorted(ambiguous_serials):
            organization_ids = tuple(sorted(organizations_by_client[client_key]))
            skipped = len(ambiguous_serials[client_key])
            ambiguous[client_key] = organization_ids
            ambiguous_serials_skipped[client_key] = skipped
            # UNE entrée d'audit par client ambigu (pas par série). Aucune série
            # en clair dans les metadata (données internes : nom client + ids
            # d'entreprises + décompte seulement).
            self._audit.record(
                EVENT_ASSET_AUTO_GRANT_AMBIGUOUS,
                OUTCOME_DENIED,
                asset_type=ASSET_TYPE_PRODUCT,
                metadata={
                    "client": client_key,
                    "organizations": list(organization_ids),
                    "serials_skipped": skipped,
                    "sync_reference": sync_reference,
                },
            )

        return AutoGrantSummary(
            granted=granted,
            per_organization=per_organization,
            ambiguous=ambiguous,
            ambiguous_serials_skipped=ambiguous_serials_skipped,
        )
