"""活动请求/响应模型（依据 03 #13–#20、#31、§6.12）。

所有 DTO 只在本文定义（03 §6.12）；时间入参未带时区时按 ``Asia/Shanghai``
解释（03 §1），响应时间统一由 :data:`ShanghaiDateTime` 输出 ``+08:00``。
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.core.enums import EventStatus, RegistrationStatus
from app.schemas.common import SHANGHAI_TZ, ShanghaiDateTime


def _assume_shanghai(value: datetime) -> datetime:
    """无时区的入参按 Asia/Shanghai 解释；带时区的原样保留。"""
    if value.tzinfo is None:
        return value.replace(tzinfo=SHANGHAI_TZ)
    return value


ShanghaiInputDateTime = Annotated[datetime, AfterValidator(_assume_shanghai)]


def _strip_text(value: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError("内容不能为空")
    return stripped


class CategoryRef(BaseModel):
    id: UUID
    name: str


class OrganizerRef(BaseModel):
    id: UUID
    display_name: str


class UserSummary(BaseModel):
    id: UUID
    username: str
    display_name: str


class MyRegistrationBrief(BaseModel):
    """活动详情中的 ``my_registration``（03 §6.12 EventDetail）。"""

    id: UUID
    status: RegistrationStatus
    registered_at: ShanghaiDateTime
    cancelled_at: ShanghaiDateTime | None
    checked_in_at: ShanghaiDateTime | None
    checked_in_by: UserSummary | None


class EventSummaryOut(BaseModel):
    id: UUID
    title: str
    category: CategoryRef
    status: EventStatus
    start_at: ShanghaiDateTime
    end_at: ShanghaiDateTime
    location: str
    capacity: int
    active_count: int
    registration_deadline: ShanghaiDateTime


class EventDetailOut(EventSummaryOut):
    description: str | None
    organizer: OrganizerRef
    registration_open: bool
    registration_closed_reason: str | None
    is_registered: bool
    my_registration: MyRegistrationBrief | None
    published_at: ShanghaiDateTime | None
    cancelled_at: ShanghaiDateTime | None
    finished_at: ShanghaiDateTime | None
    cancel_reason: str | None
    created_at: ShanghaiDateTime
    updated_at: ShanghaiDateTime


class EventCreate(BaseModel):
    """创建草稿活动（#14）。"""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    category_id: UUID
    start_at: ShanghaiInputDateTime
    end_at: ShanghaiInputDateTime
    location: str = Field(min_length=1, max_length=300)
    capacity: int = Field(ge=1)
    registration_deadline: ShanghaiInputDateTime

    @field_validator("title", "location")
    @classmethod
    def _strip_required_text(cls, value: str) -> str:
        return _strip_text(value)


class EventUpdate(BaseModel):
    """部分更新（#16）；未出现的字段保持不变。"""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    category_id: UUID | None = None
    start_at: ShanghaiInputDateTime | None = None
    end_at: ShanghaiInputDateTime | None = None
    location: str | None = Field(default=None, min_length=1, max_length=300)
    capacity: int | None = Field(default=None, ge=1)
    registration_deadline: ShanghaiInputDateTime | None = None

    @field_validator("title", "location")
    @classmethod
    def _strip_optional_text(cls, value: str | None) -> str | None:
        return None if value is None else _strip_text(value)

    @model_validator(mode="after")
    def _reject_explicit_null(self) -> EventUpdate:
        # description 允许显式 null（清空），其余字段显式 null 视为非法输入。
        for field_name in (
            "title",
            "category_id",
            "start_at",
            "end_at",
            "location",
            "capacity",
            "registration_deadline",
        ):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} 不能为 null")
        return self


class EventCancelRequest(BaseModel):
    """取消活动（#19）：原因必填 1–500 字。"""

    model_config = ConfigDict(extra="forbid")

    cancel_reason: str = Field(min_length=1, max_length=500)

    @field_validator("cancel_reason")
    @classmethod
    def _strip_reason(cls, value: str) -> str:
        return _strip_text(value)


class EventOrganizerTransfer(BaseModel):
    """转移组织者（#31）。"""

    model_config = ConfigDict(extra="forbid")

    organizer_id: UUID
