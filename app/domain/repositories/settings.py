"""Repository des parametres applicatifs."""

from __future__ import annotations

import json
import re
from threading import RLock
from time import monotonic
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.orm import Session

from app.domain import ui_texts as ui_texts_resolver
from app.domain.ui_text_defaults import UI_TEXT_GROUPS
from app.domain.models import (
    AppSetting,
    User,
    UserDashboardLayout,
    utc_now,
)

class AppSettingRepository:
    """Parametres editables depuis l'administration."""

    HOME_WELCOME_MESSAGE = "home_welcome_message"
    PRODUCT_FIELD_LABELS = "product_field_labels"
    PRODUCT_SYSTEM_FIELD_OPTIONS = "product_system_field_options"
    PRODUCT_SYSTEM_FIELD_STAGES = "product_system_field_stages"
    UI_TEXTS = "ui_texts"
    HIDDEN_UI_TEXTS = "ui_hidden_texts"
    MIRROR_SYNC_SETTINGS = "mirror_sync_settings"
    PUBLIC_PRODUCT_SHEET_SETTINGS = "public_product_sheet_settings"
    PUBLIC_BASE_URL = "public_base_url_override"
    SYSTEM_ATTRIBUTE_KEYS = ("emplacement", "client", "date_fab", "ordre_fabrication")
    DEFAULT_SYSTEM_FIELD_OPTIONS = {"emplacement": ["Stock", "Client"]}
    # Etape de saisie d'un champ fixe (ou il se remplit). "logistique" l'affiche
    # en menu deroulant + saisie libre sur la page Logistique.
    SYSTEM_FIELD_STAGES = ("general", "production", "logistique")
    DEFAULT_SYSTEM_FIELD_STAGES = {"client": "logistique"}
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
    DEFAULT_HOME_MESSAGE = "Bienvenue sur l'intranet Innled. Connecte-toi pour suivre les produits du jour."
    DEFAULT_QR_URL_TEMPLATE = "{mirror_base_url}/product?sn={serial_url}"
    DEFAULT_MIRROR_SYNC_SETTINGS = {
        "enabled": False,
        "datasets": ["public_product_sheet"],
        "last_run_at": "",
        "last_status": "",
        "last_message": "",
        "last_counts": {},
    }
    DEFAULT_PUBLIC_PRODUCT_SHEET_SETTINGS = {
        "fields": ["serial", "product_family", "sous_ensemble", "statut"],
        "custom_field_ids": [],
        "bundle_fields": [
            "product_serial",
            "product_family",
            "sous_ensemble",
            "ordre_fabrication",
            "statut",
            "emplacement",
            "date_fab",
        ],
        "bundle_show_order_number": True,
    }
    DEFAULT_PRODUCT_FIELD_LABELS = {
        "serial": "Serial",
        "product_family": "Produit",
        "produit": "Sous-ensemble",
        "statut": "Statut",
        "emplacement": "Emplacement",
        "client": "Client",
        "date_fab": "Date de fabrication",
        "ordre_fabrication": "Ordre de fabrication",
        "updated_by": "Derniere modif par",
        "updated_at": "Derniere modif le",
        "action": "Action",
    }
    DEFAULT_UI_TEXT_GROUPS = UI_TEXT_GROUPS
    MAX_SETTING_LENGTH = 20000
    MAX_LABEL_LENGTH = 60
    MAX_UI_TEXT_LENGTH = 180
    MAX_SYSTEM_OPTIONS = 80
    MAX_SYSTEM_OPTION_LENGTH = 80

    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, key: str, default: str = "") -> str:
        row = self.db.scalar(select(AppSetting).where(AppSetting.setting_key == key).limit(1))
        if row is None or not row.setting_value:
            return default
        return row.setting_value

    def home_welcome_message(self) -> str:
        return self.get(self.HOME_WELCOME_MESSAGE, self.DEFAULT_HOME_MESSAGE)

    def qr_url_template(self) -> str:
        return self.DEFAULT_QR_URL_TEMPLATE

    def set_qr_url_template(self, template: str, user: User) -> None:
        return None

    def public_base_url(self, env_fallback: str = "") -> str:
        """URL publique des fiches/QR : override saisi en base si present, sinon .env."""
        stored = str(self.get(self.PUBLIC_BASE_URL, "") or "").strip().rstrip("/")
        return stored or str(env_fallback or "").strip().rstrip("/")

    def set_public_base_url(self, value: str, user: User) -> None:
        self.set(self.PUBLIC_BASE_URL, str(value or "").strip().rstrip("/"), user)

    def mirror_sync_settings(self) -> dict[str, Any]:
        settings = dict(self.DEFAULT_MIRROR_SYNC_SETTINGS)
        raw = self.get(self.MIRROR_SYNC_SETTINGS, "")
        if raw:
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = {}
            if isinstance(parsed, dict):
                settings.update(parsed)
        datasets = settings.get("datasets", [])
        if not isinstance(datasets, list):
            datasets = []
        settings["datasets"] = [str(value) for value in datasets if str(value).strip()]
        settings["enabled"] = bool(settings.get("enabled"))
        counts = settings.get("last_counts", {})
        settings["last_counts"] = counts if isinstance(counts, dict) else {}
        return settings

    def set_mirror_sync_settings(
        self,
        enabled: bool,
        datasets: list[str],
        user: User,
    ) -> dict[str, Any]:
        current = self.mirror_sync_settings()
        current["enabled"] = bool(enabled)
        current["datasets"] = datasets
        self.set(self.MIRROR_SYNC_SETTINGS, json.dumps(current, ensure_ascii=False), user)
        return current

    def set_mirror_sync_result(
        self,
        status: str,
        message: str,
        counts: dict[str, int] | None = None,
        user: User | None = None,
    ) -> None:
        current = self.mirror_sync_settings()
        current["last_run_at"] = utc_now().isoformat()
        current["last_status"] = status[:40]
        current["last_message"] = message[:500]
        current["last_counts"] = counts or {}
        self.set(self.MIRROR_SYNC_SETTINGS, json.dumps(current, ensure_ascii=False), user)

    def public_product_sheet_settings(self) -> dict[str, Any]:
        settings = dict(self.DEFAULT_PUBLIC_PRODUCT_SHEET_SETTINGS)
        raw = self.get(self.PUBLIC_PRODUCT_SHEET_SETTINGS, "")
        if raw:
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = {}
            if isinstance(parsed, dict):
                settings.update(parsed)

        fields = settings.get("fields", [])
        if isinstance(fields, list):
            settings["fields"] = [
                str(value or "").strip()[:80]
                for value in fields
                if str(value or "").strip()
            ]
        else:
            settings["fields"] = list(self.DEFAULT_PUBLIC_PRODUCT_SHEET_SETTINGS["fields"])

        custom_ids = settings.get("custom_field_ids", [])
        clean_custom_ids: list[int] = []
        if isinstance(custom_ids, list):
            for value in custom_ids:
                try:
                    field_id = int(str(value or "0").strip() or "0")
                except ValueError:
                    field_id = 0
                if field_id > 0 and field_id not in clean_custom_ids:
                    clean_custom_ids.append(field_id)
        settings["custom_field_ids"] = clean_custom_ids
        bundle_fields = settings.get("bundle_fields", [])
        if isinstance(bundle_fields, list):
            settings["bundle_fields"] = [
                str(value or "").strip()[:80]
                for value in bundle_fields
                if str(value or "").strip()
            ]
        else:
            settings["bundle_fields"] = list(
                self.DEFAULT_PUBLIC_PRODUCT_SHEET_SETTINGS["bundle_fields"]
            )
        settings["bundle_show_order_number"] = bool(
            settings.get("bundle_show_order_number", True)
        )
        return settings

    def set_public_product_sheet_settings(
        self,
        fields: list[str],
        custom_field_ids: list[int],
        bundle_fields: list[str],
        user: User,
        bundle_show_order_number: bool = True,
    ) -> None:
        clean_custom_ids: list[int] = []
        for value in custom_field_ids:
            try:
                field_id = int(str(value or "0").strip() or "0")
            except ValueError:
                field_id = 0
            if field_id > 0 and field_id not in clean_custom_ids:
                clean_custom_ids.append(field_id)
        clean = {
            "fields": [
                str(value or "").strip()[:80]
                for value in fields
                if str(value or "").strip()
            ],
            "custom_field_ids": clean_custom_ids,
            "bundle_fields": [
                str(value or "").strip()[:80]
                for value in bundle_fields
                if str(value or "").strip()
            ],
            "bundle_show_order_number": bool(bundle_show_order_number),
        }
        self.set(self.PUBLIC_PRODUCT_SHEET_SETTINGS, json.dumps(clean, ensure_ascii=False), user)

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

    def product_field_labels(self) -> dict[str, str]:
        raw = self.get(self.PRODUCT_FIELD_LABELS, "")
        labels = dict(self.DEFAULT_PRODUCT_FIELD_LABELS)
        if raw:
            try:
                stored = json.loads(raw)
            except json.JSONDecodeError:
                stored = {}
            if isinstance(stored, dict):
                for key in labels:
                    value = str(stored.get(key, "")).strip()
                    if value:
                        labels[key] = value[: self.MAX_LABEL_LENGTH]
        return labels

    def product_system_field_options(self) -> dict[str, list[str]]:
        raw = self.get(self.PRODUCT_SYSTEM_FIELD_OPTIONS, "")
        parsed: Any = {}
        if raw:
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = {}
        options: dict[str, list[str]] = {}
        for key in self.SYSTEM_ATTRIBUTE_KEYS:
            default = self.DEFAULT_SYSTEM_FIELD_OPTIONS.get(key, [])
            raw_values = parsed.get(key, default) if isinstance(parsed, dict) else default
            options[key] = self._clean_option_values(raw_values)
        return options

    def set_product_system_field_options(self, options: dict[str, Any], user: User) -> None:
        clean = {
            key: self._clean_option_values(options.get(key, []))
            for key in self.SYSTEM_ATTRIBUTE_KEYS
        }
        self.set(self.PRODUCT_SYSTEM_FIELD_OPTIONS, json.dumps(clean, ensure_ascii=False), user)

    def product_system_field_stages(self) -> dict[str, str]:
        """Etape de saisie ("general"/"production"/"logistique") de chaque champ fixe."""
        raw = self.get(self.PRODUCT_SYSTEM_FIELD_STAGES, "")
        parsed: Any = {}
        if raw:
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = {}
        stages: dict[str, str] = {}
        for key in self.SYSTEM_ATTRIBUTE_KEYS:
            default = self.DEFAULT_SYSTEM_FIELD_STAGES.get(key, "general")
            value = parsed.get(key, default) if isinstance(parsed, dict) else default
            stages[key] = value if value in self.SYSTEM_FIELD_STAGES else default
        return stages

    def set_product_system_field_stages(self, stages: dict[str, Any], user: User) -> None:
        clean: dict[str, str] = {}
        for key in self.SYSTEM_ATTRIBUTE_KEYS:
            default = self.DEFAULT_SYSTEM_FIELD_STAGES.get(key, "general")
            value = str(stages.get(key, default)).strip()
            clean[key] = value if value in self.SYSTEM_FIELD_STAGES else default
        self.set(self.PRODUCT_SYSTEM_FIELD_STAGES, json.dumps(clean, ensure_ascii=False), user)

    def set_product_field_labels(self, labels: dict[str, str], user: User) -> None:
        clean: dict[str, str] = {}
        for key, default in self.DEFAULT_PRODUCT_FIELD_LABELS.items():
            value = str(labels.get(key, "")).strip()
            clean[key] = (value or default)[: self.MAX_LABEL_LENGTH]
        self.set(self.PRODUCT_FIELD_LABELS, json.dumps(clean, ensure_ascii=False), user)

    def _clean_option_values(self, raw_values: Any) -> list[str]:
        if isinstance(raw_values, str):
            chunks = re.split(r"[\n,;]+", raw_values)
        elif isinstance(raw_values, list):
            chunks = raw_values
        else:
            chunks = []
        values: list[str] = []
        seen: set[str] = set()
        for raw_value in chunks:
            value = str(raw_value or "").strip()[: self.MAX_SYSTEM_OPTION_LENGTH]
            key = value.casefold()
            if value and key not in seen:
                values.append(value)
                seen.add(key)
            if len(values) >= self.MAX_SYSTEM_OPTIONS:
                break
        return values

    def set(self, key: str, value: str, user: User | None) -> None:
        clean_value = value.strip()[: self.MAX_SETTING_LENGTH]
        stmt = mysql_insert(AppSetting).values(
            setting_key=key,
            setting_value=clean_value,
            updated_by_user_id=user.id if user else None,
            updated_by_username=user.username if user else None,
            updated_at=func.now(),
        )
        stmt = stmt.on_duplicate_key_update(
            setting_value=stmt.inserted.setting_value,
            updated_by_user_id=stmt.inserted.updated_by_user_id,
            updated_by_username=stmt.inserted.updated_by_username,
            updated_at=func.now(),
        )
        self.db.execute(stmt)
