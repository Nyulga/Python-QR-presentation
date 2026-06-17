"""Repository des categories et familles produits."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.orm import Session

from app.domain.repositories.base import AbstractCategoryRepository
from app.domain.constants import (
    MISSING_ARTICLE_CHOICE,
    UNASSIGNED_PRODUCT,
    is_missing_article_choice,
)
from app.domain.models import (
    Category,
    Product,
    ProductFamily,
)

class CategoryRepository(AbstractCategoryRepository):
    """Familles produit et sous-classes disponibles dans les formulaires."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self._all_cache: list[str] | None = None
        self._family_rows_cache: list[dict[str, Any]] | None = None
        self._all_rows_cache: list[dict[str, Any]] | None = None

    def _clear_cache(self) -> None:
        self._all_cache = None
        self._family_rows_cache = None
        self._all_rows_cache = None

    def all(self) -> list[str]:
        if self._all_cache is None:
            self._all_cache = list(self.db.scalars(select(Category.nom).order_by(Category.nom.asc())).all())
        return list(self._all_cache)

    def family_rows(self) -> list[dict[str, Any]]:
        if self._family_rows_cache is None:
            rows = self.db.scalars(select(ProductFamily).order_by(ProductFamily.name.asc())).all()
            self._family_rows_cache = [
                {"id": row.id, "name": row.name, "created_at": row.created_at}
                for row in rows
            ]
        return [dict(row) for row in self._family_rows_cache]

    def add_family(self, name: str) -> None:
        clean_name = name.strip()[:120]
        if not clean_name:
            return
        stmt = mysql_insert(ProductFamily).values(name=clean_name, created_at=func.now())
        stmt = stmt.prefix_with("IGNORE")
        self.db.execute(stmt)
        self._clear_cache()

    def rename_family(self, family_id: int, new_name: str) -> bool:
        clean_name = new_name.strip()[:120]
        if not clean_name:
            return False
        family = self.db.get(ProductFamily, family_id)
        if family is None:
            return False
        duplicate = self.db.scalar(
            select(ProductFamily.id)
            .where(ProductFamily.name == clean_name, ProductFamily.id != family_id)
            .limit(1)
        )
        if duplicate:
            return False
        family.name = clean_name
        self._clear_cache()
        return True

    def delete_family_unused(self, family_id: int) -> tuple[bool, str, int]:
        family = self.db.get(ProductFamily, family_id)
        if family is None:
            return False, "", 0
        count = int(
            self.db.scalar(
                select(func.count()).select_from(Category).where(Category.family_id == family_id)
            )
            or 0
        )
        if count:
            return False, family.name, count
        name = family.name
        self.db.delete(family)
        self._clear_cache()
        return True, name, 0

    def all_rows(self) -> list[dict[str, Any]]:
        if self._all_rows_cache is None:
            rows = self.db.execute(
                select(Category, ProductFamily.name.label("family_name"))
                .outerjoin(ProductFamily, Category.family_id == ProductFamily.id)
                .order_by(ProductFamily.name.asc(), Category.nom.asc())
            ).all()
            self._all_rows_cache = [
                {
                    "id": row.id,
                    "nom": row.nom,
                    "family_id": row.family_id,
                    "family_name": family_name or "",
                    "created_at": row.created_at,
                }
                for row, family_name in rows
                if not is_missing_article_choice(row.nom)
            ]
        return [dict(row) for row in self._all_rows_cache]

    def category_tree(self) -> list[dict[str, Any]]:
        families = [
            {**family, "categories": []}
            for family in self.family_rows()
        ]
        by_id = {int(family["id"]): family for family in families}
        unclassified = {"id": None, "name": "Sans famille", "created_at": None, "categories": []}
        for category in self.all_rows():
            if category["nom"] == UNASSIGNED_PRODUCT:
                continue
            family = by_id.get(int(category["family_id"] or 0), unclassified)
            family["categories"].append(category)
        result = [family for family in families if family["categories"]]
        if unclassified["categories"]:
            result.append(unclassified)
        return result

    def category_payload(self) -> list[dict[str, Any]]:
        return [
            row
            for row in self.all_rows()
            if row["nom"] != UNASSIGNED_PRODUCT
        ]

    def category_by_id(self, category_id: int | None) -> dict[str, Any] | None:
        clean_id = int(category_id or 0)
        if not clean_id:
            return None
        for row in self.all_rows():
            if int(row["id"]) == clean_id:
                return dict(row)
        row = self.db.execute(
            select(Category, ProductFamily.name.label("family_name"))
            .outerjoin(ProductFamily, Category.family_id == ProductFamily.id)
            .where(Category.id == clean_id)
            .limit(1)
        ).first()
        if row is None:
            return None
        category, family_name = row
        return {
            "id": category.id,
            "nom": category.nom,
            "family_id": category.family_id,
            "family_name": family_name or "",
            "created_at": category.created_at,
        }

    def category_by_name(self, name: str) -> dict[str, Any] | None:
        clean_name = str(name or "").strip()
        if not clean_name:
            return None
        for row in self.all_rows():
            if row["nom"] == clean_name:
                return dict(row)
        row = self.db.execute(
            select(Category, ProductFamily.name.label("family_name"))
            .outerjoin(ProductFamily, Category.family_id == ProductFamily.id)
            .where(Category.nom == clean_name)
            .limit(1)
        ).first()
        if row is None:
            return None
        category, family_name = row
        return {
            "id": category.id,
            "nom": category.nom,
            "family_id": category.family_id,
            "family_name": family_name or "",
            "created_at": category.created_at,
        }

    def resolve_category(
        self,
        category_id: int | None = None,
        category_name: str = "",
    ) -> dict[str, Any] | None:
        return self.category_by_id(category_id) or self.category_by_name(category_name)

    def family_name_for_category(self, category_name: str) -> str:
        clean_name = str(category_name or "").strip()
        if not clean_name:
            return ""
        for row in self.all_rows():
            if row["nom"] == clean_name:
                return str(row.get("family_name") or "")
        return str(
            self.db.scalar(
                select(ProductFamily.name)
                .select_from(Category)
                .join(ProductFamily, Category.family_id == ProductFamily.id)
                .where(Category.nom == clean_name)
                .limit(1)
            )
            or ""
        )

    def family_name_for_category_id(self, category_id: int | None) -> str:
        row = self.category_by_id(category_id)
        return str(row.get("family_name") or "") if row else ""

    def unassigned_category_id(self) -> int | None:
        row = self.category_by_name(UNASSIGNED_PRODUCT)
        return int(row["id"]) if row else None

    def operator_categories(self) -> list[str]:
        return [
            category
            for category in self.all()
            if category != UNASSIGNED_PRODUCT and not is_missing_article_choice(category)
        ]

    def selectable_categories(self, include_unassigned: bool = False) -> list[str]:
        categories = [
            category
            for category in self.all()
            if (include_unassigned or category != UNASSIGNED_PRODUCT)
            and not is_missing_article_choice(category)
        ]
        categories.append(MISSING_ARTICLE_CHOICE)
        return categories

    def add(self, name: str, family_id: int | None = None) -> None:
        clean_name = name.strip()[:150]
        if not clean_name:
            return
        clean_family_id = int(family_id or 0) or None
        stmt = mysql_insert(Category).values(
            nom=clean_name,
            family_id=clean_family_id,
            created_at=func.now(),
        )
        stmt = stmt.prefix_with("IGNORE")
        self.db.execute(stmt)
        self._clear_cache()

    def rename(self, category_id: int, new_name: str, family_id: int | None = None) -> int:
        clean_name = new_name.strip()[:150]
        if not clean_name:
            return 0
        category = self.db.get(Category, category_id)
        if category is None or category.nom == UNASSIGNED_PRODUCT or is_missing_article_choice(category.nom):
            return 0
        duplicate = self.db.scalar(
            select(Category.id)
            .where(Category.nom == clean_name, Category.id != category_id)
            .limit(1)
        )
        if duplicate:
            return 0
        category.nom = clean_name
        category.family_id = int(family_id or 0) or None
        product_result = self.db.execute(
            update(Product)
            .where(Product.sous_ensemble_id == category_id)
            .values(
                produit=clean_name,
                product_family_id=category.family_id,
            )
        )
        self._clear_cache()
        return int(product_result.rowcount or 0)

    def usage_count(self, category_id: int) -> int:
        return int(
            self.db.scalar(
                select(func.count())
                .select_from(Product)
                .where(Product.sous_ensemble_id == int(category_id))
            )
            or 0
        )

    def delete_unused(self, category_id: int) -> tuple[bool, str, int]:
        category = self.db.get(Category, category_id)
        if category is None:
            return False, "", 0
        if category.nom == UNASSIGNED_PRODUCT or is_missing_article_choice(category.nom):
            return False, category.nom, 1
        count = self.usage_count(category.id)
        if count:
            return False, category.nom, count
        name = category.nom
        self.db.delete(category)
        self._clear_cache()
        return True, name, 0
