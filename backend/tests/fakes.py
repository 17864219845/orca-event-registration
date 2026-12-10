"""内存仓储替身：让接口/服务测试不依赖 PostgreSQL。

行为与 SQL 仓储保持同构：软删除过滤、用户名/邮箱唯一、最后管理员锁、
分页排序、审计随 commit 落库（rollback 丢弃）。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from app.core.enums import UserRole, UserStatus
from app.core.query import pagination_bounds, parse_sort
from app.models.audit_log import AuditLog
from app.models.category import Category
from app.models.user import User

USER_SORT_FIELDS = {"username", "created_at", "last_login_at"}
USER_DEFAULT_SORT = ["username"]
CATEGORY_SORT_FIELDS = {"sort_order", "created_at", "name"}
CATEGORY_DEFAULT_SORT = ["sort_order", "created_at"]


@dataclass
class FakeStore:
    users: dict[UUID, User] = field(default_factory=dict)
    categories: dict[UUID, Category] = field(default_factory=dict)
    audit_logs: list[AuditLog] = field(default_factory=list)
    user_event_counts: dict[UUID, int] = field(default_factory=dict)
    user_active_registration_counts: dict[UUID, int] = field(default_factory=dict)
    category_event_counts: dict[UUID, int] = field(default_factory=dict)


def _sort_value(value: Any) -> tuple[bool, Any]:
    return (value is None, value)


class FakeUserRepository:
    def __init__(self, uow: FakeUnitOfWork) -> None:
        self._uow = uow
        self._store = uow.store

    async def get(self, user_id: UUID, *, include_deleted: bool = False) -> User | None:
        user = self._store.users.get(user_id)
        if user is None:
            return None
        if not include_deleted and user.deleted_at is not None:
            return None
        return user

    async def get_by_username(
        self, username: str, *, include_deleted: bool = True
    ) -> User | None:
        for user in self._store.users.values():
            if user.username != username:
                continue
            if not include_deleted and user.deleted_at is not None:
                continue
            return user
        return None

    async def list(
        self,
        *,
        role: UserRole | None,
        status: UserStatus | None,
        q: str | None,
        page: int,
        page_size: int,
        sort: str | None,
    ) -> tuple[Sequence[User], int]:
        rows = [u for u in self._store.users.values() if u.deleted_at is None]
        if role is not None:
            rows = [u for u in rows if u.role == role]
        if status is not None:
            rows = [u for u in rows if u.status == status]
        if q:
            needle = q.lower()
            rows = [
                u
                for u in rows
                if needle in u.username.lower() or needle in u.display_name.lower()
            ]

        rows.sort(key=lambda user: user.id)  # 稳定排序的最终 tie-breaker
        spec = parse_sort(sort, USER_SORT_FIELDS, USER_DEFAULT_SORT)
        for field_name, descending in reversed(spec):
            rows.sort(
                key=lambda user, name=field_name: _sort_value(getattr(user, name)),
                reverse=descending,
            )
        total = len(rows)
        limit, offset = pagination_bounds(page, page_size)
        return rows[offset : offset + limit], total

    async def add(self, user: User) -> None:
        self._store.users[user.id] = user

    async def save(self, user: User) -> None:
        self._store.users[user.id] = user

    async def username_taken(self, username: str) -> bool:
        return any(user.username == username for user in self._store.users.values())

    async def email_taken(self, email: str, *, exclude_id: UUID | None = None) -> bool:
        return any(
            user.email == email
            and user.deleted_at is None
            and user.id != exclude_id
            for user in self._store.users.values()
        )

    async def lock_active_admins(self) -> Sequence[User]:
        return [
            user
            for user in self._store.users.values()
            if user.role == UserRole.ADMIN
            and user.status == UserStatus.ACTIVE
            and user.deleted_at is None
        ]

    async def event_count(self, user_id: UUID) -> int:
        return self._store.user_event_counts.get(user_id, 0)

    async def active_registration_count(self, user_id: UUID) -> int:
        return self._store.user_active_registration_counts.get(user_id, 0)


class FakeCategoryRepository:
    def __init__(self, uow: FakeUnitOfWork) -> None:
        self._uow = uow
        self._store = uow.store

    async def get(self, category_id: UUID) -> Category | None:
        category = self._store.categories.get(category_id)
        if category is None or category.deleted_at is not None:
            return None
        return category

    async def lock(self, category_id: UUID) -> Category | None:
        return await self.get(category_id)

    async def list(
        self,
        *,
        include_inactive: bool,
        q: str | None,
        page: int,
        page_size: int,
        sort: str | None,
    ) -> tuple[Sequence[Category], int]:
        rows = [c for c in self._store.categories.values() if c.deleted_at is None]
        if not include_inactive:
            rows = [c for c in rows if c.is_active]
        if q:
            needle = q.lower()
            rows = [c for c in rows if needle in c.name.lower()]

        rows.sort(key=lambda category: category.id)  # 稳定排序的最终 tie-breaker
        spec = parse_sort(sort, CATEGORY_SORT_FIELDS, CATEGORY_DEFAULT_SORT)
        for field_name, descending in reversed(spec):
            rows.sort(
                key=lambda category, name=field_name: _sort_value(
                    getattr(category, name)
                ),
                reverse=descending,
            )
        total = len(rows)
        limit, offset = pagination_bounds(page, page_size)
        return rows[offset : offset + limit], total

    async def add(self, category: Category) -> None:
        self._store.categories[category.id] = category

    async def save(self, category: Category) -> None:
        self._store.categories[category.id] = category

    async def name_taken(self, name: str, *, exclude_id: UUID | None = None) -> bool:
        return any(
            category.name == name
            and category.deleted_at is None
            and category.id != exclude_id
            for category in self._store.categories.values()
        )

    async def event_reference_count(self, category_id: UUID) -> int:
        return self._store.category_event_counts.get(category_id, 0)


class FakeAuditRepository:
    def __init__(self, uow: FakeUnitOfWork) -> None:
        self._uow = uow

    async def add(self, log: AuditLog) -> None:
        self._uow.pending_audits.append(log)


class FakeUnitOfWork:
    """审计先进入 pending，仅 commit 后落库；rollback 清空。"""

    def __init__(self, store: FakeStore) -> None:
        self.store = store
        self.pending_audits: list[AuditLog] = []
        self.commit_calls = 0
        self.users = FakeUserRepository(self)
        self.categories = FakeCategoryRepository(self)
        self.audits = FakeAuditRepository(self)

    async def commit(self) -> None:
        self.store.audit_logs.extend(self.pending_audits)
        self.pending_audits.clear()
        self.commit_calls += 1

    async def rollback(self) -> None:
        self.pending_audits.clear()
