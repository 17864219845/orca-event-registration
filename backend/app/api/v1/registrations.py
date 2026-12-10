"""报名路由（03 #21–#27）。

本模块同时承载 ``/events/{id}/...``、``/registrations/{id}/...`` 与
``/me/registrations``，因此不使用 router 级 prefix，所有端点写完整路径。
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import StreamingResponse

from app.api.deps import (
    get_current_principal,
    get_export_limiter,
    get_registration_service,
)
from app.core.enums import (
    EventStatus,
    RegistrationStatus,
    RegistrationStatusAlias,
)
from app.core.errors import ApiError, ErrorCode
from app.core.principal import Principal
from app.core.rate_limit import FixedWindowRateLimiter
from app.schemas.common import DataResponse, ListResponse, build_meta
from app.schemas.registration import (
    EventStatsOut,
    MyRegistrationOut,
    RegistrationOut,
)
from app.services.registration_service import RegistrationService

router = APIRouter(tags=["报名"])


@router.get(
    "/events/{event_id}/stats",
    response_model=DataResponse[EventStatsOut],
    summary="活动报名/签到统计",
)
async def event_stats(
    event_id: UUID,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[RegistrationService, Depends(get_registration_service)],
) -> DataResponse[EventStatsOut]:
    stats = await service.stats(event_id, principal)
    return DataResponse[EventStatsOut](data=stats)


@router.get(
    "/events/{event_id}/registrations",
    response_model=ListResponse[RegistrationOut],
    summary="报名名单",
)
async def list_registrations(
    event_id: UUID,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[RegistrationService, Depends(get_registration_service)],
    registration_status: RegistrationStatusAlias | None = Query(
        default=None, alias="status"
    ),
    q: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    sort: str | None = None,
) -> ListResponse[RegistrationOut]:
    records, total = await service.list_registrations(
        event_id,
        principal,
        status=registration_status,
        q=q,
        page=page,
        page_size=page_size,
        sort=sort,
    )
    return ListResponse[RegistrationOut](
        data=records, meta=build_meta(page, page_size, total)
    )


@router.get(
    "/events/{event_id}/registrations/export",
    response_class=StreamingResponse,
    summary="导出报名名单 CSV",
)
async def export_registrations(
    event_id: UUID,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[RegistrationService, Depends(get_registration_service)],
    limiter: Annotated[FixedWindowRateLimiter, Depends(get_export_limiter)],
    registration_status: RegistrationStatusAlias | None = Query(
        default=None, alias="status"
    ),
    q: str | None = Query(default=None, max_length=100),
) -> StreamingResponse:
    allowed, retry_after = limiter.hit(f"export:{principal.id}")
    if not allowed:
        raise ApiError(
            429,
            ErrorCode.RATE_LIMITED,
            headers={"Retry-After": str(retry_after)},
        )

    stream, filename = await service.export_registrations(
        event_id, principal, status=registration_status, q=q
    )
    return StreamingResponse(
        stream,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )


@router.post(
    "/events/{event_id}/registrations",
    status_code=status.HTTP_201_CREATED,
    response_model=DataResponse[RegistrationOut],
    summary="报名活动",
    responses={
        200: {"description": "已取消记录重新激活，返回原记录（id 不变）"},
    },
)
async def register_for_event(
    event_id: UUID,
    response: Response,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[RegistrationService, Depends(get_registration_service)],
) -> DataResponse[RegistrationOut]:
    registration, created = await service.register(event_id, principal)
    if not created:
        # 已取消记录重新激活返回 200，id 不变（03 #24）。
        response.status_code = status.HTTP_200_OK
    return DataResponse[RegistrationOut](data=registration)


@router.post(
    "/registrations/{registration_id}/cancel",
    response_model=DataResponse[RegistrationOut],
    summary="取消报名",
)
async def cancel_registration(
    registration_id: UUID,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[RegistrationService, Depends(get_registration_service)],
) -> DataResponse[RegistrationOut]:
    registration = await service.cancel(registration_id, principal)
    return DataResponse[RegistrationOut](data=registration)


@router.patch(
    "/registrations/{registration_id}/check-in",
    response_model=DataResponse[RegistrationOut],
    summary="签到",
)
async def check_in_registration(
    registration_id: UUID,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[RegistrationService, Depends(get_registration_service)],
) -> DataResponse[RegistrationOut]:
    registration = await service.check_in(registration_id, principal)
    return DataResponse[RegistrationOut](data=registration)


@router.get(
    "/me/registrations",
    response_model=ListResponse[MyRegistrationOut],
    summary="我的报名",
)
async def my_registrations(
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[RegistrationService, Depends(get_registration_service)],
    registration_status: RegistrationStatus | None = Query(
        default=None, alias="status"
    ),
    event_status: EventStatus | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    sort: str | None = None,
) -> ListResponse[MyRegistrationOut]:
    records, total = await service.my_registrations(
        principal,
        status=registration_status,
        event_status=event_status,
        page=page,
        page_size=page_size,
        sort=sort,
    )
    return ListResponse[MyRegistrationOut](
        data=records, meta=build_meta(page, page_size, total)
    )
