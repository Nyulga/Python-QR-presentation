"""Câblage intranet de l'auto-grant portail post-synchro miroir (mission Lot 1).

Placé ICI, hors du paquet ``app/application/portal`` (garde-fou d'architecture
``tests/test_portal_architecture.py``) : c'est le point où le service PUR
rencontre les implémentations SQL, le moteur de la base portail et le
normaliseur de noms client partagé (``ClientRepository.normalize`` — source
UNIQUE, cf. registre intranet), exactement comme ``app/portal_web/composition.py``
côté public.

Branché aux DEUX déclencheurs de synchro miroir existants (aucune modification
de la logique de publication du miroir) : la boucle de fond
(``app/main.py``) et le bouton « synchroniser maintenant » des réglages
(``app/application/settings/fiche_publique.py``). No-op silencieux si le portail
n'est pas configuré, si la synchro a échoué, ou s'il n'y a aucun rattachement
actif — coût nul dans le cas courant.
"""

from __future__ import annotations

import logging
from typing import Any

from app.application.portal.audit import PortalAuditService
from app.application.portal.auto_grant import PortalAutoGrantService
from app.core.logging import record_system_event
from app.core.security import normalize_serial
from app.domain.portal.rules import utc_now
from app.domain.portal_db import portal_engine
from app.domain.portal_repositories.portal_asset_access import SqlPortalAssetAccessRepository
from app.domain.portal_repositories.portal_audit import SqlPortalAuditRepository
from app.domain.portal_repositories.portal_organization_clients import (
    SqlPortalOrganizationClientRepository,
)
from app.domain.repositories.client import ClientRepository

logger = logging.getLogger(__name__)


def apply_auto_grant_after_mirror_sync(result: dict[str, Any]) -> int:
    """Pose les droits portail manquants après une synchro miroir RÉUSSIE.

    ``result`` = dict renvoyé par ``MirrorSyncService.run`` (porte
    ``published_products`` = ``[{"serial", "client"}, ...]``, les valeurs
    RÉELLES du produit). Renvoie le nombre de droits posés (0 si no-op).

    Best-effort STRICT : toute erreur est avalée et tracée — l'auto-grant ne
    doit JAMAIS faire échouer ni ralentir la synchro miroir (une panne de la
    base portail ne remonte pas dans le flux intranet). Ne pose des droits que
    si la synchro a réussi (``status == 'ok'``) : un échec de synchro = aucun
    grant.
    """
    if result.get("status") != "ok":
        return 0
    published = result.get("published_products") or []
    if not published:
        return 0
    engine = portal_engine()
    if engine is None:
        return 0  # portail non configuré → fonctionnalité désactivée
    try:
        pairs = [
            (str(item.get("client") or ""), str(item.get("serial") or ""))
            for item in published
        ]
        service = PortalAutoGrantService(
            SqlPortalOrganizationClientRepository(engine),
            SqlPortalAssetAccessRepository(engine),
            PortalAuditService(SqlPortalAuditRepository(engine)),
            normalize_client=ClientRepository.normalize,
            normalize_serial=normalize_serial,
        )
        sync_reference = f"mirror-sync {utc_now().isoformat(timespec='seconds')}"
        summary = service.grant_for_published(pairs, sync_reference=sync_reference)
    except Exception:  # noqa: BLE001 — best-effort : jamais bloquant pour la synchro
        logger.warning(
            "Auto-grant portail post-synchro indisponible : passage ignoré.",
            exc_info=True,
        )
        return 0
    if summary.granted:
        # Observabilité intranet (journal des bugs, catégorie de fond « system »
        # — ne touche pas le groupe d'échec « mirror »). Best-effort lui aussi.
        record_system_event(
            "system",
            f"Rattachement portail : {summary.granted} droit(s) d'accès posé(s) "
            f"automatiquement après synchro miroir.",
            severity="info",
            metadata={
                "granted": summary.granted,
                "organizations": summary.per_organization,
                "sync_reference": sync_reference,
            },
        )
    if summary.ambiguous:
        # Alerte admin (décision PO P0-1) : un rattachement ambigu a BLOQUÉ des
        # auto-grants — décision explicite requise. UNE alerte par client
        # ambigu (``dedup_key`` = clé client → 1 groupe de bug par client,
        # occurrences incrémentées à chaque synchro tant que non résolu), au
        # niveau ``warning``, catégorie dédiée ``portal``. Best-effort.
        for client_key in sorted(summary.ambiguous):
            organization_ids = summary.ambiguous[client_key]
            serials_skipped = summary.ambiguous_serials_skipped.get(client_key, 0)
            record_system_event(
                "portal",
                f"Rattachement portail ambigu : le nom client « {client_key} » "
                f"est rattaché à {len(organization_ids)} entreprises actives — "
                f"{serials_skipped} série(s) NON posée(s), aucun droit d'accès "
                f"attribué. Décision admin requise : attribuer manuellement via "
                f"le portail admin, ou détacher le rattachement en trop.",
                severity="warning",
                metadata={
                    "client": client_key,
                    "organizations": list(organization_ids),
                    "serials_skipped": serials_skipped,
                    "sync_reference": sync_reference,
                },
                dedup_key=client_key,
            )
    return summary.granted
