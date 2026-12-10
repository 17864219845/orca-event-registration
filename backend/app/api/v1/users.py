"""用户管理路由（03 #4–#8），全部仅 admin。"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.deps import get_user_service, require_admin
from app.core.enums import UserRole, UserStatus
from app.core.principal import Principal
from app.schemas.common import DataResponse, ListResponse, build_meta
from app.schemas.user import UserCreate, UserDetail, UserUpdate
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["用户"])


@router.get(
    "",
    response_model=ListResponse[UserDetail],
    summary="用户列表",
)
async def list_users(
    _: Annotated[Principal, Depends(require_admin)],
    service: Annotated[UserService, Depends(get_user_service)],
    role: UserRole | None = None,
    user_status: UserStatus | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    sort: str | None = None,
) -> ListResponse[UserDetail]:
    users, total = await service.list_users(
        role=role,
        status=user_status,
        q=q,
        page=page,
        page_size=page_size,
        sort=sort,
    )
    return ListResponse[UserDetail](
        data=[UserDetail.model_validate(user) for user in users],
        meta=build_meta(page, page_size, total),
    )


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=DataResponse[UserDetail],
    summary="创建用户",
)
async def create_user(
    payload: UserCreate,
    principal: Annotated[Principal, Depends(require_admin)],
    service: Annotated[UserService, Depends(get_user_service)],
) -> DataResponse[UserDetail]:
    user = await service.create_user(payload, principal)
    return DataResponse[UserDetail](data=UserDetail.model_validate(user))


@router.get("/{user_id}", response_model=DataResponse[UserDetail], summary="用户详情")
async def get_user(
    user_id: UUID,
    _: Annotated[Principal, Depends(require_admin)],
    service: Annotated[UserService, Depends(get_user_service)],
) -> DataResponse[UserDetail]:
    user = await service.get_user(user_id)
    return DataResponse[UserDetail](data=UserDetail.model_validate(user))


@router.patch("/{user_id}", response_model=DataResponse[UserDetail], summary="编辑用户")
async def update_user(
    user_id: UUID,
    payload: UserUpdate,
    principal: Annotated[Principal, Depends(require_admin)],
    service: Annotated[UserService, Depends(get_user_service)],
) -> DataResponse[UserDetail]:
    user = await service.update_user(user_id, payload, principal)
    return DataResponse[UserDetail](data=UserDetail.model_validate(user))


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="软删除用户",
)
async def delete_user(
    user_id: UUID,
    principal: Annotated[Principal, Depends(require_admin)],
    service: Annotated[UserService, Depends(get_user_service)],
) -> Response:
    await service.delete_user(user_id, principal)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
