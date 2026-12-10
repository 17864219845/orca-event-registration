"""测试用 ORM 实体工厂。"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from app.core.enums import UserRole, UserStatus
from app.core.security import hash_password
from app.models.category import Category
from app.models.user import User


def make_user(
    *,
    username: str,
    password: str,
    role: UserRole = UserRole.PARTICIPANT,
    status: UserStatus = UserStatus.ACTIVE,
    display_name: str | None = None,
    email: str | None = None,
    deleted_at: datetime | None = None,
) -> User:
    now = datetime.now(UTC)
    return User(
        id=uuid4(),
        username=username,
        display_name=display_name or username,
        email=email,
        password_hash=hash_password(password),
        role=role,
        status=status,
        last_login_at=None,
        created_at=now,
        updated_at=now,
        deleted_at=deleted_at,
    )


def make_category(
    *,
    name: str,
    sort_order: int = 0,
    is_active: bool = True,
    deleted_at: datetime | None = None,
) -> Category:
    now = datetime.now(UTC)
    return Category(
        id=uuid4(),
        name=name,
        description=None,
        sort_order=sort_order,
        is_active=is_active,
        created_at=now,
        updated_at=now,
        deleted_at=deleted_at,
    )
