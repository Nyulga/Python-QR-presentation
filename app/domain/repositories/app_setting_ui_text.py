"""Libelles d'interface : cascade defaut/global/role/utilisateur, cache et surcouches."""

from __future__ import annotations

import json
from threading import RLock
from time import monotonic
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.mysql import insert as mysql_insert

from app.domain import ui_texts as ui_texts_resolver
from app.domain.ui_text_defaults import UI_TEXT_GROUPS
from app.domain.models import (
    User,
    UserDashboardLayout,
)


class AppUiTextMixin:
    """Libelles d'interface : cascade defaut/global/role/utilisateur, cache et surcouches."""

    UI_TEXTS = "ui_texts"

    HIDDEN_UI_TEXTS = "ui_hidden_texts"

    UI_TEXT_CACHE_TTL_SECONDS = 5.0

    _ui_texts_cache: dict[str, str] | None = None

    _ui_texts_cache_until = 0.0

    _ui_texts_lock = RLock()

    # Surcouches de libellés (hiérarchie défaut < global < rôle < utilisateur) :
    # le rôle vit dans app_settings (clé préfixée), l'utilisateur dans la table
    # partagee user_dashboard_layouts (aucune migration). Le cache résolu est
    # indexé par (rôle, user_id) et purgé à toute écriture de libellé.
    UI_TEXTS_ROLE_PREFIX = "ui_texts_role:"

    USER_UI_TEXTS_PAGE = "user_ui_texts:labels"

    _resolved_ui_texts_cache: dict[tuple[str, int], tuple[dict[str, str], float]] = {}

    _RESOLVED_CACHE_MAX = 512

    DEFAULT_UI_TEXT_GROUPS = UI_TEXT_GROUPS

    MAX_UI_TEXT_LENGTH = 180

    @classmethod
    def default_ui_texts(cls) -> dict[str, str]:
        values: dict[str, str] = {}
        for _group, items in cls.DEFAULT_UI_TEXT_GROUPS:
            for key, default in items:
                values[key] = default
        return values

    @classmethod
    def ui_text_groups(cls, values: dict[str, str] | None = None) -> list[dict[str, Any]]:
        text_values = values or cls.default_ui_texts()
        return [
            {
                "name": group_name,
                "items": [
                    {
                        "key": key,
                        "default": default,
                        "value": text_values.get(key, default),
                    }
                    for key, default in items
                ],
            }
            for group_name, items in cls.DEFAULT_UI_TEXT_GROUPS
        ]

    def ui_texts(self) -> dict[str, str]:
        now = monotonic()
        with self._ui_texts_lock:
            if self._ui_texts_cache is not None and now < self._ui_texts_cache_until:
                return dict(self._ui_texts_cache)
        texts = self._ui_texts_uncached()
        with self._ui_texts_lock:
            self.__class__._ui_texts_cache = dict(texts)
            self.__class__._ui_texts_cache_until = now + self.UI_TEXT_CACHE_TTL_SECONDS
        return texts

    @classmethod
    def invalidate_ui_texts_cache(cls) -> None:
        # Purge la base globale ET le cache de cascade (rôle/utilisateur) : une
        # écriture de libellé, à n'importe quel niveau, doit redevenir visible.
        with cls._ui_texts_lock:
            cls._ui_texts_cache = None
            cls._ui_texts_cache_until = 0.0
            cls._resolved_ui_texts_cache = {}

    def _ui_texts_uncached(self) -> dict[str, str]:
        texts = self.default_ui_texts()
        raw = self.get(self.UI_TEXTS, "")
        if raw:
            try:
                stored = json.loads(raw)
            except json.JSONDecodeError:
                stored = {}
            if isinstance(stored, dict):
                for key, value in stored.items():
                    clean_key = str(key).strip()[:120]
                    clean_value = str(value or "").strip()[: self.MAX_UI_TEXT_LENGTH]
                    if clean_key and clean_value:
                        texts[clean_key] = clean_value
        return texts

    def set_ui_texts(self, values: dict[str, str], user: User) -> None:
        defaults = self.default_ui_texts()
        clean: dict[str, str] = {}
        for key, default in defaults.items():
            value = str(values.get(key, "")).strip()[: self.MAX_UI_TEXT_LENGTH]
            clean[key] = value or default
        self.set(self.UI_TEXTS, json.dumps(clean, ensure_ascii=False), user)
        self.invalidate_ui_texts_cache()

    def set_ui_text(self, key: str, value: str, user: User) -> tuple[bool, str]:
        defaults = self.default_ui_texts()
        clean_key = str(key or "").strip()
        if clean_key not in defaults:
            return False, ""
        clean_value = str(value or "").strip()[: self.MAX_UI_TEXT_LENGTH] or defaults[clean_key]
        texts = self.ui_texts()
        texts[clean_key] = clean_value
        self.set(self.UI_TEXTS, json.dumps(texts, ensure_ascii=False), user)
        self.invalidate_ui_texts_cache()
        return True, clean_value

    def hidden_ui_texts(self) -> set[str]:
        """Clés des textes explicatifs masqués globalement (admin)."""
        raw = self.get(self.HIDDEN_UI_TEXTS, "")
        if not raw:
            return set()
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return set()
        if not isinstance(parsed, list):
            return set()
        return {str(value).strip() for value in parsed if str(value).strip()}

    def toggle_ui_text_hidden(self, key: str, user: User) -> bool:
        """Masque / réaffiche un texte explicatif (global). Retourne True si masqué."""
        clean_key = str(key or "").strip()
        if not clean_key:
            return False
        hidden = self.hidden_ui_texts()
        if clean_key in hidden:
            hidden.discard(clean_key)
            is_hidden = False
        else:
            hidden.add(clean_key)
            is_hidden = True
        self.set(self.HIDDEN_UI_TEXTS, json.dumps(sorted(hidden), ensure_ascii=False), user)
        return is_hidden

    # --- Surcouches de libellés : rôle et utilisateur (hiérarchie §5) --- #
    def _role_ui_texts_raw(self, role: str) -> dict[str, str]:
        """Surcouche de libellés propre à un rôle (nettoyée), ou dict vide."""

        clean_role = str(role or "").strip()
        if not clean_role:
            return {}
        raw = self.get(f"{self.UI_TEXTS_ROLE_PREFIX}{clean_role}", "")
        if not raw:
            return {}
        try:
            stored = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        return ui_texts_resolver.clean_overlay(stored, self.default_ui_texts().keys())

    def set_role_ui_texts(self, role: str, values: dict[str, str], user: User) -> None:
        """Enregistre les libellés d'un rôle (clés inconnues ignorées). Effet de
        bord : écrit un app_setting et purge le cache de cascade."""

        clean_role = str(role or "").strip()
        if not clean_role:
            return
        cleaned = ui_texts_resolver.clean_overlay(values, self.default_ui_texts().keys())
        self.set(
            f"{self.UI_TEXTS_ROLE_PREFIX}{clean_role}",
            json.dumps(cleaned, ensure_ascii=False),
            user,
        )
        self.invalidate_ui_texts_cache()

    def _user_ui_texts_raw(self, user_id: int) -> dict[str, str]:
        """Surcouche de libellés propre à un utilisateur (nettoyée), ou dict vide.

        Stockée dans la table partagée ``user_dashboard_layouts`` (page dédiée),
        donc sans table ni migration supplémentaire.
        """

        if not user_id:
            return {}
        row = self.db.scalar(
            select(UserDashboardLayout)
            .where(
                UserDashboardLayout.user_id == user_id,
                UserDashboardLayout.page_name == self.USER_UI_TEXTS_PAGE,
            )
            .limit(1)
        )
        if row is None:
            return {}
        try:
            stored = json.loads(row.layout_json)
        except json.JSONDecodeError:
            return {}
        return ui_texts_resolver.clean_overlay(stored, self.default_ui_texts().keys())

    def set_user_ui_texts(self, user_id: int, values: dict[str, str]) -> None:
        """Enregistre les libellés personnels d'un utilisateur (upsert).

        Clés inconnues ignorées, valeurs bornées. Purge le cache de cascade.
        """

        cleaned = ui_texts_resolver.clean_overlay(values, self.default_ui_texts().keys())
        stmt = mysql_insert(UserDashboardLayout).values(
            user_id=user_id,
            page_name=self.USER_UI_TEXTS_PAGE,
            layout_json=json.dumps(cleaned, ensure_ascii=False),
            updated_at=func.now(),
        )
        stmt = stmt.on_duplicate_key_update(
            layout_json=stmt.inserted.layout_json,
            updated_at=func.now(),
        )
        self.db.execute(stmt)
        self.invalidate_ui_texts_cache()

    def reset_user_ui_texts(self, user_id: int) -> None:
        """Supprime les libellés personnels : l'utilisateur hérite de nouveau."""

        self.db.execute(
            delete(UserDashboardLayout).where(
                UserDashboardLayout.user_id == user_id,
                UserDashboardLayout.page_name == self.USER_UI_TEXTS_PAGE,
            )
        )
        self.invalidate_ui_texts_cache()

    def resolved_ui_texts(self, user_id: int | None, role: str | None) -> dict[str, str]:
        """Libellés résolus en cascade défaut < global < rôle < utilisateur.

        Résultat mis en cache par couple (rôle, user_id) avec le même TTL que la
        base globale ; le cache est purgé à toute écriture de libellé. C'est le
        chemin chaud (appelé à chaque rendu) : un hit cache évite tout accès DB.
        """

        clean_role = str(role or "").strip()
        cache_key = (clean_role, int(user_id or 0))
        now = monotonic()
        with self._ui_texts_lock:
            cached = self._resolved_ui_texts_cache.get(cache_key)
            if cached is not None and now < cached[1]:
                return dict(cached[0])

        # Cache miss : on reconstruit la cascade. ``ui_texts()`` (base = défaut +
        # global) a son propre cache ; les surcouches sont de petites lectures.
        base = self.ui_texts()
        role_overlay = self._role_ui_texts_raw(clean_role) if clean_role else {}
        user_overlay = self._user_ui_texts_raw(int(user_id)) if user_id else {}
        resolved = ui_texts_resolver.resolve(base, role_overlay, user_overlay)

        with self._ui_texts_lock:
            if len(self._resolved_ui_texts_cache) >= self._RESOLVED_CACHE_MAX:
                self._resolved_ui_texts_cache = {}
            self._resolved_ui_texts_cache[cache_key] = (
                dict(resolved),
                now + self.UI_TEXT_CACHE_TTL_SECONDS,
            )
        return resolved

    def inherited_ui_texts(self, role: str | None) -> dict[str, str]:
        """Libellés hérités (défaut < global < rôle), SANS la couche utilisateur.

        Sert de valeur « par défaut affichée » sur la page de libellés personnels :
        ce que verrait l'utilisateur s'il effaçait sa personnalisation.
        """

        clean_role = str(role or "").strip()
        base = self.ui_texts()
        role_overlay = self._role_ui_texts_raw(clean_role) if clean_role else {}
        return ui_texts_resolver.resolve(base, role_overlay)

    def user_ui_texts(self, user_id: int) -> dict[str, str]:
        """Surcouche de libellés PROPRE à l'utilisateur (ses overrides seuls)."""

        return self._user_ui_texts_raw(int(user_id)) if user_id else {}

    def role_ui_texts(self, role: str) -> dict[str, str]:
        """Surcouche de libellés PROPRE à un rôle (ses overrides seuls)."""

        return self._role_ui_texts_raw(str(role or ""))
