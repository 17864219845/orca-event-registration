"""认证路由（03 #1–#3）。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import get_auth_service, get_current_principal
from app.core.logging import client_ip_ctx
from app.core.principal import Principal
from app.schemas.auth import (
    AccessTokenResponse,
    AuthUser,
    LoginRequest,
    RefreshRequest,
    TokenPair,
)
from app.schemas.common import DataResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["认证"])


@router.post("/login", response_model=DataResponse[TokenPair], summary="用户名密码登录")
async def login(
    payload: LoginRequest,
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> DataResponse[TokenPair]:
    tokens = await service.login(payload.username, payload.password, client_ip_ctx.get())
    return DataResponse[TokenPair](data=tokens)


@router.post(
    "/refresh",
    response_model=DataResponse[AccessTokenResponse],
    summary="用 refresh token 换发 access token",
)
async def refresh(
    payload: RefreshRequest,
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> DataResponse[AccessTokenResponse]:
    token = await service.refresh(payload.refresh_token)
    return DataResponse[AccessTokenResponse](data=token)


@router.get("/me", response_model=DataResponse[AuthUser], summary="当前登录用户信息")
async def me(
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> DataResponse[AuthUser]:
    return DataResponse[AuthUser](
        data=AuthUser(
            id=principal.id,
            username=principal.username,
            display_name=principal.display_name,
            role=principal.role,
            status=principal.status,
        )
    )
