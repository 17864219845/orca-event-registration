"""活动服务：CRUD、作用域/可见性、状态机与组织者转移（03 #13–#20、#31）。

状态机集中在本模块（02 §6.1），路由与仓储都不写状态分支；所有写操作在同一
事务内调用 :func:`app.core.audit.record` 写审计后再 ``commit``。
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from app.core import audit
from app.core.enums import (
    ACTIVE_REGISTRATION_STATUSES,
    AuditAction,
    EventStatus,
    RegistrationClosedReason,
    ResourceType,
    UserRole,
    UserStatus,
)
from app.core.errors import ApiError, ErrorCode
from app.core.principal import Principal
from app.db.repositories.protocols import UnitOfWork
from app.models.category import Category
from app.models.event import Event
from app.models.registration import Registration
from app.models.user import User
from app.schemas.event import (
    CategoryRef,
    EventCancelRequest,
    EventCreate,
    EventDetailOut,
    EventOrganizerTransfer,
    EventSummaryOut,
    EventUpdate,
    MyRegistrationBrief,
    OrganizerRef,
    UserSummary,
)

# 发布后锁定的字段（02 §5.3、03 #16）。
LOCKED_WHEN_PUBLISHED = ("start_at", "end_at", "location", "registration_deadline")


def _to_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _time_invalid(field: str, message: str) -> ApiError:
    return ApiError(
        422,
        ErrorCode.EVENT_TIME_INVALID,
        message,
        details={"fields": [{"field": field, "message": message}]},
    )


class EventService:
    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    # ------------------------------------------------------------------ 查询

    async def list_events(
        self,
        actor: Principal,
        *,
        q: str | None,
        category_id: UUID | None,
        status: EventStatus | None,
        start_from: datetime | None,
        start_to: datetime | None,
        mine: bool,
        page: int,
        page_size: int,
        sort: str | None,
    ) -> tuple[list[EventSummaryOut], int]:
        # mine 仅对 organizer/admin 生效（03 #13）。
        effective_mine = bool(
            mine and actor.role in (UserRole.ADMIN, UserRole.ORGANIZER)
        )
        events, total = await self._uow.events.list(
            q=q,
            category_id=category_id,
            status=status,
            start_from=_to_utc(start_from) if start_from is not None else None,
            start_to=_to_utc(start_to) if start_to is not None else None,
            mine=effective_mine,
            role=actor.role,
            actor_id=actor.id,
            page=page,
            page_size=page_size,
            sort=sort,
        )
        counts = await self._uow.events.active_counts([event.id for event in events])
        data: list[EventSummaryOut] = []
        for event in events:
            data.append(await self._build_summary(event, counts.get(event.id, 0)))
        return data, total

    async def get_event(self, event_id: UUID, actor: Principal) -> EventDetailOut:
        event = await self._uow.events.get(event_id)
        if event is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "活动不存在")
        await self._ensure_visible(event, actor)
        return await self._build_detail(event, actor)

    # ------------------------------------------------------------------ 创建

    async def create_event(
        self, payload: EventCreate, actor: Principal
    ) -> EventDetailOut:
        if actor.role not in (UserRole.ADMIN, UserRole.ORGANIZER):
            raise ApiError(403, ErrorCode.FORBIDDEN)

        # 与分类删除共用分类行锁，避免并发留下引用已软删分类的活动（02 §5.2）。
        category = await self._uow.categories.lock(payload.category_id)
        if category is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "分类不存在")
        if not category.is_active:
            raise ApiError(409, ErrorCode.CATEGORY_INACTIVE)

        start_at = _to_utc(payload.start_at)
        end_at = _to_utc(payload.end_at)
        deadline = _to_utc(payload.registration_deadline)
        self._validate_time_order(start_at, end_at, deadline)

        now = await self._uow.events.now()
        organizer = await self._uow.users.get(actor.id, include_deleted=True)
        event = Event(
            id=uuid4(),
            category_id=category.id,
            organizer_id=actor.id,
            title=payload.title,
            description=payload.description,
            status=EventStatus.DRAFT,
            start_at=start_at,
            end_at=end_at,
            location=payload.location,
            capacity=payload.capacity,
            registration_deadline=deadline,
            published_at=None,
            cancelled_at=None,
            finished_at=None,
            cancel_reason=None,
            created_at=now,
            updated_at=now,
            deleted_at=None,
            category=category,
            organizer=organizer,
        )
        await self._uow.events.add(event)
        await audit.record(
            self._uow.audits,
            actor_id=actor.id,
            actor_role=actor.role,
            action=AuditAction.EVENT_CREATE,
            resource_type=ResourceType.EVENT,
            resource_id=event.id,
            summary=f"创建活动 {event.title}",
            detail={
                "title": event.title,
                "description": event.description,
                "category_id": event.category_id,
                "start_at": event.start_at,
                "end_at": event.end_at,
                "location": event.location,
                "capacity": event.capacity,
                "registration_deadline": event.registration_deadline,
                "status": event.status,
            },
        )
        await self._uow.commit()
        return await self._build_detail(event, actor)

    # ------------------------------------------------------------------ 编辑

    async def update_event(
        self, event_id: UUID, payload: EventUpdate, actor: Principal
    ) -> EventDetailOut:
        event = await self._get_manageable_event(event_id, actor, for_update=True)
        if event.status in (EventStatus.CANCELLED, EventStatus.FINISHED):
            raise ApiError(409, ErrorCode.EVENT_STATUS_INVALID)

        provided = payload.model_fields_set

        if event.status == EventStatus.PUBLISHED:
            self._reject_locked_fields(event, payload, provided)

        new_category: Category | None = None
        if (
            "category_id" in provided
            and payload.category_id is not None
            and payload.category_id != event.category_id
        ):
            new_category = await self._resolve_active_category(payload.category_id)

        active_count = (
            await self._uow.events.active_counts([event.id])
        ).get(event.id, 0)
        if (
            "capacity" in provided
            and payload.capacity is not None
            and payload.capacity != event.capacity
            and payload.capacity < active_count
        ):
            raise ApiError(
                409,
                ErrorCode.EVENT_CAPACITY_BELOW_REGISTERED,
                details={"capacity": payload.capacity, "active_count": active_count},
            )

        new_start = (
            _to_utc(payload.start_at)
            if "start_at" in provided and payload.start_at is not None
            else event.start_at
        )
        new_end = (
            _to_utc(payload.end_at)
            if "end_at" in provided and payload.end_at is not None
            else event.end_at
        )
        new_deadline = (
            _to_utc(payload.registration_deadline)
            if "registration_deadline" in provided
            and payload.registration_deadline is not None
            else event.registration_deadline
        )
        self._validate_time_order(new_start, new_end, new_deadline)

        changed: dict[str, Any] = {}
        if (
            "title" in provided
            and payload.title is not None
            and payload.title != event.title
        ):
            event.title = payload.title
            changed["title"] = payload.title
        if "description" in provided and event.description != payload.description:
            event.description = payload.description
            changed["description"] = payload.description
        if new_category is not None:
            event.category_id = new_category.id
            event.category = new_category
            changed["category_id"] = new_category.id
        if (
            "capacity" in provided
            and payload.capacity is not None
            and payload.capacity != event.capacity
        ):
            event.capacity = payload.capacity
            changed["capacity"] = payload.capacity
        if new_start != event.start_at:
            event.start_at = new_start
            changed["start_at"] = new_start
        if new_end != event.end_at:
            event.end_at = new_end
            changed["end_at"] = new_end
        if new_deadline != event.registration_deadline:
            event.registration_deadline = new_deadline
            changed["registration_deadline"] = new_deadline
        if (
            "location" in provided
            and payload.location is not None
            and payload.location != event.location
        ):
            event.location = payload.location
            changed["location"] = payload.location

        now = await self._uow.events.now()
        event.updated_at = now
        await self._uow.events.save(event)
        await audit.record(
            self._uow.audits,
            actor_id=actor.id,
            actor_role=actor.role,
            action=AuditAction.EVENT_UPDATE,
            resource_type=ResourceType.EVENT,
            resource_id=event.id,
            summary=f"更新活动 {event.title}",
            detail=changed,
        )
        await self._uow.commit()
        return await self._build_detail(event, actor)

    # ------------------------------------------------------------------ 删除

    async def delete_event(self, event_id: UUID, actor: Principal) -> None:
        event = await self._get_manageable_event(event_id, actor, for_update=True)
        if event.status != EventStatus.DRAFT:
            raise ApiError(409, ErrorCode.EVENT_STATUS_INVALID)

        now = await self._uow.events.now()
        event.deleted_at = now
        event.updated_at = now
        await self._uow.events.save(event)
        await audit.record(
            self._uow.audits,
            actor_id=actor.id,
            actor_role=actor.role,
            action=AuditAction.EVENT_DELETE,
            resource_type=ResourceType.EVENT,
            resource_id=event.id,
            summary=f"删除活动 {event.title}",
            detail={"title": event.title},
        )
        await self._uow.commit()

    # ------------------------------------------------------------------ 状态机

    async def publish_event(self, event_id: UUID, actor: Principal) -> EventDetailOut:
        event = await self._get_manageable_event(event_id, actor, for_update=True)
        if event.status != EventStatus.DRAFT:
            raise ApiError(409, ErrorCode.EVENT_STATUS_INVALID)

        category = event.__dict__.get("category")
        if category is None:
            category = await self._uow.categories.get(event.category_id)
        if category is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "分类不存在")
        if not category.is_active:
            raise ApiError(409, ErrorCode.CATEGORY_INACTIVE)

        now = await self._uow.events.now()
        if event.start_at <= now:
            raise _time_invalid("start_at", "活动开始时间必须晚于当前时间")
        if event.registration_deadline <= now:
            raise _time_invalid("registration_deadline", "报名截止时间必须晚于当前时间")

        event.status = EventStatus.PUBLISHED
        event.published_at = now
        event.updated_at = now
        await self._uow.events.save(event)
        await audit.record(
            self._uow.audits,
            actor_id=actor.id,
            actor_role=actor.role,
            action=AuditAction.EVENT_PUBLISH,
            resource_type=ResourceType.EVENT,
            resource_id=event.id,
            summary=f"发布活动 {event.title}",
            detail={"status": event.status, "published_at": now},
        )
        await self._uow.commit()
        return await self._build_detail(event, actor)

    async def cancel_event(
        self, event_id: UUID, payload: EventCancelRequest, actor: Principal
    ) -> EventDetailOut:
        event = await self._get_manageable_event(event_id, actor, for_update=True)
        if event.status != EventStatus.PUBLISHED:
            raise ApiError(409, ErrorCode.EVENT_STATUS_INVALID)

        now = await self._uow.events.now()
        # 取消活动不改变任何报名记录（02 §6.1 / 决策 D7）。
        event.status = EventStatus.CANCELLED
        event.cancelled_at = now
        event.cancel_reason = payload.cancel_reason
        event.updated_at = now
        await self._uow.events.save(event)
        await audit.record(
            self._uow.audits,
            actor_id=actor.id,
            actor_role=actor.role,
            action=AuditAction.EVENT_CANCEL,
            resource_type=ResourceType.EVENT,
            resource_id=event.id,
            summary=f"取消活动 {event.title}",
            detail={
                "status": event.status,
                "cancelled_at": now,
                "cancel_reason": payload.cancel_reason,
            },
        )
        await self._uow.commit()
        return await self._build_detail(event, actor)

    async def finish_event(self, event_id: UUID, actor: Principal) -> EventDetailOut:
        event = await self._get_manageable_event(event_id, actor, for_update=True)
        if event.status != EventStatus.PUBLISHED:
            raise ApiError(409, ErrorCode.EVENT_STATUS_INVALID)

        now = await self._uow.events.now()
        if now < event.end_at:
            raise ApiError(409, ErrorCode.EVENT_NOT_FINISHED)

        event.status = EventStatus.FINISHED
        event.finished_at = now
        event.updated_at = now
        await self._uow.events.save(event)
        await audit.record(
            self._uow.audits,
            actor_id=actor.id,
            actor_role=actor.role,
            action=AuditAction.EVENT_FINISH,
            resource_type=ResourceType.EVENT,
            resource_id=event.id,
            summary=f"结束活动 {event.title}",
            detail={"status": event.status, "finished_at": now},
        )
        await self._uow.commit()
        return await self._build_detail(event, actor)

    # ------------------------------------------------------------------ #31

    async def transfer_organizer(
        self, event_id: UUID, payload: EventOrganizerTransfer, actor: Principal
    ) -> EventDetailOut:
        if actor.role != UserRole.ADMIN:
            raise ApiError(403, ErrorCode.FORBIDDEN)

        event = await self._uow.events.get(event_id, for_update=True)
        if event is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "活动不存在")

        target = await self._uow.users.get(payload.organizer_id)
        if (
            target is None
            or target.role != UserRole.ORGANIZER
            or target.status != UserStatus.ACTIVE
        ):
            raise ApiError(
                422,
                ErrorCode.EVENT_ORGANIZER_INVALID,
                details={"field": "organizer_id"},
            )
        if target.id == event.organizer_id:
            raise ApiError(409, ErrorCode.EVENT_ORGANIZER_UNCHANGED)

        previous_id = event.organizer_id
        now = await self._uow.events.now()
        event.organizer_id = target.id
        event.organizer = target
        event.updated_at = now
        await self._uow.events.save(event)
        await audit.record(
            self._uow.audits,
            actor_id=actor.id,
            actor_role=actor.role,
            action=AuditAction.EVENT_TRANSFER,
            resource_type=ResourceType.EVENT,
            resource_id=event.id,
            summary=f"转移活动组织者 {event.title}",
            detail={"organizer_id": {"from": previous_id, "to": target.id}},
        )
        await self._uow.commit()
        return await self._build_detail(event, actor)

    # ------------------------------------------------------------------ 内部

    async def _get_manageable_event(
        self, event_id: UUID, actor: Principal, *, for_update: bool = False
    ) -> Event:
        """认证之后：资源存在（404）→ 归属/角色（403）→ 再进状态机。"""
        event = await self._uow.events.get(event_id, for_update=for_update)
        if event is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "活动不存在")
        if actor.role == UserRole.ADMIN:
            return event
        if actor.role == UserRole.ORGANIZER and event.organizer_id == actor.id:
            return event
        raise ApiError(403, ErrorCode.FORBIDDEN)

    async def _ensure_visible(self, event: Event, actor: Principal) -> None:
        if actor.role == UserRole.ADMIN:
            return
        if event.organizer_id == actor.id:
            return
        if event.status in (EventStatus.PUBLISHED, EventStatus.FINISHED):
            return
        if event.status == EventStatus.CANCELLED:
            record = await self._uow.events.get_user_registration(event.id, actor.id)
            if record is not None:
                return
        raise ApiError(403, ErrorCode.FORBIDDEN)

    async def _resolve_active_category(self, category_id: UUID) -> Category:
        # 编辑活动改分类时与分类删除共用行锁（02 §5.2）。
        category = await self._uow.categories.lock(category_id)
        if category is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "分类不存在")
        if not category.is_active:
            raise ApiError(409, ErrorCode.CATEGORY_INACTIVE)
        return category

    def _reject_locked_fields(
        self, event: Event, payload: EventUpdate, provided: set[str]
    ) -> None:
        locked: list[dict[str, str]] = []
        for field_name in LOCKED_WHEN_PUBLISHED:
            if field_name not in provided:
                continue
            value = getattr(payload, field_name)
            if value is None:
                continue
            new_value = _to_utc(value) if isinstance(value, datetime) else value
            if new_value != getattr(event, field_name):
                locked.append(
                    {
                        "field": field_name,
                        "message": "活动已发布，该字段不可修改",
                    }
                )
        if locked:
            raise ApiError(409, ErrorCode.EVENT_FIELD_LOCKED, details={"fields": locked})

    @staticmethod
    def _validate_time_order(
        start_at: datetime, end_at: datetime, deadline: datetime
    ) -> None:
        if end_at <= start_at:
            raise _time_invalid("end_at", "结束时间必须晚于开始时间")
        if deadline > start_at:
            raise _time_invalid("registration_deadline", "报名截止时间不能晚于开始时间")

    @staticmethod
    def _closed_reason(
        event: Event, now: datetime, active_count: int
    ) -> str | None:
        if event.status != EventStatus.PUBLISHED:
            return RegistrationClosedReason.NOT_PUBLISHED.value
        if now >= event.start_at:
            return RegistrationClosedReason.STARTED.value
        if now >= event.registration_deadline:
            return RegistrationClosedReason.DEADLINE_PASSED.value
        if active_count >= event.capacity:
            return RegistrationClosedReason.FULL.value
        return None

    async def _build_summary(
        self, event: Event, active_count: int
    ) -> EventSummaryOut:
        return EventSummaryOut(
            id=event.id,
            title=event.title,
            category=await self._category_ref(event),
            status=event.status,
            start_at=event.start_at,
            end_at=event.end_at,
            location=event.location,
            capacity=event.capacity,
            active_count=active_count,
            registration_deadline=event.registration_deadline,
        )

    async def _build_detail(
        self, event: Event, actor: Principal
    ) -> EventDetailOut:
        counts = await self._uow.events.active_counts([event.id])
        active_count = counts.get(event.id, 0)
        now = await self._uow.events.now()
        record = await self._uow.events.get_user_registration(event.id, actor.id)
        reason = self._closed_reason(event, now, active_count)
        return EventDetailOut(
            id=event.id,
            title=event.title,
            description=event.description,
            category=await self._category_ref(event),
            organizer=await self._organizer_ref(event),
            status=event.status,
            start_at=event.start_at,
            end_at=event.end_at,
            location=event.location,
            capacity=event.capacity,
            active_count=active_count,
            registration_deadline=event.registration_deadline,
            registration_open=reason is None,
            registration_closed_reason=reason,
            is_registered=(
                record is not None
                and record.status in ACTIVE_REGISTRATION_STATUSES
            ),
            my_registration=(
                await self._registration_brief(record) if record is not None else None
            ),
            published_at=event.published_at,
            cancelled_at=event.cancelled_at,
            finished_at=event.finished_at,
            cancel_reason=event.cancel_reason,
            created_at=event.created_at,
            updated_at=event.updated_at,
        )

    async def _category_ref(self, event: Event) -> CategoryRef:
        category = event.__dict__.get("category")
        if category is None:
            category = await self._uow.categories.get(event.category_id)
        if category is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "分类不存在")
        return CategoryRef(id=category.id, name=category.name)

    async def _organizer_ref(self, event: Event) -> OrganizerRef:
        organizer = event.__dict__.get("organizer")
        if organizer is None:
            organizer = await self._uow.users.get(
                event.organizer_id, include_deleted=True
            )
        if organizer is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "组织者不存在")
        return OrganizerRef(id=organizer.id, display_name=organizer.display_name)

    async def _registration_brief(
        self, record: Registration
    ) -> MyRegistrationBrief:
        return MyRegistrationBrief(
            id=record.id,
            status=record.status,
            registered_at=record.registered_at,
            cancelled_at=record.cancelled_at,
            checked_in_at=record.checked_in_at,
            checked_in_by=await self._checked_in_by_summary(record),
        )

    async def _checked_in_by_summary(
        self, record: Registration
    ) -> UserSummary | None:
        if record.checked_in_by is None:
            return None
        user: User | None = record.__dict__.get("checked_in_by_user")
        if user is None:
            user = await self._uow.users.get(
                record.checked_in_by, include_deleted=True
            )
        if user is None:
            return None
        return UserSummary(
            id=user.id, username=user.username, display_name=user.display_name
        )
