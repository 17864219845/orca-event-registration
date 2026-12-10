"""categories 仓储。"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.query import pagination_bounds, parse_sort
from app.models.category import Category
from app.models.event import Event

CATEGORY_SORT_FIELDS = {"sort_order", "created_at", "name"}
CATEGORY_DEFAULT_SORT = ["sort_order", "created_at"]


class SqlCategoryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, category_id: UUID) -> Category | None:
        stmt = select(Category).where(
            Category.id == category_id, Category.deleted_at.is_(None)
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def lock(self, category_id: UUID) -> Category | None:
        """删除前锁定分类行，配合活动引用检查避免并发（02 §5.2）。"""
        stmt = (
            select(Category)
            .where(Category.id == category_id, Category.deleted_at.is_(None))
            .with_for_update()
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def list(
        self,
        *,
        include_inactive: bool,
        q: str | None,
        page: int,
        page_size: int,
        sort: str | None,
    ) -> tuple[Sequence[Category], int]:
        conditions: list[ColumnElement[bool]] = [Category.deleted_at.is_(None)]
        if not include_inactive:
            conditions.append(Category.is_active.is_(True))
        if q:
            conditions.append(Category.name.ilike(f"%{q}%"))

        total = (
            await self._session.execute(
                select(func.count()).select_from(Category).where(*conditions)
            )
        ).scalar_one()

        order_by = []
        for field_name, descending in parse_sort(
            sort, CATEGORY_SORT_FIELDS, CATEGORY_DEFAULT_SORT
        ):
            column = getattr(Category, field_name)
            if descending:
                order_by.append(column.desc().nulls_first())
            else:
                order_by.append(column.asc().nulls_last())
        order_by.append(Category.id.asc())

        limit, offset = pagination_bounds(page, page_size)
        rows = (
            await self._session.execute(
                select(Category)
                .where(*conditions)
                .order_by(*order_by)
                .offset(offset)
                .limit(limit)
            )
        ).scalars().all()
        return rows, total

    async def add(self, category: Category) -> None:
        self._session.add(category)

    async def save(self, category: Category) -> None:
        self._session.add(category)

    async def name_taken(self, name: str, *, exclude_id: UUID | None = None) -> bool:
        conditions = [Category.name == name, Category.deleted_at.is_(None)]
        if exclude_id is not None:
            conditions.append(Category.id != exclude_id)
        stmt = select(func.count()).select_from(Category).where(*conditions)
        return (await self._session.execute(stmt)).scalar_one() > 0

    async def event_reference_count(self, category_id: UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(Event)
            .where(Event.category_id == category_id, Event.deleted_at.is_(None))
        )
        return (await self._session.execute(stmt)).scalar_one()
