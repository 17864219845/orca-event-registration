"""分类路由（03 #9–#12）。"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.deps import (
    get_category_service,
    get_current_principal,
    require_admin,
)
from app.core.principal import Principal
from app.schemas.category import CategoryCreate, CategoryOut, CategoryUpdate
from app.schemas.common import DataResponse, ListResponse, build_meta
from app.services.category_service import CategoryService

router = APIRouter(prefix="/categories", tags=["分类"])


@router.get("", response_model=ListResponse[CategoryOut], summary="分类列表")
async def list_categories(
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[CategoryService, Depends(get_category_service)],
    include_inactive: bool = Query(default=False),
    q: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    sort: str | None = None,
) -> ListResponse[CategoryOut]:
    categories, total = await service.list_categories(
        principal,
        include_inactive=include_inactive,
        q=q,
        page=page,
        page_size=page_size,
        sort=sort,
    )
    return ListResponse[CategoryOut](
        data=[CategoryOut.model_validate(category) for category in categories],
        meta=build_meta(page, page_size, total),
    )


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=DataResponse[CategoryOut],
    summary="创建分类",
)
async def create_category(
    payload: CategoryCreate,
    principal: Annotated[Principal, Depends(require_admin)],
    service: Annotated[CategoryService, Depends(get_category_service)],
) -> DataResponse[CategoryOut]:
    category = await service.create_category(payload, principal)
    return DataResponse[CategoryOut](data=CategoryOut.model_validate(category))


@router.patch(
    "/{category_id}",
    response_model=DataResponse[CategoryOut],
    summary="编辑分类",
)
async def update_category(
    category_id: UUID,
    payload: CategoryUpdate,
    principal: Annotated[Principal, Depends(require_admin)],
    service: Annotated[CategoryService, Depends(get_category_service)],
) -> DataResponse[CategoryOut]:
    category = await service.update_category(category_id, payload, principal)
    return DataResponse[CategoryOut](data=CategoryOut.model_validate(category))


@router.delete(
    "/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="软删除分类",
)
async def delete_category(
    category_id: UUID,
    principal: Annotated[Principal, Depends(require_admin)],
    service: Annotated[CategoryService, Depends(get_category_service)],
) -> Response:
    await service.delete_category(category_id, principal)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
