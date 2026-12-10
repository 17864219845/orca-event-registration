"""events 仓储：列表作用域、行锁、有效报名计数与本人报名读取。

作用域规则（03 §4）由本层落到 SQL，避免「先查全量再过滤」：

- ``admin``：全部未删除活动；
- ``organizer``：已发布/已结束 + 本人当前负责的全部状态；
- ``participant``：已发布/已结束。

``mine=true`` 仅是附加的归属过滤（organizer/admin 生效），由 service 计算。
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import ACTIVE_REGISTRATION_STATUSES, EventStatus, UserRole
from app.core.query import pagination_bounds, parse_sort
from app.models.event import Event
from app.models.registration import Registration

EVENT_SORT_FIELDS = {"start_at", "created_at", "title"}
EVENT_DEFAULT_SORT = ["start_at"]


class SqlEventRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def now(self) -> datetime:
        """数据库 ``now()``（UTC），用于状态机与时间窗判断（02 §2）。"""
        return (await self._session.execute(select(func.now()))).scalar_one()

    async def get(
        self,
        event_id: UUID,
        *,
        include_deleted: bool = False,
        for_update: bool = False,
    ) -> Event | None:
        stmt = select(Event).where(Event.id == event_id)
        if not include_deleted:
            stmt = stmt.where(Event.deleted_at.is_(None))
        if for_update:
            stmt = stmt.with_for_update()
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def list(
        self,
        *,
        q: str | None,
        category_id: UUID | None,
        status: EventStatus | None,
        start_from: datetime | None,
        start_to: datetime | None,
        mine: bool,
        role: UserRole,
        actor_id: UUID,
        page: int,
        page_size: int,
        sort: str | None,
    ) -> tuple[Sequence[Event], int]:
        conditions: list[ColumnElement[bool]] = [Event.deleted_at.is_(None)]

        # 角色作用域（03 §4「所有列表查询必须带作用域」）。
        if role == UserRole.ORGANIZER:
            conditions.append(
                or_(
                    Event.status.in_([EventStatus.PUBLISHED, EventStatus.FINISHED]),
                    Event.organizer_id == actor_id,
                )
            )
        elif role != UserRole.ADMIN:
            conditions.append(
                Event.status.in_([EventStatus.PUBLISHED, EventStatus.FINISHED])
            )

        if q:
            conditions.append(Event.title.ilike(f"%{q}%"))
        if category_id is not None:
            conditions.append(Event.category_id == category_id)
        if status is not None:
            conditions.append(Event.status == status)
        if start_from is not None:
            conditions.append(Event.start_at >= start_from)
        if start_to is not None:
            conditions.append(Event.start_at < start_to)
        if mine:
            conditions.append(Event.organizer_id == actor_id)

        total = (
            await self._session.execute(
                select(func.count()).select_from(Event).where(*conditions)
            )
        ).scalar_one()

        order_by = []
        for field_name, descending in parse_sort(
            sort, EVENT_SORT_FIELDS, EVENT_DEFAULT_SORT
        ):
            column = getattr(Event, field_name)
            if descending:
                order_by.append(column.desc().nulls_first())
            else:
                order_by.append(column.asc().nulls_last())
        order_by.append(Event.id.asc())

        limit, offset = pagination_bounds(page, page_size)
        rows = (
            await self._session.execute(
                select(Event)
                .where(*conditions)
                .order_by(*order_by)
                .offset(offset)
                .limit(limit)
            )
        ).scalars().all()
        return rows, total

    async def add(self, event: Event) -> None:
        self._session.add(event)

    async def save(self, event: Event) -> None:
        self._session.add(event)

    async def active_counts(self, event_ids: Sequence[UUID]) -> dict[UUID, int]:
        """按活动批量统计有效报名数（``registered`` + ``checked_in``）。"""
        if not event_ids:
            return {}
        stmt = (
            select(Registration.event_id, func.count())
            .where(
                Registration.event_id.in_(event_ids),
                Registration.status.in_(ACTIVE_REGISTRATION_STATUSES),
            )
            .group_by(Registration.event_id)
        )
        rows = (await self._session.execute(stmt)).all()
        return {row[0]: row[1] for row in rows}

    async def get_user_registration(
        self, event_id: UUID, user_id: UUID
    ) -> Registration | None:
        """读取某用户对某活动的报名记录（任意状态，02 §3.4）。"""
        stmt = select(Registration).where(
            Registration.event_id == event_id,
            Registration.user_id == user_id,
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()
