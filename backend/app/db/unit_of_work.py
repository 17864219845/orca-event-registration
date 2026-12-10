"""SQL 事务单元：service 层通过它提交/回滚。"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.repositories.audit import SqlAuditRepository
from app.db.repositories.categories import SqlCategoryRepository
from app.db.repositories.event_repo import SqlEventRepository
from app.db.repositories.protocols import (
    AuditRepository,
    CategoryRepository,
    EventRepository,
    RegistrationRepository,
    UserRepository,
)
from app.db.repositories.registration_repo import SqlRegistrationRepository
from app.db.repositories.users import SqlUserRepository


class SqlUnitOfWork:
    users: UserRepository
    categories: CategoryRepository
    audits: AuditRepository
    events: EventRepository
    registrations: RegistrationRepository

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = SqlUserRepository(session)
        self.categories = SqlCategoryRepository(session)
        self.audits = SqlAuditRepository(session)
        self.events = SqlEventRepository(session)
        self.registrations = SqlRegistrationRepository(session)

    async def commit(self) -> None:
        await self.session.commit()

    async def rollback(self) -> None:
        await self.session.rollback()
