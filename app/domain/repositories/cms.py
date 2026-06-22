"""Repository du CMS site intranet : contenus editoriaux (CRUD).

Responsabilite unique : persistance des contenus (page / article / document /
bloc) et de leur statut editorial. Aucune logique de presentation ici.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.domain.models import CmsContent, User


class CmsContentRepository:
    CONTENT_TYPES = ("page", "article", "document", "bloc")
    STATUSES = ("published", "draft", "scheduled", "archived")

    def __init__(self, db: Session) -> None:
        self.db = db

    # --- Lecture ---------------------------------------------------------
    def list(self, search: str = "", status: str = "", content_type: str = "") -> list[dict[str, Any]]:
        stmt = select(CmsContent)
        query = str(search or "").strip()
        if query:
            like = f"%{query}%"
            stmt = stmt.where(CmsContent.title.like(like) | CmsContent.slug.like(like))
        if status in self.STATUSES:
            stmt = stmt.where(CmsContent.status == status)
        if content_type in self.CONTENT_TYPES:
            stmt = stmt.where(CmsContent.content_type == content_type)
        stmt = stmt.order_by(CmsContent.updated_at.desc(), CmsContent.id.desc())
        return [self._to_dict(row) for row in self.db.scalars(stmt).all()]

    def get(self, content_id: int) -> dict[str, Any] | None:
        row = self.db.get(CmsContent, content_id)
        return self._to_dict(row) if row else None

    def counts_by_status(self) -> dict[str, int]:
        rows = self.db.execute(
            select(CmsContent.status, func.count()).group_by(CmsContent.status)
        ).all()
        result = {status: 0 for status in self.STATUSES}
        for status, count in rows:
            if status in result:
                result[status] = int(count or 0)
        return result

    # --- Ecriture --------------------------------------------------------
    def create(self, data: dict[str, Any], user: User) -> int:
        content = CmsContent(
            title=self._clean_title(data.get("title")),
            slug=self._unique_slug(self._slugify(data.get("slug") or data.get("title")), None),
            content_type=self._clean_type(data.get("content_type")),
            status=self._clean_status(data.get("status")),
            body=str(data.get("body") or ""),
            created_by_user_id=user.id,
            updated_by=user.username,
            updated_at=self._now(),
        )
        self.db.add(content)
        self.db.flush()
        return int(content.id)

    def update(self, content_id: int, data: dict[str, Any], user: User) -> bool:
        content = self.db.get(CmsContent, content_id)
        if not content:
            return False
        content.title = self._clean_title(data.get("title")) or content.title
        content.slug = self._unique_slug(self._slugify(data.get("slug") or content.title), content_id)
        content.content_type = self._clean_type(data.get("content_type"))
        content.status = self._clean_status(data.get("status"))
        content.body = str(data.get("body") or "")
        content.updated_by = user.username
        content.updated_at = self._now()
        self.db.flush()
        return True

    def set_status(self, content_id: int, status: str, user: User) -> bool:
        content = self.db.get(CmsContent, content_id)
        if not content:
            return False
        content.status = self._clean_status(status)
        content.updated_by = user.username
        content.updated_at = self._now()
        self.db.flush()
        return True

    def delete(self, content_id: int) -> bool:
        result = self.db.execute(delete(CmsContent).where(CmsContent.id == content_id))
        return int(result.rowcount or 0) > 0

    # --- Helpers ---------------------------------------------------------
    def _unique_slug(self, base: str, exclude_id: int | None) -> str:
        slug = base
        index = 2
        while True:
            stmt = select(CmsContent.id).where(CmsContent.slug == slug)
            if exclude_id:
                stmt = stmt.where(CmsContent.id != exclude_id)
            if self.db.scalar(stmt) is None:
                return slug
            slug = f"{base}-{index}"
            index += 1

    @staticmethod
    def _slugify(value: Any) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", str(value or "").strip().lower()).strip("-")
        return (slug or "contenu")[:200]

    @staticmethod
    def _clean_title(value: Any) -> str:
        return str(value or "").strip()[:200] or "Sans titre"

    def _clean_type(self, value: Any) -> str:
        candidate = str(value or "").strip()
        return candidate if candidate in self.CONTENT_TYPES else "page"

    def _clean_status(self, value: Any) -> str:
        candidate = str(value or "").strip()
        return candidate if candidate in self.STATUSES else "draft"

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    @staticmethod
    def _to_dict(row: CmsContent) -> dict[str, Any]:
        return {
            "id": row.id,
            "title": row.title,
            "slug": row.slug,
            "content_type": row.content_type,
            "status": row.status,
            "body": row.body or "",
            "updated_by": row.updated_by,
            "created_at": row.created_at,
            "updated_at": row.updated_at,
        }


class CmsMediaRepository:
    """Mediatheque du CMS intranet. Les blobs ne sont charges qu'au service du
    fichier (jamais en liste) pour ne pas saturer la memoire."""

    ALLOWED_CONTENT_TYPES = {
        "image/jpeg", "image/png", "image/webp", "image/gif", "image/svg+xml",
        "application/pdf",
    }
    MAX_BYTES = 10 * 1024 * 1024

    def __init__(self, db: Session) -> None:
        self.db = db

    def list(self) -> list[dict[str, Any]]:
        rows = self.db.execute(
            text(
                "SELECT id, filename, content_type, size_bytes, uploaded_by, created_at "
                "FROM cms_media ORDER BY id DESC"
            )
        ).mappings().all()
        return [dict(row) for row in rows]

    def get_content(self, media_id: int) -> dict[str, Any] | None:
        row = self.db.execute(
            text("SELECT filename, content_type, content FROM cms_media WHERE id = :id"),
            {"id": media_id},
        ).mappings().first()
        return dict(row) if row else None

    def create(self, filename: str, content_type: str, content: bytes, user: User) -> None:
        clean_type = content_type if content_type in self.ALLOWED_CONTENT_TYPES else "application/octet-stream"
        self.db.execute(
            text(
                "INSERT INTO cms_media (filename, content_type, size_bytes, content, uploaded_by) "
                "VALUES (:filename, :content_type, :size_bytes, :content, :uploaded_by)"
            ),
            {
                "filename": self._safe_filename(filename),
                "content_type": clean_type,
                "size_bytes": len(content or b""),
                "content": content,
                "uploaded_by": user.username,
            },
        )

    def delete(self, media_id: int) -> bool:
        result = self.db.execute(text("DELETE FROM cms_media WHERE id = :id"), {"id": media_id})
        return int(result.rowcount or 0) > 0

    def validate(self, content_type: str, size: int) -> tuple[bool, str]:
        if content_type not in self.ALLOWED_CONTENT_TYPES:
            return False, "Type de fichier refuse : images ou PDF uniquement."
        if size > self.MAX_BYTES:
            return False, f"Fichier trop volumineux ({self.MAX_BYTES // (1024 * 1024)} Mo max)."
        if size <= 0:
            return False, "Fichier vide."
        return True, ""

    @staticmethod
    def _safe_filename(filename: str) -> str:
        clean = str(filename or "").split("/")[-1].split("\\")[-1].strip()
        clean = re.sub(r"[^A-Za-z0-9._-]+", "-", clean)
        return (clean or "media")[:200]
