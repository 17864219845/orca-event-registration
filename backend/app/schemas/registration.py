"""报名请求/响应模型（依据 03 §6.9、§6.12）。

``checked_in_by`` 统一映射为 ``{id, username, display_name} | null``，
不允许直接输出裸 UUID（02 §5.4）。
"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel

from app.core.enums import EventStatus, RegistrationStatus
from app.schemas.common import ShanghaiDateTime
from app.schemas.event import UserSummary


class RegistrationOut(BaseModel):
    """RegistrationSummary：名单行与报名/取消/签到响应。"""

    id: UUID
    event_id: UUID
    user: UserSummary
    status: RegistrationStatus
    registered_at: ShanghaiDateTime
    cancelled_at: ShanghaiDateTime | None
    checked_in_at: ShanghaiDateTime | None
    checked_in_by: UserSummary | None


class MyEventRef(BaseModel):
    id: UUID
    title: str
    status: EventStatus
    start_at: ShanghaiDateTime
    end_at: ShanghaiDateTime
    location: str
    cancel_reason: str | None


class MyRegistrationOut(BaseModel):
    """我的报名列表项（#27）。"""

    id: UUID
    event: MyEventRef
    status: RegistrationStatus
    registered_at: ShanghaiDateTime
    cancelled_at: ShanghaiDateTime | None
    checked_in_at: ShanghaiDateTime | None
    checked_in_by: UserSummary | None


class EventStatsOut(BaseModel):
    """报名/签到统计（#21）。"""

    capacity: int
    active_count: int
    registered_count: int
    checked_in_count: int
    cancelled_count: int
    remaining: int
    attendance_rate: float | None
