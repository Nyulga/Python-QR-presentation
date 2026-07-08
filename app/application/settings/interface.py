"""Cas d'usage : réglages d'interface (message d'accueil, textes personnalisés).

Couche : application. Module métier : réglages. Portent la transaction.
Effets de bord : écritures BD (réglages, journal) + commit.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.domain.repositories import AppSettingRepository, ProductLogger


def enregistrer_message_accueil(db: Session, form, user) -> None:  # type: ignore[no-untyped-def]
    """Enregistre le message d'accueil de la page admin puis commit."""
    message = str(form.get("home_welcome_message", "")).strip()
    AppSettingRepository(db).set(AppSettingRepository.HOME_WELCOME_MESSAGE, message, user)
    db.commit()


def enregistrer_textes_interface(db: Session, form, user) -> None:  # type: ignore[no-untyped-def]
    """Enregistre les libellés personnalisables de l'interface (ui_texts) puis commit."""
    values = {
        key: str(form.get(f"ui_text_{key}", "")).strip()
        for key in AppSettingRepository.default_ui_texts()
    }
    settings_repo = AppSettingRepository(db)
    settings_repo.set_ui_texts(values, user)
    ProductLogger(db).log(user, "*", "ui_texts_updated", None, {"keys": len(values)})
    db.commit()
