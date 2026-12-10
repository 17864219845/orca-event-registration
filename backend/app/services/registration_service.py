"""报名服务：报名/取消/我的报名、名单/签到/统计与 CSV 导出。

状态机与锁顺序（02 §6.2）：写操作先锁活动行、再锁报名行；所有写操作在同一
事务内调用 :func:`app.core.audit.record` 写审计后再 ``commit``。导出在开始
流式响应前用独立事务写 ``registration.export``（03 §9.3 例外）。
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterator, Sequence
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import audit
from app.core.enums import (
    AuditAction,
    EventStatus,
    RegistrationStatus,
    RegistrationStatusAlias,
    ResourceType,
    UserRole,
)
from app.core.errors import ApiError, ErrorCode
from app.core.principal import Principal
from app.db.repositories.protocols import UnitOfWork
from app.models.event import Event
from app.models.registration import Registration
from app.schemas.common import SHANGHAI_TZ
from app.schemas.event import UserSummary
from app.schemas.registration import (
    EventStatsOut,
    MyEventRef,
    MyRegistrationOut,
    RegistrationOut,
)

CSV_HEADER = (
    "序号",
    "用户名",
    "显示名",
    "报名状态",
    "报名时间",
    "签到时间",
    "签到人",
)
STATUS_LABELS: dict[RegistrationStatus, str] = {
    RegistrationStatus.REGISTERED: "已报名",
    RegistrationStatus.CHECKED_IN: "已签到",
    RegistrationStatus.CANCELLED: "已取消",
}
_FORMULA_PREFIXES = ("=", "+", "-", "@")


def expand_status_alias(
    alias: RegistrationStatusAlias,
) -> list[RegistrationStatus]:
    """把查询别名展开为数据库枚举值（02 §3.4）。"""
    if alias == RegistrationStatusAlias.ACTIVE:
        return [RegistrationStatus.REGISTERED, RegistrationStatus.CHECKED_IN]
    if alias == RegistrationStatusAlias.ALL:
        return [
            RegistrationStatus.REGISTERED,
            RegistrationStatus.CHECKED_IN,
            RegistrationStatus.CANCELLED,
        ]
    return [RegistrationStatus(alias.value)]


def _format_datetime(value: datetime | None) -> str:
    if value is None:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=SHANGHAI_TZ)
    return value.astimezone(SHANGHAI_TZ).strftime("%Y-%m-%d %H:%M")


def _safe_cell(value: str) -> str:
    """CSV 公式注入防护：以 = + - @ 开头的值前置单引号（03 §6.10）。"""
    return f"'{value}" if value.startswith(_FORMULA_PREFIXES) else value


def _csv_line(values: Sequence[str]) -> bytes:
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\r\n").writerow(values)
    return buffer.getvalue().encode("utf-8")


class RegistrationService:
    def __init__(
        self,
        uow: UnitOfWork,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
    ) -> None:
        self._uow = uow
        self._session_factory = session_factory

    # ------------------------------------------------------------------ 报名

    async def register(
        self, event_id: UUID, actor: Principal
    ) -> tuple[RegistrationOut, bool]:
        """报名；返回 (DTO, 是否新建)。新建 201，重新激活 200（03 #24）。"""
        event = await self._uow.events.get(event_id, for_update=True)
        if event is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "活动不存在")

        await self._ensure_event_visible_for_registration(event, actor)
        if event.status != EventStatus.PUBLISHED:
            raise ApiError(409, ErrorCode.EVENT_NOT_PUBLISHED)

        now = await self._uow.events.now()
        if now >= event.start_at or now >= event.registration_deadline:
            raise ApiError(409, ErrorCode.REGISTRATION_CLOSED)

        existing = await self._uow.registrations.get_for_event_user(
            event_id, actor.id, for_update=True
        )
        if existing is not None and existing.status in (
            RegistrationStatus.REGISTERED,
            RegistrationStatus.CHECKED_IN,
        ):
            raise ApiError(
                409,
                ErrorCode.REGISTRATION_DUPLICATED,
                details={"registration_id": str(existing.id)},
            )

        await self._check_capacity(event)

        if existing is not None:
            # 取消后重新报名：复用原记录，id 与 created_at 不变（02 §5.4）。
            existing.status = RegistrationStatus.REGISTERED
            existing.cancelled_at = None
            existing.checked_in_at = None
            existing.checked_in_by = None
            existing.checked_in_by_user = None
            existing.registered_at = now
            existing.updated_at = now
            await self._uow.registrations.save(existing)
            await self._record_create(event, existing, actor, reactivated=True)
            await self._uow.commit()
            return await self._registration_out(existing), False

        user = await self._uow.users.get(actor.id, include_deleted=True)
        if user is None:
            raise ApiError(401, ErrorCode.AUTH_TOKEN_INVALID)

        registration = Registration(
            id=uuid4(),
            event_id=event.id,
            user_id=actor.id,
            status=RegistrationStatus.REGISTERED,
            registered_at=now,
            cancelled_at=None,
            checked_in_at=None,
            checked_in_by=None,
            created_at=now,
            updated_at=now,
            user=user,
            checked_in_by_user=None,
        )
        await self._uow.registrations.add(registration)
        await self._record_create(event, registration, actor, reactivated=False)
        await self._uow.commit()
        return await self._registration_out(registration), True

    async def cancel(
        self, registration_id: UUID, actor: Principal
    ) -> RegistrationOut:
        record = await self._uow.registrations.get(registration_id)
        if record is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "报名记录不存在")
        if actor.role != UserRole.ADMIN and record.user_id != actor.id:
            raise ApiError(403, ErrorCode.FORBIDDEN)

        event = await self._uow.events.get(record.event_id)
        if event is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "活动不存在")
        event = await self._uow.events.get(record.event_id, for_update=True)
        if event is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "活动不存在")
        record = await self._uow.registrations.get(
            registration_id, for_update=True
        )
        if record is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "报名记录不存在")

        if event.status != EventStatus.PUBLISHED:
            raise ApiError(409, ErrorCode.EVENT_NOT_PUBLISHED)
        if record.status != RegistrationStatus.REGISTERED:
            raise ApiError(409, ErrorCode.REGISTRATION_STATUS_INVALID)

        now = await self._uow.events.now()
        if now >= event.start_at:
            raise ApiError(409, ErrorCode.REGISTRATION_CANCEL_CLOSED)

        record.status = RegistrationStatus.CANCELLED
        record.cancelled_at = now
        record.updated_at = now
        await self._uow.registrations.save(record)
        await audit.record(
            self._uow.audits,
            actor_id=actor.id,
            actor_role=actor.role,
            action=AuditAction.REGISTRATION_CANCEL,
            resource_type=ResourceType.REGISTRATION,
            resource_id=record.id,
            summary=f"取消报名 {event.title}",
            detail={
                "event_id": event.id,
                "user_id": record.user_id,
                "status": record.status,
                "cancelled_at": now,
            },
        )
        await self._uow.commit()
        return await self._registration_out(record)

    # ------------------------------------------------------------------ 签到

    async def check_in(
        self, registration_id: UUID, actor: Principal
    ) -> RegistrationOut:
        record = await self._uow.registrations.get(registration_id)
        if record is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "报名记录不存在")
        event = await self._uow.events.get(record.event_id)
        if event is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "活动不存在")
        if actor.role != UserRole.ADMIN and event.organizer_id != actor.id:
            raise ApiError(403, ErrorCode.FORBIDDEN)

        event = await self._uow.events.get(record.event_id, for_update=True)
        if event is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "活动不存在")
        record = await self._uow.registrations.get(
            registration_id, for_update=True
        )
        if record is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "报名记录不存在")

        if event.status != EventStatus.PUBLISHED:
            raise ApiError(409, ErrorCode.EVENT_NOT_PUBLISHED)
        if record.status != RegistrationStatus.REGISTERED:
            raise ApiError(409, ErrorCode.REGISTRATION_STATUS_INVALID)

        now = await self._uow.events.now()
        record.status = RegistrationStatus.CHECKED_IN
        record.checked_in_at = now
        record.checked_in_by = actor.id
        record.checked_in_by_user = await self._uow.users.get(
            actor.id, include_deleted=True
        )
        record.updated_at = now
        await self._uow.registrations.save(record)
        await audit.record(
            self._uow.audits,
            actor_id=actor.id,
            actor_role=actor.role,
            action=AuditAction.REGISTRATION_CHECK_IN,
            resource_type=ResourceType.REGISTRATION,
            resource_id=record.id,
            summary=f"签到 {event.title}",
            detail={
                "event_id": event.id,
                "user_id": record.user_id,
                "status": record.status,
                "checked_in_at": now,
            },
        )
        await self._uow.commit()
        return await self._registration_out(record)

    # ------------------------------------------------------------------ 查询

    async def list_registrations(
        self,
        event_id: UUID,
        actor: Principal,
        *,
        status: RegistrationStatusAlias | None,
        q: str | None,
        page: int,
        page_size: int,
        sort: str | None,
    ) -> tuple[list[RegistrationOut], int]:
        event = await self._get_manageable_event(event_id, actor)
        alias = status or RegistrationStatusAlias.ACTIVE
        records, total = await self._uow.registrations.list(
            event_id=event.id,
            statuses=expand_status_alias(alias),
            q=q,
            page=page,
            page_size=page_size,
            sort=sort,
        )
        data = [await self._registration_out(record) for record in records]
        return data, total

    async def stats(self, event_id: UUID, actor: Principal) -> EventStatsOut:
        event = await self._get_manageable_event(event_id, actor)
        counts = await self._uow.registrations.counts_by_status(event.id)
        registered = counts.get(RegistrationStatus.REGISTERED, 0)
        checked_in = counts.get(RegistrationStatus.CHECKED_IN, 0)
        cancelled = counts.get(RegistrationStatus.CANCELLED, 0)
        active = registered + checked_in
        attendance_rate: float | None
        if event.status == EventStatus.CANCELLED:
            attendance_rate = None
        elif active == 0:
            attendance_rate = 0.0
        else:
            attendance_rate = round(checked_in / active, 3)
        return EventStatsOut(
            capacity=event.capacity,
            active_count=active,
            registered_count=registered,
            checked_in_count=checked_in,
            cancelled_count=cancelled,
            remaining=max(event.capacity - active, 0),
            attendance_rate=attendance_rate,
        )

    async def my_registrations(
        self,
        actor: Principal,
        *,
        status: RegistrationStatus | None,
        event_status: EventStatus | None,
        page: int,
        page_size: int,
        sort: str | None,
    ) -> tuple[list[MyRegistrationOut], int]:
        records, total = await self._uow.registrations.list_for_user(
            user_id=actor.id,
            status=status,
            event_status=event_status,
            page=page,
            page_size=page_size,
            sort=sort,
        )
        data = [await self._my_registration_out(record) for record in records]
        return data, total

    # ------------------------------------------------------------------ 导出

    async def export_registrations(
        self,
        event_id: UUID,
        actor: Principal,
        *,
        status: RegistrationStatusAlias | None,
        q: str | None,
    ) -> tuple[Iterator[bytes], str]:
        """校验权限与筛选、先独立事务写审计，再返回 CSV 流。"""
        event = await self._get_manageable_event(event_id, actor)
        alias = status or RegistrationStatusAlias.ACTIVE
        records = await self._uow.registrations.list_for_export(
            event_id=event.id,
            statuses=expand_status_alias(alias),
            q=q,
        )
        rows = [
            await self._export_row(index, record)
            for index, record in enumerate(records, start=1)
        ]
        await self._audit_export(event, actor, alias, q, len(rows))
        return self._csv_chunks(rows), self._export_filename(event)

    @staticmethod
    def _csv_chunks(rows: Sequence[Sequence[str]]) -> Iterator[bytes]:
        # UTF-8 BOM 保证 Excel 直接打开不乱码（03 §6.10）。
        yield b"\xef\xbb\xbf" + _csv_line(CSV_HEADER)
        for row in rows:
            yield _csv_line(row)

    async def _export_row(
        self, index: int, record: Registration
    ) -> tuple[str, ...]:
        user = await self._record_user(record)
        checked_in_by = await self._checked_in_by_summary(record)
        return (
            str(index),
            _safe_cell(user.username),
            _safe_cell(user.display_name),
            STATUS_LABELS[record.status],
            _format_datetime(record.registered_at),
            _format_datetime(record.checked_in_at),
            _safe_cell(checked_in_by.display_name if checked_in_by else ""),
        )

    def _export_filename(self, event: Event) -> str:
        start_at = event.start_at
        if start_at.tzinfo is None:
            start_at = start_at.replace(tzinfo=SHANGHAI_TZ)
        day = start_at.astimezone(SHANGHAI_TZ).strftime("%Y%m%d")
        return f"event-{str(event.id)[:8]}-registrations-{day}.csv"

    async def _audit_export(
        self,
        event: Event,
        actor: Principal,
        alias: RegistrationStatusAlias,
        q: str | None,
        rows: int,
    ) -> None:
        if self._session_factory is None:
            raise ApiError(500, ErrorCode.INTERNAL_ERROR, "导出审计未配置")
        # 独立事务：传输中断仍保留「发起导出」的事实（03 §9.3）。
        await audit.record_independent(
            self._session_factory,
            actor_id=actor.id,
            actor_role=actor.role,
            action=AuditAction.REGISTRATION_EXPORT,
            resource_type=ResourceType.EVENT,
            resource_id=event.id,
            summary=f"导出活动报名名单（status={alias.value}）",
            detail={"status": alias.value, "q": q, "rows": rows},
        )

    # ------------------------------------------------------------------ 内部

    async def _get_manageable_event(
        self, event_id: UUID, actor: Principal
    ) -> Event:
        event = await self._uow.events.get(event_id)
        if event is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "活动不存在")
        if actor.role == UserRole.ADMIN or event.organizer_id == actor.id:
            return event
        raise ApiError(403, ErrorCode.FORBIDDEN)

    async def _ensure_event_visible_for_registration(
        self, event: Event, actor: Principal
    ) -> None:
        """认证后先判可见性：不可见一律 403，不泄露活动状态（03 §4）。"""
        if actor.role == UserRole.ADMIN or event.organizer_id == actor.id:
            return
        if event.status in (EventStatus.PUBLISHED, EventStatus.FINISHED):
            return
        if event.status == EventStatus.CANCELLED:
            record = await self._uow.registrations.get_for_event_user(
                event.id, actor.id
            )
            if record is not None:
                return
        raise ApiError(403, ErrorCode.FORBIDDEN)

    async def _check_capacity(self, event: Event) -> None:
        active_count = await self._uow.registrations.active_count(event.id)
        if active_count >= event.capacity:
            raise ApiError(
                409,
                ErrorCode.REGISTRATION_FULL,
                details={
                    "capacity": event.capacity,
                    "active_count": active_count,
                },
            )

    async def _record_create(
        self,
        event: Event,
        record: Registration,
        actor: Principal,
        *,
        reactivated: bool,
    ) -> None:
        detail = {
            "event_id": event.id,
            "user_id": record.user_id,
            "status": record.status,
            "registered_at": record.registered_at,
        }
        if reactivated:
            detail["reactivated"] = True
        await audit.record(
            self._uow.audits,
            actor_id=actor.id,
            actor_role=actor.role,
            action=AuditAction.REGISTRATION_CREATE,
            resource_type=ResourceType.REGISTRATION,
            resource_id=record.id,
            summary=f"报名活动 {event.title}",
            detail=detail,
        )

    async def _registration_out(self, record: Registration) -> RegistrationOut:
        user = await self._record_user(record)
        return RegistrationOut(
            id=record.id,
            event_id=record.event_id,
            user=user,
            status=record.status,
            registered_at=record.registered_at,
            cancelled_at=record.cancelled_at,
            checked_in_at=record.checked_in_at,
            checked_in_by=await self._checked_in_by_summary(record),
        )

    async def _my_registration_out(
        self, record: Registration
    ) -> MyRegistrationOut:
        event: Event | None = record.__dict__.get("event")
        if event is None:
            event = await self._uow.events.get(
                record.event_id, include_deleted=True
            )
        if event is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "活动不存在")
        return MyRegistrationOut(
            id=record.id,
            event=MyEventRef(
                id=event.id,
                title=event.title,
                status=event.status,
                start_at=event.start_at,
                end_at=event.end_at,
                location=event.location,
                cancel_reason=event.cancel_reason,
            ),
            status=record.status,
            registered_at=record.registered_at,
            cancelled_at=record.cancelled_at,
            checked_in_at=record.checked_in_at,
            checked_in_by=await self._checked_in_by_summary(record),
        )

    async def _record_user(self, record: Registration) -> UserSummary:
        user = record.__dict__.get("user")
        if user is None:
            user = await self._uow.users.get(
                record.user_id, include_deleted=True
            )
        if user is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "用户不存在")
        return UserSummary(
            id=user.id, username=user.username, display_name=user.display_name
        )

    async def _checked_in_by_summary(
        self, record: Registration
    ) -> UserSummary | None:
        if record.checked_in_by is None:
            return None
        user = record.__dict__.get("checked_in_by_user")
        if user is None:
            user = await self._uow.users.get(
                record.checked_in_by, include_deleted=True
            )
        if user is None:
            return None
        return UserSummary(
            id=user.id, username=user.username, display_name=user.display_name
        )
