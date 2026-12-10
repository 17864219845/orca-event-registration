"""仓储协议：service 层依赖这些接口，测试可用内存实现替换。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.core.enums import EventStatus, RegistrationStatus, UserRole, UserStatus
from app.models.audit_log import AuditLog
from app.models.category import Category
from app.models.event import Event
from app.models.registration import Registration
from app.models.user import User


class UserRepository(Protocol):
    async def get(self, user_id: UUID, *, include_deleted: bool = False) -> User | None: ...

    async def get_by_username(
        self, username: str, *, include_deleted: bool = True
    ) -> User | None: ...

    async def list(
        self,
        *,
        role: UserRole | None,
        status: UserStatus | None,
        q: str | None,
        page: int,
        page_size: int,
        sort: str | None,
    ) -> tuple[Sequence[User], int]: ...

    async def add(self, user: User) -> None: ...

    async def save(self, user: User) -> None: ...

    async def username_taken(self, username: str) -> bool: ...

    async def email_taken(self, email: str, *, exclude_id: UUID | None = None) -> bool: ...

    async def lock_active_admins(self) -> Sequence[User]: ...

    async def event_count(self, user_id: UUID) -> int: ...

    async def active_registration_count(self, user_id: UUID) -> int: ...


class CategoryRepository(Protocol):
    async def get(self, category_id: UUID) -> Category | None: ...

    async def lock(self, category_id: UUID) -> Category | None: ...

    async def list(
        self,
        *,
        include_inactive: bool,
        q: str | None,
        page: int,
        page_size: int,
        sort: str | None,
    ) -> tuple[Sequence[Category], int]: ...

    async def add(self, category: Category) -> None: ...

    async def save(self, category: Category) -> None: ...

    async def name_taken(self, name: str, *, exclude_id: UUID | None = None) -> bool: ...

    async def event_reference_count(self, category_id: UUID) -> int: ...


class AuditRepository(Protocol):
    async def add(self, log: AuditLog) -> None: ...

    async def get(self, log_id: UUID) -> AuditLog | None: ...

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
    ) -> tuple[Sequence[AuditLog], int]: ...


class EventRepository(Protocol):
    async def now(self) -> datetime: ...

    async def get(
        self,
        event_id: UUID,
        *,
        include_deleted: bool = False,
        for_update: bool = False,
    ) -> Event | None: ...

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
    ) -> tuple[Sequence[Event], int]: ...

    async def add(self, event: Event) -> None: ...

    async def save(self, event: Event) -> None: ...

    async def active_counts(self, event_ids: Sequence[UUID]) -> dict[UUID, int]: ...

    async def get_user_registration(
        self, event_id: UUID, user_id: UUID
    ) -> Registration | None: ...


class RegistrationRepository(Protocol):
    async def get(
        self, registration_id: UUID, *, for_update: bool = False
    ) -> Registration | None: ...

    async def get_for_event_user(
        self, event_id: UUID, user_id: UUID, *, for_update: bool = False
    ) -> Registration | None: ...

    async def list(
        self,
        *,
        event_id: UUID,
        statuses: Sequence[RegistrationStatus],
        q: str | None,
        page: int,
        page_size: int,
        sort: str | None,
    ) -> tuple[Sequence[Registration], int]: ...

    async def list_for_export(
        self,
        *,
        event_id: UUID,
        statuses: Sequence[RegistrationStatus],
        q: str | None,
    ) -> Sequence[Registration]: ...

    async def list_for_user(
        self,
        *,
        user_id: UUID,
        status: RegistrationStatus | None,
        event_status: EventStatus | None,
        page: int,
        page_size: int,
        sort: str | None,
    ) -> tuple[Sequence[Registration], int]: ...

    async def active_count(self, event_id: UUID) -> int: ...

    async def counts_by_status(self, event_id: UUID) -> dict[RegistrationStatus, int]: ...

    async def add(self, registration: Registration) -> None: ...

    async def save(self, registration: Registration) -> None: ...


class UnitOfWork(Protocol):
    users: UserRepository
    categories: CategoryRepository
    audits: AuditRepository
    events: EventRepository
    registrations: RegistrationRepository

    async def commit(self) -> None: ...

    async def rollback(self) -> None: ...
