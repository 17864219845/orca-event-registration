"""报名/审计模块测试基建（复用 events 支持与共享种子）。

在 ``tests/test_events_support.py`` 的内存 events/registrations 字典上补齐
报名仓储与审计查询仓储，并提供与 SQL 仓储同构的内存实现；通过替换
``get_uow``、``get_session`` 与 ``get_audit_session_factory`` 让报名接口与
导出审计的独立事务都不依赖 PostgreSQL。
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import httpx
import pytest

from app.api.deps import get_audit_session_factory, get_export_limiter, get_session, get_uow
from app.core.enums import EventStatus, RegistrationStatus
from app.core.query import pagination_bounds, parse_sort
from app.main import create_app
from app.models.audit_log import AuditLog
from app.models.event import Event
from app.models.registration import Registration
from tests.fakes import (
    FakeAuditRepository,
    FakeCategoryRepository,
    FakeStore,
    FakeUserRepository,
)
from tests.test_events_support import (
    FakeEventRepository,
    add_registration,
    make_event,
    make_registration,  # noqa: F401  测试模块从本文件复用该工厂
)

REGISTRATION_SORT_FIELDS = {"registered_at", "checked_in_at"}
REGISTRATION_DEFAULT_SORT = ["-registered_at"]
MY_REGISTRATION_SORT_FIELDS = {"registered_at"}
MY_REGISTRATION_DEFAULT_SORT = ["-registered_at"]


def _sorted(rows: list[Any], sort: str | None, allowed: set[str], default: list[str]):
    rows.sort(key=lambda row: row.id)  # 稳定排序的最终 tie-breaker
    for field_name, descending in reversed(parse_sort(sort, allowed, default)):
        rows.sort(
            key=lambda row, name=field_name: (
                getattr(row, name) is None,
                getattr(row, name),
            ),
            reverse=descending,
        )
    return rows


class FakeRegistrationRepository:
    def __init__(self, uow: RegistrationFakeUnitOfWork) -> None:
        self._uow = uow
        self._store = uow.store

    def _user(self, record: Registration):
        return self._store.users.get(record.user_id)  # type: ignore[attr-defined]

    async def get(
        self, registration_id: UUID, *, for_update: bool = False
    ) -> Registration | None:
        return self._store.registrations.get(registration_id)  # type: ignore[attr-defined]

    async def get_for_event_user(
        self, event_id: UUID, user_id: UUID, *, for_update: bool = False
    ) -> Registration | None:
        for record in self._store.registrations.values():  # type: ignore[attr-defined]
            if record.event_id == event_id and record.user_id == user_id:
                return record
        return None

    def _filtered(
        self,
        *,
        event_id: UUID,
        statuses: Sequence[RegistrationStatus],
        q: str | None,
    ) -> list[Registration]:
        rows = [
            record
            for record in self._store.registrations.values()  # type: ignore[attr-defined]
            if record.event_id == event_id and record.status in statuses
        ]
        if q:
            needle = q.lower()
            rows = [
                record
                for record in rows
                if self._user(record) is not None
                and (
                    needle in self._user(record).username.lower()
                    or needle in self._user(record).display_name.lower()
                )
            ]
        return rows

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
        rows = _sorted(
            self._filtered(event_id=event_id, statuses=statuses, q=q),
            sort,
            REGISTRATION_SORT_FIELDS,
            REGISTRATION_DEFAULT_SORT,
        )
        total = len(rows)
        limit, offset = pagination_bounds(page, page_size)
        return rows[offset : offset + limit], total

    async def list_for_export(
        self,
        *,
        event_id: UUID,
        statuses: Sequence[RegistrationStatus],
        q: str | None,
    ) -> Sequence[Registration]:
        rows = self._filtered(event_id=event_id, statuses=statuses, q=q)
        return sorted(rows, key=lambda record: (record.registered_at, record.id))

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
        rows: list[Registration] = []
        for record in self._store.registrations.values():  # type: ignore[attr-defined]
            if record.user_id != user_id:
                continue
            event = self._store.events.get(record.event_id)  # type: ignore[attr-defined]
            if event is None or event.deleted_at is not None:
                continue
            if event.status == EventStatus.DRAFT:
                continue
            if status is not None and record.status != status:
                continue
            if event_status is not None and event.status != event_status:
                continue
            rows.append(record)
        rows = _sorted(
            rows,
            sort,
            MY_REGISTRATION_SORT_FIELDS,
            MY_REGISTRATION_DEFAULT_SORT,
        )
        total = len(rows)
        limit, offset = pagination_bounds(page, page_size)
        return rows[offset : offset + limit], total

    async def active_count(self, event_id: UUID) -> int:
        return sum(
            1
            for record in self._store.registrations.values()  # type: ignore[attr-defined]
            if record.event_id == event_id
            and record.status
            in (RegistrationStatus.REGISTERED, RegistrationStatus.CHECKED_IN)
        )

    async def counts_by_status(
        self, event_id: UUID
    ) -> dict[RegistrationStatus, int]:
        counts: dict[RegistrationStatus, int] = {}
        for record in self._store.registrations.values():  # type: ignore[attr-defined]
            if record.event_id != event_id:
                continue
            counts[record.status] = counts.get(record.status, 0) + 1
        return counts

    async def add(self, registration: Registration) -> None:
        self._store.registrations[registration.id] = registration  # type: ignore[attr-defined]

    async def save(self, registration: Registration) -> None:
        self._store.registrations[registration.id] = registration  # type: ignore[attr-defined]


class FakeAuditQueryRepository(FakeAuditRepository):
    """在只追加写入端之上补充查询（#28）。"""

    def __init__(self, uow: RegistrationFakeUnitOfWork) -> None:
        super().__init__(uow)  # type: ignore[arg-type]
        self._store = uow.store
        self._uow = uow

    async def get(self, log_id: UUID) -> AuditLog | None:
        for log in self._store.audit_logs:
            if log.id == log_id:
                return log
        return None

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
        rows = list(self._store.audit_logs)
        if q:
            needle = q.lower()
            rows = [
                log
                for log in rows
                if self._actor_matches(log, needle)
            ]
        if actor_id is not None:
            rows = [log for log in rows if log.actor_id == actor_id]
        if action is not None:
            rows = [log for log in rows if log.action == action]
        if resource_type is not None:
            rows = [log for log in rows if log.resource_type == resource_type]
        if resource_id is not None:
            rows = [log for log in rows if log.resource_id == resource_id]
        if request_id is not None:
            rows = [log for log in rows if log.request_id == request_id]
        if created_from is not None:
            rows = [
                log for log in rows if log.created_at >= created_from
            ]
        if created_to is not None:
            rows = [
                log for log in rows if log.created_at <= created_to
            ]

        rows = _sorted(
            rows,
            sort,
            {"created_at"},
            ["-created_at"],
        )
        total = len(rows)
        limit, offset = pagination_bounds(page, page_size)
        return rows[offset : offset + limit], total

    def _actor_matches(self, log: AuditLog, needle: str) -> bool:
        if log.actor_id is None:
            return False
        actor = self._store.users.get(log.actor_id)
        if actor is None:
            return False
        return needle in actor.username.lower() or needle in actor.display_name.lower()


class RegistrationFakeUnitOfWork:
    """与 SqlUnitOfWork 同接口；审计在 commit 后落库，rollback 丢弃。"""

    def __init__(self, store: FakeStore) -> None:
        self.store = store
        self.pending_audits: list[AuditLog] = []
        self.commit_calls = 0
        self.users = FakeUserRepository(self)  # type: ignore[arg-type]
        self.categories = FakeCategoryRepository(self)  # type: ignore[arg-type]
        self.events = FakeEventRepository(self)  # type: ignore[arg-type]
        self.registrations = FakeRegistrationRepository(self)
        self.audits = FakeAuditQueryRepository(self)

    async def commit(self) -> None:
        self.store.audit_logs.extend(self.pending_audits)
        self.pending_audits.clear()
        self.commit_calls += 1

    async def rollback(self) -> None:
        self.pending_audits.clear()


class _FakeExportSession:
    def __init__(self, sink: list[AuditLog]) -> None:
        self._sink = sink
        self.added: list[AuditLog] = []
        self.committed = False
        self.rolled_back = False

    def add(self, log: AuditLog) -> None:
        self.added.append(log)

    async def commit(self) -> None:
        self.committed = True
        self._sink.extend(self.added)

    async def rollback(self) -> None:
        self.rolled_back = True

    async def __aenter__(self) -> _FakeExportSession:
        return self

    async def __aexit__(self, *exc_info: Any) -> bool:
        return False


class FakeExportSessionFactory:
    """喂给 audit.record_independent 的独立事务工厂。"""

    def __init__(self, store: FakeStore) -> None:
        self.store = store
        self.sessions: list[_FakeExportSession] = []

    def __call__(self) -> _FakeExportSession:
        session = _FakeExportSession(self.store.audit_logs)
        self.sessions.append(session)
        return session


@pytest.fixture
def registration_store(store: FakeStore) -> FakeStore:
    store.events = {}  # type: ignore[attr-defined]
    store.registrations = {}  # type: ignore[attr-defined]
    return store


@pytest.fixture
def registration_uow(registration_store: FakeStore) -> RegistrationFakeUnitOfWork:
    return RegistrationFakeUnitOfWork(registration_store)


@pytest.fixture
def export_session_factory(
    registration_store: FakeStore,
) -> FakeExportSessionFactory:
    return FakeExportSessionFactory(registration_store)


@pytest.fixture
def application(
    registration_uow: RegistrationFakeUnitOfWork,
    export_session_factory: FakeExportSessionFactory,
    fake_session: Any,
):
    get_export_limiter().clear()
    app = create_app()
    app.dependency_overrides[get_uow] = lambda: registration_uow
    app.dependency_overrides[get_session] = lambda: fake_session
    app.dependency_overrides[get_audit_session_factory] = (
        lambda: export_session_factory
    )
    return app


@pytest.fixture
async def client(application: Any) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=application)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver"
    ) as http_client:
        yield http_client


def make_published_event(
    store: FakeStore,
    *,
    category: Any,
    organizer: Any,
    capacity: int = 50,
    **overrides: Any,
) -> Event:
    event = make_event(
        category=category,
        organizer=organizer,
        status=EventStatus.PUBLISHED,
        capacity=capacity,
        **overrides,
    )
    store.events[event.id] = event  # type: ignore[attr-defined]
    return event


def put_registration(store: FakeStore, registration: Registration) -> Registration:
    add_registration(store, registration)
    return registration


def utc(*args: int) -> datetime:
    return datetime(*args, tzinfo=UTC)
