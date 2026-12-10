"""审计日志响应模型（依据 03 §6.12 AuditLog）。"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from pydantic import AfterValidator, BaseModel

from app.schemas.common import SHANGHAI_TZ, ShanghaiDateTime
from app.schemas.event import UserSummary


def _assume_shanghai(value: datetime) -> datetime:
    """无时区的查询参数按 Asia/Shanghai 解释（03 §1）。"""
    if value.tzinfo is None:
        return value.replace(tzinfo=SHANGHAI_TZ)
    return value


AuditInputDateTime = Annotated[datetime, AfterValidator(_assume_shanghai)]


class AuditLogOut(BaseModel):
    id: UUID
    actor: UserSummary | None
    actor_role: str
    action: str
    resource_type: str
    resource_id: UUID | None
    summary: str | None
    detail: dict[str, Any] | None
    ip: str | None
    request_id: str | None
    created_at: ShanghaiDateTime
