"""Repository des utilisateurs."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.domain.repositories.base import AbstractUserRepository
from app.domain.models import (
    User,
    utc_now,
)

def user_dict(user: User | None, include_hash: bool = False) -> dict[str, Any] | None:
    if user is None:
        return None
    payload: dict[str, Any] = {
        "id": user.id,
        "username": user.username,
        "role": user.role,
        "session_version": user.session_version,
    }
    if include_hash:
        payload["password_hash"] = user.password_hash
    return payload


class UserRepository(AbstractUserRepository):
    """Acces aux comptes et roles."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def find_by_id(self, user_id: int) -> User | None:
        return self.db.get(User, user_id)

    def find_by_username(self, username: str) -> User | None:
        return self.db.scalar(select(User).where(User.username == username).limit(1))

    def all(self) -> list[dict[str, Any]]:
        rows = self.db.scalars(select(User).order_by(User.role, User.username)).all()
        return [{"id": row.id, "username": row.username, "role": row.role} for row in rows]

    def count_by_role(self, role: str) -> int:
        return int(self.db.scalar(select(func.count()).select_from(User).where(User.role == role)) or 0)

    def create(self, username: str, password: str, role: str) -> User:
        user = User(username=username, password_hash=hash_password(password), role=role)
        self.db.add(user)
        return user

    def upsert(self, username: str, password: str, role: str) -> User:
        user = self.find_by_username(username)
        if user is None:
            return self.create(username, password, role)

        user.password_hash = hash_password(password)
        user.role = role
        user.session_version = (user.session_version or 0) + 1
        user.updated_at = utc_now()
        return user

    def update_role(self, user_id: int, role: str) -> bool:
        """Change le rôle d'un compte et INVALIDE ses sessions en cours.

        L'incrément de ``session_version`` n'est pas cosmétique : c'est le
        mécanisme d'invalidation (``app.core.auth.current_user`` déconnecte un
        utilisateur dont la version ne correspond plus). Sans lui, une
        rétrogradation ne prendrait effet qu'à la prochaine déconnexion — la
        personne garderait ses anciens droits en séance. Même patron que
        ``update_password``.
        """
        user = self.find_by_id(user_id)
        if user is None:
            return False
        user.role = role
        user.session_version = (user.session_version or 0) + 1
        user.updated_at = utc_now()
        return True

    def update_password(self, user_id: int, password: str) -> int:
        user = self.find_by_id(user_id)
        if user is None:
            return 0
        user.password_hash = hash_password(password)
        user.session_version = (user.session_version or 0) + 1
        user.updated_at = utc_now()
        return user.session_version

    def delete_by_id(self, user_id: int) -> User | None:
        user = self.find_by_id(user_id)
        if user is None:
            return None
        self.db.delete(user)
        return user
