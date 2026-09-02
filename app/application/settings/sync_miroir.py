"""Cas d'usage : synchronisation SQL miroir (écran Sync SQL, purement technique).

Couche : application. Module métier : réglages — infrastructure miroir.
Lot P5 (§14) : **Sync SQL ne décide rien, il transporte.** Ce cas d'usage
n'écrit plus que l'infrastructure (activation de la synchronisation périodique)
et déclenche éventuellement une synchronisation immédiate. Les choix de
publication vivent ailleurs : par référence (carte Référence, lots P1-P3), sur
l'écran Réglages SAV (``reglages_sav.py``) et sur l'écran Réglages Logistique
(``reglages_logistique.py``).

Effets de bord : écritures BD (réglages, journal), éventuelle exécution de la
synchronisation miroir ; commit.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.application.settings.portal_auto_grant import apply_auto_grant_after_mirror_sync
from app.core.config import get_settings
from app.domain.mirror_sync import MirrorSyncService
from app.domain.repositories import AppSettingRepository, ProductLogger


def enregistrer_sync_miroir(db: Session, form, user) -> str:  # type: ignore[no-untyped-def]
    """Enregistre l'activation de la synchro miroir, la lance si demandé
    (``run_now``), journalise, commit. Retour : message à afficher.

    Le bloc SAV du même JSON (``rma_public_enabled``/``rma_public_fields``)
    n'est PAS touché : ``set_mirror_sync_settings`` le préserve quand les
    paramètres restent à ``None`` (il se règle sur l'écran Réglages SAV).
    """
    settings = get_settings()
    enabled = str(form.get("enabled", "")).strip() == "1"
    settings_repo = AppSettingRepository(db)
    service = MirrorSyncService(db, settings)
    datasets = ["public_product_sheet"]
    settings_repo.set_mirror_sync_settings(enabled, datasets, user)
    message = "Configuration de synchronisation enregistree."
    if str(form.get("run_now", "")).strip() == "1":
        result = service.run(datasets)
        settings_repo.set_mirror_sync_result(
            str(result["status"]),
            str(result["message"]),
            result.get("counts") if isinstance(result.get("counts"), dict) else {},
            user,
        )
        # Rattachement portail (mission « rattachement ») : pose les droits
        # d'accès portail manquants après une synchro RÉUSSIE. Best-effort —
        # ne modifie ni le message ni le flux de synchro.
        apply_auto_grant_after_mirror_sync(result)
        message = str(result["message"])
    ProductLogger(db).log(
        user,
        "*",
        "mirror_sync_settings_updated",
        None,
        {"enabled": enabled, "datasets": datasets},
    )
    db.commit()
    return message
