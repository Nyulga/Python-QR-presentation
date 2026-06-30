"""Corbeille produit : soft-delete, restauration et purge."""

from __future__ import annotations


from sqlalchemy import delete, func, update

from app.domain.models import (
    Product,
    User,
)


class ProductTrashMixin:
    """Corbeille produit : soft-delete, restauration et purge."""

    def soft_delete_by_serial(self, serial: str, user: User) -> int:
        result = self.db.execute(
            update(Product)
            .where(Product.serial == serial, Product.deleted_at.is_(None))
            .values(
                deleted_at=func.now(),
                updated_by=user.username,
                updated_by_user_id=user.id,
                updated_at=func.now(),
            )
        )
        return int(result.rowcount or 0)

    def soft_delete_by_prefix(self, prefix: str, user: User) -> int:
        result = self.db.execute(
            update(Product)
            .where(Product.serial.like(f"{prefix}%"), Product.deleted_at.is_(None))
            .values(
                deleted_at=func.now(),
                updated_by=user.username,
                updated_by_user_id=user.id,
                updated_at=func.now(),
            )
        )
        return int(result.rowcount or 0)

    def soft_delete_by_category(self, category: str | int, user: User) -> int:
        assignment = self._assignment_values({"sous_ensemble_id": category})
        category_id = assignment.get("sous_ensemble_id")
        criteria = Product.sous_ensemble_id == category_id if category_id else Product.produit == str(category)
        result = self.db.execute(
            update(Product)
            .where(criteria, Product.deleted_at.is_(None))
            .values(
                deleted_at=func.now(),
                updated_by=user.username,
                updated_by_user_id=user.id,
                updated_at=func.now(),
            )
        )
        return int(result.rowcount or 0)

    def soft_delete_by_serials(self, serials: list[str], user: User) -> int:
        if not serials:
            return 0
        result = self.db.execute(
            update(Product)
            .where(Product.serial.in_(serials), Product.deleted_at.is_(None))
            .values(
                deleted_at=func.now(),
                updated_by=user.username,
                updated_by_user_id=user.id,
                updated_at=func.now(),
            )
        )
        return int(result.rowcount or 0)

    def restore_serial(self, serial: str, user: User) -> int:
        result = self.db.execute(
            update(Product)
            .where(Product.serial == serial, Product.deleted_at.is_not(None))
            .values(
                deleted_at=None,
                updated_by=user.username,
                updated_by_user_id=user.id,
                updated_at=func.now(),
            )
        )
        return int(result.rowcount or 0)

    def restore_all(self, user: User) -> int:
        result = self.db.execute(
            update(Product)
            .where(Product.deleted_at.is_not(None))
            .values(
                deleted_at=None,
                updated_by=user.username,
                updated_by_user_id=user.id,
                updated_at=func.now(),
            )
        )
        return int(result.rowcount or 0)

    def empty_trash(self) -> int:
        result = self.db.execute(delete(Product).where(Product.deleted_at.is_not(None)))
        return int(result.rowcount or 0)
