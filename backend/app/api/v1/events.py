"""活动路由（03 #13–#20、#31）。

本模块同时承载 ``/events/...`` 与 ``/admin/events/{id}/organizer``，因此不使用
router 级 prefix，所有端点写完整路径（见 ``backend/README.md`` §7）。
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.deps import get_current_principal, get_event_service, require_admin
from app.core.enums import EventStatus
from app.core.principal import Principal
from app.schemas.common import DataResponse, ListResponse, build_meta
from app.schemas.event import (
    EventCancelRequest,
    EventCreate,
    EventDetailOut,
    EventOrganizerTransfer,
    EventSummaryOut,
    EventUpdate,
    ShanghaiInputDateTime,
)
from app.services.event_service import EventService

router = APIRouter(tags=["活动"])


@router.get("/events", response_model=ListResponse[EventSummaryOut], summary="活动列表")
async def list_events(
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[EventService, Depends(get_event_service)],
    q: str | None = Query(default=None, max_length=200),
    category_id: UUID | None = None,
    event_status: EventStatus | None = Query(default=None, alias="status"),
    start_from: ShanghaiInputDateTime | None = Query(default=None),
    start_to: ShanghaiInputDateTime | None = Query(default=None),
    mine: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    sort: str | None = None,
) -> ListResponse[EventSummaryOut]:
    events, total = await service.list_events(
        principal,
        q=q,
        category_id=category_id,
        status=event_status,
        start_from=start_from,
        start_to=start_to,
        mine=mine,
        page=page,
        page_size=page_size,
        sort=sort,
    )
    return ListResponse[EventSummaryOut](
        data=events, meta=build_meta(page, page_size, total)
    )


@router.post(
    "/events",
    status_code=status.HTTP_201_CREATED,
    response_model=DataResponse[EventDetailOut],
    summary="创建草稿活动",
)
async def create_event(
    payload: EventCreate,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[EventService, Depends(get_event_service)],
) -> DataResponse[EventDetailOut]:
    event = await service.create_event(payload, principal)
    return DataResponse[EventDetailOut](data=event)


@router.get(
    "/events/{event_id}",
    response_model=DataResponse[EventDetailOut],
    summary="活动详情",
)
async def get_event(
    event_id: UUID,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[EventService, Depends(get_event_service)],
) -> DataResponse[EventDetailOut]:
    event = await service.get_event(event_id, principal)
    return DataResponse[EventDetailOut](data=event)


@router.patch(
    "/events/{event_id}",
    response_model=DataResponse[EventDetailOut],
    summary="编辑活动",
)
async def update_event(
    event_id: UUID,
    payload: EventUpdate,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[EventService, Depends(get_event_service)],
) -> DataResponse[EventDetailOut]:
    event = await service.update_event(event_id, payload, principal)
    return DataResponse[EventDetailOut](data=event)


@router.delete(
    "/events/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="删除草稿活动",
)
async def delete_event(
    event_id: UUID,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[EventService, Depends(get_event_service)],
) -> Response:
    await service.delete_event(event_id, principal)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/events/{event_id}/publish",
    response_model=DataResponse[EventDetailOut],
    summary="发布活动",
)
async def publish_event(
    event_id: UUID,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[EventService, Depends(get_event_service)],
) -> DataResponse[EventDetailOut]:
    event = await service.publish_event(event_id, principal)
    return DataResponse[EventDetailOut](data=event)


@router.post(
    "/events/{event_id}/cancel",
    response_model=DataResponse[EventDetailOut],
    summary="取消活动",
)
async def cancel_event(
    event_id: UUID,
    payload: EventCancelRequest,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[EventService, Depends(get_event_service)],
) -> DataResponse[EventDetailOut]:
    event = await service.cancel_event(event_id, payload, principal)
    return DataResponse[EventDetailOut](data=event)


@router.post(
    "/events/{event_id}/finish",
    response_model=DataResponse[EventDetailOut],
    summary="结束活动",
)
async def finish_event(
    event_id: UUID,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[EventService, Depends(get_event_service)],
) -> DataResponse[EventDetailOut]:
    event = await service.finish_event(event_id, principal)
    return DataResponse[EventDetailOut](data=event)


@router.patch(
    "/admin/events/{event_id}/organizer",
    response_model=DataResponse[EventDetailOut],
    summary="转移活动组织者",
)
async def transfer_event_organizer(
    event_id: UUID,
    payload: EventOrganizerTransfer,
    principal: Annotated[Principal, Depends(require_admin)],
    service: Annotated[EventService, Depends(get_event_service)],
) -> DataResponse[EventDetailOut]:
    event = await service.transfer_organizer(event_id, payload, principal)
    return DataResponse[EventDetailOut](data=event)
