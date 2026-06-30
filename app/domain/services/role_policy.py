"""Service de politique de roles : statuts et categories visibles selon le role."""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.constants import (
    ADMIN_ROLES,
    ADMIN_STATUSES,
    OPERATOR_STATUSES,
)
from app.domain.repositories import (
    AbstractCategoryRepository,
)


@dataclass(frozen=True)
class RolePolicy:
    """Strategie de droits selon le role connecte."""

    role: str

    @property
    def is_admin(self) -> bool:
        return self.role in ADMIN_ROLES

    def statuses(self) -> list[str]:
        return list(ADMIN_STATUSES if self.is_admin else OPERATOR_STATUSES)

    def categories(self, repository: AbstractCategoryRepository) -> list[str]:
        return repository.selectable_categories()
