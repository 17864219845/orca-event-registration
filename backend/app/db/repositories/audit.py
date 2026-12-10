"""audit_logs 仓储：追加写入 + 管理员查询；不提供更新/删除（02 §5.5）。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.query import pagination_bounds, parse_sort
from app.models.audit_log import AuditLog
from app.models.user import User

AUDIT_SORT_FIELDS = {"created_at"}
AUDIT_DEFAULT_SORT = ["-created_at"]


class SqlAuditRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, log: AuditLog) -> None:
        self._session.add(log)

    async def get(self, log_id: UUID) -> AuditLog | None:
        stmt = select(AuditLog).where(AuditLog.id == log_id)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def list(
        self,
        *,
        q: str | None,
        actor_id: UUID | None,
        action: str | None,
        resource_type: str | None,
        resource_id: UUID | None,
        request_id: str | None,
        created_from: datetime | None,
        created_to: datetime | None,
        page: int,
        page_size: int,
        sort: str | None,
    ) -> tuple[Sequence[AuditLog], int]:
        conditions: list[ColumnElement[bool]] = []
        if q:
            pattern = f"%{q}%"
            actor_subquery = select(User.id).where(
                or_(User.username.ilike(pattern), User.display_name.ilike(pattern))
            )
            conditions.append(AuditLog.actor_id.in_(actor_subquery))
        if actor_id is not None:
            conditions.append(AuditLog.actor_id == actor_id)
        if action is not None:
            conditions.append(AuditLog.action == action)
        if resource_type is not None:
            conditions.append(AuditLog.resource_type == resource_type)
        if resource_id is not None:
            conditions.append(AuditLog.resource_id == resource_id)
        if request_id is not None:
            conditions.append(AuditLog.request_id == request_id)
        if created_from is not None:
            conditions.append(AuditLog.created_at >= created_from)
        if created_to is not None:
            conditions.append(AuditLog.created_at <= created_to)

        total = (
            await self._session.execute(
                select(func.count()).select_from(AuditLog).where(*conditions)
            )
        ).scalar_one()

        order_by: list[Any] = []
        for field_name, descending in parse_sort(
            sort, AUDIT_SORT_FIELDS, AUDIT_DEFAULT_SORT
        ):
            column = getattr(AuditLog, field_name)
            if descending:
                order_by.append(column.desc().nulls_first())
            else:
                order_by.append(column.asc().nulls_last())
        order_by.append(AuditLog.id.asc())

        limit, offset = pagination_bounds(page, page_size)
        rows = (
            await self._session.execute(
                select(AuditLog)
                .where(*conditions)
                .order_by(*order_by)
                .offset(offset)
                .limit(limit)
            )
        ).scalars().all()
        return rows, total
