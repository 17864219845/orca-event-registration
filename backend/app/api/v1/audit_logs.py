"""审计日志路由（03 #28）：仅 admin，只读查询。

写入由各 service 在业务事务内调用 ``app.core.audit.record``；本模块只承载
列表与详情查询。
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_audit_service, require_admin
from app.core.enums import AuditAction, ResourceType
from app.core.principal import Principal
from app.schemas.audit import AuditInputDateTime, AuditLogOut
from app.schemas.common import DataResponse, ListResponse, build_meta
from app.services.audit_service import AuditService

router = APIRouter(prefix="/audit-logs", tags=["审计"])


@router.get(
    "",
    response_model=ListResponse[AuditLogOut],
    summary="操作日志列表",
)
async def list_audit_logs(
    _: Annotated[Principal, Depends(require_admin)],
    service: Annotated[AuditService, Depends(get_audit_service)],
    q: str | None = Query(default=None, max_length=100),
    actor_id: UUID | None = None,
    action: AuditAction | None = None,
    resource_type: ResourceType | None = None,
    resource_id: UUID | None = None,
    request_id: str | None = Query(default=None, max_length=64),
    created_from: AuditInputDateTime | None = Query(default=None),
    created_to: AuditInputDateTime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    sort: str | None = None,
) -> ListResponse[AuditLogOut]:
    logs, total = await service.list_logs(
        q=q,
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        request_id=request_id,
        created_from=created_from,
        created_to=created_to,
        page=page,
        page_size=page_size,
        sort=sort,
    )
    return ListResponse[AuditLogOut](
        data=logs, meta=build_meta(page, page_size, total)
    )


@router.get(
    "/{log_id}",
    response_model=DataResponse[AuditLogOut],
    summary="操作日志详情",
)
async def get_audit_log(
    log_id: UUID,
    _: Annotated[Principal, Depends(require_admin)],
    service: Annotated[AuditService, Depends(get_audit_service)],
) -> DataResponse[AuditLogOut]:
    return DataResponse[AuditLogOut](data=await service.get_log(log_id))
