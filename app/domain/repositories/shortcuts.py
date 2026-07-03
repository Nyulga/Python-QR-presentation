"""Persistance des raccourcis personnels d'un utilisateur.

Rôle du fichier :
    Lire/écrire la préférence de raccourcis d'un utilisateur. La logique métier
    (liste blanche, validation, résolution) vit dans ``app/domain/shortcuts.py``;
    ce repository ne fait que la persistance et délègue toute validation.

Couche : infrastructure (accès SQLAlchemy).

Choix de stockage (volontairement SANS nouvelle table ni migration) :
    On réutilise la table existante ``user_dashboard_layouts`` (clé unique
    ``(user_id, page_name)``) avec un ``page_name`` dédié ``user_shortcuts:dashboard``,
    exactement comme ``PageModuleLayoutRepository`` et ``TableColumnLayoutRepository``.
    Le contenu est une liste JSON validée — jamais de HTML/URL libre (cf. domaine).

Effet de bord : écriture en base via un upsert MySQL (``ON DUPLICATE KEY UPDATE``).
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.orm import Session

from app.domain import shortcuts as registry
from app.domain.models import UserDashboardLayout


class UserShortcutRepository:
    """Préférence de raccourcis du tableau de bord, par utilisateur."""

    # Espace de nommage réservé dans ``user_dashboard_layouts.page_name``.
    PAGE_NAME = "user_shortcuts:dashboard"

    def __init__(self, db: Session) -> None:
        self.db = db

    def _raw_preference(self, user_id: int) -> Any:
        """Lit la préférence brute (liste JSON) ; ``None`` si rien d'enregistré."""

        row = self.db.scalar(
            select(UserDashboardLayout)
            .where(
                UserDashboardLayout.user_id == user_id,
                UserDashboardLayout.page_name == self.PAGE_NAME,
            )
            .limit(1)
        )
        if row is None:
            return None
        try:
            return json.loads(row.layout_json)
        except json.JSONDecodeError:
            return None

    def get_preferences(self, user_id: int, role: str) -> list[dict[str, Any]]:
        """Raccourcis résolus (visibles ET masqués) pour la page de réglage.

        Si l'utilisateur n'a aucune préférence, retourne le jeu par défaut du
        rôle. Les raccourcis devenus hors droits sont filtrés à la résolution.
        """

        raw = self._raw_preference(user_id)
        if raw is None:
            raw = registry.default_shortcuts(role)
        return registry.resolve_preferences(raw, role)

    def get_visible(self, user_id: int, role: str) -> list[dict[str, Any]]:
        """Raccourcis visibles uniquement, pour la barre du tableau de bord."""

        return registry.visible_only(self.get_preferences(user_id, role))

    def save(
        self, user_id: int, role: str, raw_preference: Any
    ) -> tuple[list[dict[str, Any]], list[str]]:
        """Valide puis enregistre la préférence (upsert). N'écrit rien si erreurs.

        Retour : (raccourcis résolus, erreurs). En cas d'erreur de validation,
        rien n'est persisté et les erreurs sont remontées à l'appelant.
        """

        cleaned, errors = registry.validate_preferences(raw_preference, role)
        if errors:
            return registry.resolve_preferences(raw_preference, role), errors
        stmt = mysql_insert(UserDashboardLayout).values(
            user_id=user_id,
            page_name=self.PAGE_NAME,
            layout_json=json.dumps(cleaned, ensure_ascii=False),
            updated_at=func.now(),
        )
        stmt = stmt.on_duplicate_key_update(
            layout_json=stmt.inserted.layout_json,
            updated_at=func.now(),
        )
        self.db.execute(stmt)
        return registry.resolve_preferences(cleaned, role), []

    def reset(self, user_id: int) -> None:
        """Supprime la préférence : l'utilisateur retrouve le jeu par défaut."""

        self.db.execute(
            delete(UserDashboardLayout).where(
                UserDashboardLayout.user_id == user_id,
                UserDashboardLayout.page_name == self.PAGE_NAME,
            )
        )


class UserQuickViewRepository:
    """Boutons de « Vue rapide » masqués par l'utilisateur (dashboard).

    Réutilise la table ``user_dashboard_layouts`` (page_name dédié). On ne stocke
    que la liste des CLÉS MASQUÉES : par défaut tous les boutons sont visibles.
    """

    PAGE_NAME = "quick_view:dashboard"

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_hidden(self, user_id: int) -> set[str]:
        """Clés des boutons masqués pour cet utilisateur (vide = tout visible)."""

        row = self.db.scalar(
            select(UserDashboardLayout)
            .where(
                UserDashboardLayout.user_id == user_id,
                UserDashboardLayout.page_name == self.PAGE_NAME,
            )
            .limit(1)
        )
        if row is None:
            return set()
        try:
            data = json.loads(row.layout_json)
        except json.JSONDecodeError:
            return set()
        if isinstance(data, dict):
            data = data.get("hidden", [])
        if not isinstance(data, list):
            return set()
        return {str(key) for key in data}

    def save_hidden(self, user_id: int, hidden_keys: list[str]) -> None:
        """Enregistre (upsert) la liste des boutons masqués."""

        cleaned = sorted({str(k).strip()[:60] for k in hidden_keys if str(k).strip()})
        stmt = mysql_insert(UserDashboardLayout).values(
            user_id=user_id,
            page_name=self.PAGE_NAME,
            layout_json=json.dumps({"hidden": cleaned}, ensure_ascii=False),
            updated_at=func.now(),
        )
        stmt = stmt.on_duplicate_key_update(
            layout_json=stmt.inserted.layout_json,
            updated_at=func.now(),
        )
        self.db.execute(stmt)
