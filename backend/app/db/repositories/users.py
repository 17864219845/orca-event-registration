"""users 仓储。"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import ACTIVE_REGISTRATION_STATUSES, UserRole, UserStatus
from app.core.query import pagination_bounds, parse_sort
from app.models.event import Event
from app.models.registration import Registration
from app.models.user import User

USER_SORT_FIELDS = {"username", "created_at", "last_login_at"}
USER_DEFAULT_SORT = ["username"]


class SqlUserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, user_id: UUID, *, include_deleted: bool = False) -> User | None:
        stmt = select(User).where(User.id == user_id)
        if not include_deleted:
            stmt = stmt.where(User.deleted_at.is_(None))
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_by_username(
        self, username: str, *, include_deleted: bool = True
    ) -> User | None:
        stmt = select(User).where(User.username == username)
        if not include_deleted:
            stmt = stmt.where(User.deleted_at.is_(None))
        return (await self._session.execute(stmt)).scalar_one_or_none()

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
        conditions: list[ColumnElement[bool]] = [User.deleted_at.is_(None)]
        if role is not None:
            conditions.append(User.role == role)
        if status is not None:
            conditions.append(User.status == status)
        if q:
            pattern = f"%{q}%"
            conditions.append(
                or_(User.username.ilike(pattern), User.display_name.ilike(pattern))
            )

        total = (
            await self._session.execute(
                select(func.count()).select_from(User).where(*conditions)
            )
        ).scalar_one()

        order_by = []
        for field_name, descending in parse_sort(sort, USER_SORT_FIELDS, USER_DEFAULT_SORT):
            column = getattr(User, field_name)
            if descending:
                order_by.append(column.desc().nulls_first())
            else:
                order_by.append(column.asc().nulls_last())
        order_by.append(User.id.asc())

        limit, offset = pagination_bounds(page, page_size)
        rows = (
            await self._session.execute(
                select(User)
                .where(*conditions)
                .order_by(*order_by)
                .offset(offset)
                .limit(limit)
            )
        ).scalars().all()
        return rows, total

    async def add(self, user: User) -> None:
        self._session.add(user)

    async def save(self, user: User) -> None:
        self._session.add(user)

    async def username_taken(self, username: str) -> bool:
        # username 全局唯一（含已删除账号，02 §5.1）。
        stmt = select(func.count()).select_from(User).where(User.username == username)
        return (await self._session.execute(stmt)).scalar_one() > 0

    async def email_taken(self, email: str, *, exclude_id: UUID | None = None) -> bool:
        conditions = [User.email == email, User.deleted_at.is_(None)]
        if exclude_id is not None:
            conditions.append(User.id != exclude_id)
        stmt = select(func.count()).select_from(User).where(*conditions)
        return (await self._session.execute(stmt)).scalar_one() > 0

    async def lock_active_admins(self) -> Sequence[User]:
        stmt = (
            select(User)
            .where(
                User.role == UserRole.ADMIN,
                User.status == UserStatus.ACTIVE,
                User.deleted_at.is_(None),
            )
            .with_for_update()
        )
        return (await self._session.execute(stmt)).scalars().all()

    async def event_count(self, user_id: UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(Event)
            .where(Event.organizer_id == user_id, Event.deleted_at.is_(None))
        )
        return (await self._session.execute(stmt)).scalar_one()

    async def active_registration_count(self, user_id: UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(Registration)
            .where(
                Registration.user_id == user_id,
                Registration.status.in_(ACTIVE_REGISTRATION_STATUSES),
            )
        )
        return (await self._session.execute(stmt)).scalar_one()
