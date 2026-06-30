"""Helpers communs aux repositories."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


def _bounded_int(value: Any, minimum: int, maximum: int, fallback: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = fallback
    return max(minimum, min(maximum, parsed))


# ---------------------------------------------------------------------------
# Abstractions (OCP / DIP)
#
# Les services metier dependent de ces interfaces, pas des classes concretes.
# Elles ne declarent que les methodes effectivement consommees par les
# services ; les tests peuvent fournir des doubles (Fake*) sans base de
# donnees.
# ---------------------------------------------------------------------------


class AbstractProductRepository(ABC):
    """Interface produits consommee par SerialService et ProductImportService."""

    @abstractmethod
    def find_active_by_serial(self, serial: str) -> Any | None: ...

    @abstractmethod
    def find_any_by_serial(self, serial: str) -> Any | None: ...

    @abstractmethod
    def serials_by_prefix(self, prefix: str) -> list[str]: ...

    @abstractmethod
    def upsert_admin(self, data: dict[str, Any]) -> None: ...

    @abstractmethod
    def upsert_operator(self, data: dict[str, Any]) -> None: ...


class AbstractCategoryRepository(ABC):
    """Interface categories/familles consommee par les services catalogue/import."""

    @abstractmethod
    def add(self, name: str, family_id: int | None = None) -> None: ...

    @abstractmethod
    def add_family(self, name: str) -> None: ...

    @abstractmethod
    def delete_family_unused(self, family_id: int) -> tuple[bool, str, int]: ...

    @abstractmethod
    def delete_unused(self, category_id: int) -> tuple[bool, str, int]: ...

    @abstractmethod
    def rename(self, category_id: int, new_name: str, family_id: int | None = None) -> int: ...

    @abstractmethod
    def rename_family(self, family_id: int, new_name: str) -> bool: ...

    @abstractmethod
    def resolve_category(
        self,
        category_id: int | None = None,
        category_name: str = "",
    ) -> dict[str, Any] | None: ...

    @abstractmethod
    def selectable_categories(self, include_unassigned: bool = False) -> list[str]: ...


class AbstractProductFieldRepository(ABC):
    """Interface des champs personnalises consommee par ProductCatalogService."""

    @abstractmethod
    def add(
        self,
        label: str,
        sort_order: int,
        user: Any,
        field_type: str = "text",
        options_text: str = "",
        is_active: bool = True,
        show_in_table: bool = True,
        entry_stage: str = "general",
    ) -> Any | None: ...

    @abstractmethod
    def delete_unused(self, field_id: int) -> tuple[bool, str, int]: ...

    @abstractmethod
    def update_fields(self, updates: list[dict[str, Any]]) -> int: ...


class AbstractProductAlertRepository(ABC):
    """Interface des alertes produit consommee par ProductImportService."""

    @abstractmethod
    def create_missing_article(
        self,
        serial: str,
        user: Any,
        requested_value: str = "",
        message: str = "",
    ) -> Any: ...


class AbstractProductLogger(ABC):
    """Interface de journalisation consommee par les services."""

    @abstractmethod
    def log(
        self,
        user: Any,
        serial: str,
        action: str,
        old: Any,
        new: Any,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> Any: ...


class AbstractUserRepository(ABC):
    """Interface utilisateurs (auth et gestion de comptes)."""

    @abstractmethod
    def find_by_username(self, username: str) -> Any | None: ...

    @abstractmethod
    def find_by_id(self, user_id: int) -> Any | None: ...
