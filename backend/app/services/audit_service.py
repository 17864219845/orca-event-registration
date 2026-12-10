"""审计查询服务（03 #28）：只读筛选、分页与详情。

写入由各 service 在业务事务内调用 ``app.core.audit.record``；本模块不写库。
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from app.core.enums import AuditAction, ResourceType
from app.core.errors import ApiError, ErrorCode
from app.db.repositories.protocols import UnitOfWork
from app.models.audit_log import AuditLog
from app.schemas.audit import AuditLogOut
from app.schemas.event import UserSummary


class AuditService:
    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def list_logs(
        self,
        *,
        q: str | None,
        actor_id: UUID | None,
        action: AuditAction | None,
        resource_type: ResourceType | None,
        resource_id: UUID | None,
        request_id: str | None,
        created_from: datetime | None,
        created_to: datetime | None,
        page: int,
        page_size: int,
        sort: str | None,
    ) -> tuple[list[AuditLogOut], int]:
        logs, total = await self._uow.audits.list(
            q=q,
            actor_id=actor_id,
            action=action.value if action is not None else None,
            resource_type=(
                resource_type.value if resource_type is not None else None
            ),
            resource_id=resource_id,
            request_id=request_id,
            created_from=created_from,
            created_to=created_to,
            page=page,
            page_size=page_size,
            sort=sort,
        )
        data = [await self._to_out(log) for log in logs]
        return data, total

    async def get_log(self, log_id: UUID) -> AuditLogOut:
        log = await self._uow.audits.get(log_id)
        if log is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "审计日志不存在")
        return await self._to_out(log)

    async def _to_out(self, log: AuditLog) -> AuditLogOut:
        return AuditLogOut(
            id=log.id,
            actor=await self._actor_summary(log),
            actor_role=log.actor_role,
            action=log.action,
            resource_type=log.resource_type,
            resource_id=log.resource_id,
            summary=log.summary,
            detail=log.detail,
            ip=log.ip,
            request_id=log.request_id,
            created_at=log.created_at,
        )

    async def _actor_summary(self, log: AuditLog) -> UserSummary | None:
        actor = log.__dict__.get("actor")
        if actor is None and log.actor_id is not None:
            actor = await self._uow.users.get(
                log.actor_id, include_deleted=True
            )
        if actor is None:
            return None
        return UserSummary(
            id=actor.id,
            username=actor.username,
            display_name=actor.display_name,
        )
