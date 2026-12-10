"""registrations 仓储：名单/导出/我的报名查询、行锁与状态计数。

筛选与排序规则集中在 SQL 层，保证名单（#22）与导出（#23）在相同参数下
行数一致；``SELECT ... FOR UPDATE`` 的调用顺序由 service 保证（先活动行、
后报名行，02 §6.2）。
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import (
    ACTIVE_REGISTRATION_STATUSES,
    EventStatus,
    RegistrationStatus,
)
from app.core.query import pagination_bounds, parse_sort
from app.models.event import Event
from app.models.registration import Registration
from app.models.user import User

REGISTRATION_SORT_FIELDS = {"registered_at", "checked_in_at"}
REGISTRATION_DEFAULT_SORT = ["-registered_at"]
MY_REGISTRATION_SORT_FIELDS = {"registered_at"}
MY_REGISTRATION_DEFAULT_SORT = ["-registered_at"]


def _user_keyword_condition(q: str) -> ColumnElement[bool]:
    """用户名/显示名模糊匹配；名单与导出共用同一条件（03 §6.10）。"""
    pattern = f"%{q}%"
    subquery = select(User.id).where(
        or_(User.username.ilike(pattern), User.display_name.ilike(pattern))
    )
    return Registration.user_id.in_(subquery)


def _order_by(sort: str | None) -> list[Any]:
    order_by: list[Any] = []
    for field_name, descending in parse_sort(
        sort, REGISTRATION_SORT_FIELDS, REGISTRATION_DEFAULT_SORT
    ):
        column = getattr(Registration, field_name)
        if descending:
            order_by.append(column.desc().nulls_first())
        else:
            order_by.append(column.asc().nulls_last())
    order_by.append(Registration.id.asc())
    return order_by


class SqlRegistrationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(
        self, registration_id: UUID, *, for_update: bool = False
    ) -> Registration | None:
        stmt = select(Registration).where(Registration.id == registration_id)
        if for_update:
            stmt = stmt.with_for_update()
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_for_event_user(
        self, event_id: UUID, user_id: UUID, *, for_update: bool = False
    ) -> Registration | None:
        stmt = select(Registration).where(
            Registration.event_id == event_id,
            Registration.user_id == user_id,
        )
        if for_update:
            stmt = stmt.with_for_update()
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def list(
        self,
        *,
        event_id: UUID,
        statuses: Sequence[RegistrationStatus],
        q: str | None,
        page: int,
        page_size: int,
        sort: str | None,
    ) -> tuple[Sequence[Registration], int]:
        conditions: list[ColumnElement[bool]] = [
            Registration.event_id == event_id,
            Registration.status.in_(statuses),
        ]
        if q:
            conditions.append(_user_keyword_condition(q))

        total = (
            await self._session.execute(
                select(func.count()).select_from(Registration).where(*conditions)
            )
        ).scalar_one()

        limit, offset = pagination_bounds(page, page_size)
        rows = (
            await self._session.execute(
                select(Registration)
                .where(*conditions)
                .order_by(*_order_by(sort))
                .offset(offset)
                .limit(limit)
            )
        ).scalars().all()
        return rows, total

    async def list_for_export(
        self,
        *,
        event_id: UUID,
        statuses: Sequence[RegistrationStatus],
        q: str | None,
    ) -> Sequence[Registration]:
        conditions: list[ColumnElement[bool]] = [
            Registration.event_id == event_id,
            Registration.status.in_(statuses),
        ]
        if q:
            conditions.append(_user_keyword_condition(q))
        stmt = (
            select(Registration)
            .where(*conditions)
            .order_by(Registration.registered_at.asc(), Registration.id.asc())
        )
        return (await self._session.execute(stmt)).scalars().all()

    async def list_for_user(
        self,
        *,
        user_id: UUID,
        status: RegistrationStatus | None,
        event_status: EventStatus | None,
        page: int,
        page_size: int,
        sort: str | None,
    ) -> tuple[Sequence[Registration], int]:
        conditions: list[ColumnElement[bool]] = [
            Registration.user_id == user_id,
            Event.deleted_at.is_(None),
            # 草稿活动不可见（03 #27）。
            Event.status != EventStatus.DRAFT,
        ]
        if status is not None:
            conditions.append(Registration.status == status)
        if event_status is not None:
            conditions.append(Event.status == event_status)

        base = select(Registration).join(Event, Registration.event_id == Event.id)
        total = (
            await self._session.execute(
                select(func.count())
                .select_from(Registration)
                .join(Event, Registration.event_id == Event.id)
                .where(*conditions)
            )
        ).scalar_one()

        order_by: list[Any] = []
        for field_name, descending in parse_sort(
            sort, MY_REGISTRATION_SORT_FIELDS, MY_REGISTRATION_DEFAULT_SORT
        ):
            column = getattr(Registration, field_name)
            if descending:
                order_by.append(column.desc().nulls_first())
            else:
                order_by.append(column.asc().nulls_last())
        order_by.append(Registration.id.asc())

        limit, offset = pagination_bounds(page, page_size)
        rows = (
            await self._session.execute(
                base.where(*conditions).order_by(*order_by).offset(offset).limit(limit)
            )
        ).scalars().all()
        return rows, total

    async def active_count(self, event_id: UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(Registration)
            .where(
                Registration.event_id == event_id,
                Registration.status.in_(ACTIVE_REGISTRATION_STATUSES),
            )
        )
        return (await self._session.execute(stmt)).scalar_one()

    async def counts_by_status(
        self, event_id: UUID
    ) -> dict[RegistrationStatus, int]:
        stmt = (
            select(Registration.status, func.count())
            .where(Registration.event_id == event_id)
            .group_by(Registration.status)
        )
        rows = (await self._session.execute(stmt)).all()
        return {row[0]: row[1] for row in rows}

    async def add(self, registration: Registration) -> None:
        self._session.add(registration)

    async def save(self, registration: Registration) -> None:
        self._session.add(registration)
