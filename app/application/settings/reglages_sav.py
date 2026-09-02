"""Cas d'usage : réglages SAV (écran Réglages SAV, lot P5).

Couche : application. Module métier : réglages — SAV.
Reçoit les deux interrupteurs déménagés depuis l'écran Sync SQL (§14) :

- ``rma_public_enabled`` + ``rma_public_fields`` : la COPIE des dossiers SAV
  vers le miroir public (consultation client par QR, lot S5) ;
- ``public_sav_enabled`` : l'accès ANONYME au formulaire d'entrée ``/sav``
  (R-2, lot G) — interrupteur DISTINCT du précédent, les confondre est
  l'erreur classique.

Effets de bord : écritures BD (réglages, journal) ; commit. Ne déclenche
JAMAIS de synchronisation (bouton sur l'écran Sync SQL uniquement).
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.domain.repositories import AppSettingRepository, ProductLogger


def enregistrer_reglages_sav(db: Session, form, user) -> str:  # type: ignore[no-untyped-def]
    """Enregistre les réglages SAV, journalise, commit. Retour : message à afficher.

    Convention des cases (héritée de l'écran d'origine) : absente du POST =
    décochée — la case rendue porte la valeur EFFECTIVE, donc enregistrer la
    page sans y toucher conserve le comportement en cours. Les champs SAV
    cochés sont re-filtrés par la LISTE BLANCHE EN DUR côté repository
    (``clean_rma_public_fields``) : ce qui arrive du formulaire n'est pas plus
    digne de confiance que ce qui traîne en base.
    """
    settings_repo = AppSettingRepository(db)
    rma_public_enabled = str(form.get("rma_public_enabled", "")).strip() == "1"
    rma_public_fields = [str(value) for value in form.getlist("rma_public_fields[]")]
    public_sav_enabled = str(form.get("public_sav_enabled", "")).strip() == "1"
    # L'infrastructure de synchro (activation, jeux de données, états) ne se
    # règle PAS ici : on la relit pour la repasser telle quelle au setter.
    current = settings_repo.mirror_sync_settings()
    saved_sync = settings_repo.set_mirror_sync_settings(
        current["enabled"],
        current["datasets"],
        user,
        rma_public_enabled=rma_public_enabled,
        rma_public_fields=rma_public_fields,
    )
    # À partir de cette écriture, la base PRIME sur ``APSYS_PUBLIC_SAV_ENABLED``
    # pour cette surface (règle documentée dans ``public_sav_enabled``).
    settings_repo.set_public_sav_enabled(public_sav_enabled, user)
    ProductLogger(db).log(
        user,
        "*",
        "sav_settings_updated",
        None,
        {
            "rma_public_enabled": rma_public_enabled,
            # Journalise les champs RETENUS (après liste blanche), pas la saisie
            # brute : c'est ce qui sortira réellement au miroir.
            "rma_public_fields": saved_sync["rma_public_fields"],
            "public_sav_enabled": public_sav_enabled,
        },
    )
    db.commit()
    return "Réglages SAV enregistrés."
