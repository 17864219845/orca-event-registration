"""活动模块测试基建（events 专属，不修改共享的 tests/fakes.py 与 conftest.py）。

在共享 ``FakeStore`` 上附加 ``events`` / ``registrations`` 两个字典，并提供与
SQL 仓储同构的内存 events 仓储；通过本模块导出的 ``client``/``application``
夹具替换默认依赖，使活动测试复用既有用户/分类种子与审计断言方式。
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest

from app.api.deps import get_session, get_uow
from app.core.enums import (
    ACTIVE_REGISTRATION_STATUSES,
    EventStatus,
    RegistrationStatus,
    UserRole,
)
from app.core.query import pagination_bounds, parse_sort
from app.main import create_app
from app.models.event import Event
from app.models.registration import Registration
from app.models.user import User
from tests.fakes import (
    FakeAuditRepository,
    FakeCategoryRepository,
    FakeStore,
    FakeUserRepository,
)

EVENT_SORT_FIELDS = {"start_at", "created_at", "title"}
EVENT_DEFAULT_SORT = ["start_at"]


def _sort_value(value: Any) -> tuple[bool, Any]:
    return (value is None, value)


class FakeEventRepository:
    def __init__(self, uow: EventFakeUnitOfWork) -> None:
        self._uow = uow
        self._store = uow.store

    async def now(self) -> datetime:
        return datetime.now(UTC)

    async def get(
        self,
        event_id: UUID,
        *,
        include_deleted: bool = False,
        for_update: bool = False,
    ) -> Event | None:
        event: Event | None = self._store.events.get(event_id)  # type: ignore[attr-defined]
        if event is None:
            return None
        if not include_deleted and event.deleted_at is not None:
            return None
        return event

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
        rows = [
            event
            for event in self._store.events.values()  # type: ignore[attr-defined]
            if event.deleted_at is None
        ]

        if role == UserRole.ORGANIZER:
            rows = [
                event
                for event in rows
                if event.status in (EventStatus.PUBLISHED, EventStatus.FINISHED)
                or event.organizer_id == actor_id
            ]
        elif role != UserRole.ADMIN:
            rows = [
                event
                for event in rows
                if event.status in (EventStatus.PUBLISHED, EventStatus.FINISHED)
            ]

        if q:
            needle = q.lower()
            rows = [event for event in rows if needle in event.title.lower()]
        if category_id is not None:
            rows = [event for event in rows if event.category_id == category_id]
        if status is not None:
            rows = [event for event in rows if event.status == status]
        if start_from is not None:
            rows = [event for event in rows if event.start_at >= start_from]
        if start_to is not None:
            rows = [event for event in rows if event.start_at < start_to]
        if mine:
            rows = [event for event in rows if event.organizer_id == actor_id]

        rows.sort(key=lambda event: event.id)  # 稳定排序的最终 tie-breaker
        spec = parse_sort(sort, EVENT_SORT_FIELDS, EVENT_DEFAULT_SORT)
        for field_name, descending in reversed(spec):
            rows.sort(
                key=lambda event, name=field_name: _sort_value(getattr(event, name)),
                reverse=descending,
            )
        total = len(rows)
        limit, offset = pagination_bounds(page, page_size)
        return rows[offset : offset + limit], total

    async def add(self, event: Event) -> None:
        self._store.events[event.id] = event  # type: ignore[attr-defined]

    async def save(self, event: Event) -> None:
        self._store.events[event.id] = event  # type: ignore[attr-defined]

    async def active_counts(self, event_ids: Sequence[UUID]) -> dict[UUID, int]:
        wanted = set(event_ids)
        counts: dict[UUID, int] = {}
        for registration in self._store.registrations.values():  # type: ignore[attr-defined]
            if (
                registration.event_id in wanted
                and registration.status in ACTIVE_REGISTRATION_STATUSES
            ):
                counts[registration.event_id] = counts.get(registration.event_id, 0) + 1
        return counts

    async def get_user_registration(
        self, event_id: UUID, user_id: UUID
    ) -> Registration | None:
        for registration in self._store.registrations.values():  # type: ignore[attr-defined]
            if registration.event_id == event_id and registration.user_id == user_id:
                return registration
        return None


class EventFakeUnitOfWork:
    """与 SqlUnitOfWork 同接口；审计在 commit 后落库，rollback 丢弃。"""

    def __init__(self, store: FakeStore) -> None:
        self.store = store
        self.pending_audits: list[Any] = []
        self.commit_calls = 0
        self.users = FakeUserRepository(self)  # type: ignore[arg-type]
        self.categories = FakeCategoryRepository(self)  # type: ignore[arg-type]
        self.audits = FakeAuditRepository(self)  # type: ignore[arg-type]
        self.events = FakeEventRepository(self)

    async def commit(self) -> None:
        self.store.audit_logs.extend(self.pending_audits)
        self.pending_audits.clear()
        self.commit_calls += 1

    async def rollback(self) -> None:
        self.pending_audits.clear()


def make_event(
    *,
    category: Any,
    organizer: User,
    status: EventStatus = EventStatus.DRAFT,
    title: str = "测试活动",
    description: str | None = None,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    registration_deadline: datetime | None = None,
    location: str = "总部大楼 3 层多功能厅",
    capacity: int = 50,
    cancel_reason: str | None = None,
    deleted_at: datetime | None = None,
) -> Event:
    now = datetime.now(UTC)
    start_at = start_at or (now + timedelta(days=7))
    end_at = end_at or (start_at + timedelta(hours=2))
    registration_deadline = registration_deadline or (start_at - timedelta(days=1))
    published_at = now if status in (EventStatus.PUBLISHED, EventStatus.FINISHED) else None
    cancelled_at = now if status == EventStatus.CANCELLED else None
    finished_at = now if status == EventStatus.FINISHED else None
    if status == EventStatus.CANCELLED and cancel_reason is None:
        cancel_reason = "场地临时检修"
    return Event(
        id=uuid4(),
        category_id=category.id,
        organizer_id=organizer.id,
        title=title,
        description=description,
        status=status,
        start_at=start_at,
        end_at=end_at,
        location=location,
        capacity=capacity,
        registration_deadline=registration_deadline,
        published_at=published_at,
        cancelled_at=cancelled_at,
        finished_at=finished_at,
        cancel_reason=cancel_reason,
        created_at=now,
        updated_at=now,
        deleted_at=deleted_at,
        category=category,
        organizer=organizer,
        registrations=[],
    )


def make_registration(
    *,
    event: Event,
    user: User,
    status: RegistrationStatus = RegistrationStatus.REGISTERED,
    checked_in_by: User | None = None,
    registered_at: datetime | None = None,
) -> Registration:
    now = datetime.now(UTC)
    if status == RegistrationStatus.CHECKED_IN and checked_in_by is None:
        checked_in_by = event.organizer
    return Registration(
        id=uuid4(),
        event_id=event.id,
        user_id=user.id,
        status=status,
        registered_at=registered_at or now,
        cancelled_at=now if status == RegistrationStatus.CANCELLED else None,
        checked_in_at=now if status == RegistrationStatus.CHECKED_IN else None,
        checked_in_by=checked_in_by.id if checked_in_by is not None else None,
        created_at=now,
        updated_at=now,
        user=user,
        checked_in_by_user=checked_in_by,
    )


def add_registration(store: FakeStore, registration: Registration) -> None:
    store.registrations[registration.id] = registration  # type: ignore[attr-defined]


@pytest.fixture
def event_store(store: FakeStore) -> FakeStore:
    store.events = {}  # type: ignore[attr-defined]
    store.registrations = {}  # type: ignore[attr-defined]
    return store


@pytest.fixture
def event_uow(event_store: FakeStore) -> EventFakeUnitOfWork:
    return EventFakeUnitOfWork(event_store)


@pytest.fixture
def application(event_uow: EventFakeUnitOfWork, fake_session: Any):
    app = create_app()
    app.dependency_overrides[get_uow] = lambda: event_uow
    app.dependency_overrides[get_session] = lambda: fake_session
    return app


@pytest.fixture
async def client(application: Any) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=application)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver"
    ) as http_client:
        yield http_client
