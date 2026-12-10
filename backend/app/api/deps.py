"""FastAPI 依赖：Session、事务单元、当前用户与角色校验。"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import security
from app.core.enums import UserRole
from app.core.errors import ApiError, ErrorCode
from app.core.logging import user_id_ctx
from app.core.principal import Principal
from app.core.rate_limit import FixedWindowRateLimiter
from app.db.repositories.protocols import UnitOfWork
from app.db.session import get_session, get_session_factory
from app.db.unit_of_work import SqlUnitOfWork
from app.services.audit_service import AuditService
from app.services.auth_service import AuthService
from app.services.category_service import CategoryService
from app.services.event_service import EventService
from app.services.registration_service import RegistrationService
from app.services.user_service import UserService

bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="BearerAuth",
    description="JWT access token",
)


async def get_uow(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> UnitOfWork:
    return SqlUnitOfWork(session)


async def get_current_principal(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    uow: Annotated[UnitOfWork, Depends(get_uow)],
) -> Principal:
    """校验 Bearer access token 并加载用户；access 校验不查 status（03 §3）。

    权限角色取令牌内 `role` 快照（00 §3.2、02 §5.1）：角色变更在下次登录或
    刷新令牌后生效，已签发 access token 在 30 分钟窗口内仍按原角色判断。
    """
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise ApiError(401, ErrorCode.AUTH_TOKEN_INVALID)

    claims = security.decode_token(credentials.credentials, security.TOKEN_TYPE_ACCESS)
    user = await uow.users.get(claims.sub, include_deleted=True)
    if user is None or user.deleted_at is not None:
        raise ApiError(401, ErrorCode.AUTH_TOKEN_INVALID)

    user_id = str(user.id)
    user_id_ctx.set(user_id)
    # Middleware 在独立任务中执行，contextvar 不保证回传；request.state 共享。
    request.state.user_id = user_id
    return Principal(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        role=claims.role or user.role,
        status=user.status,
    )


async def require_admin(
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> Principal:
    if principal.role != UserRole.ADMIN:
        raise ApiError(403, ErrorCode.FORBIDDEN)
    return principal


def get_login_limiter(request: Request) -> FixedWindowRateLimiter:
    return request.app.state.login_limiter


# 导出 5 次/分钟（用户），进程内固定窗口（03 §9.1）。
_export_limiter = FixedWindowRateLimiter(limit=5, window_seconds=60)


def get_export_limiter() -> FixedWindowRateLimiter:
    return _export_limiter


def get_audit_session_factory() -> async_sessionmaker[AsyncSession]:
    """导出审计的独立事务工厂（03 §9.3 例外）。"""
    return get_session_factory()


def get_auth_service(
    uow: Annotated[UnitOfWork, Depends(get_uow)],
    limiter: Annotated[FixedWindowRateLimiter, Depends(get_login_limiter)],
) -> AuthService:
    return AuthService(uow, limiter)


def get_user_service(
    uow: Annotated[UnitOfWork, Depends(get_uow)],
) -> UserService:
    return UserService(uow)


def get_category_service(
    uow: Annotated[UnitOfWork, Depends(get_uow)],
) -> CategoryService:
    return CategoryService(uow)


def get_event_service(
    uow: Annotated[UnitOfWork, Depends(get_uow)],
) -> EventService:
    return EventService(uow)


def get_registration_service(
    uow: Annotated[UnitOfWork, Depends(get_uow)],
    session_factory: Annotated[
        async_sessionmaker[AsyncSession], Depends(get_audit_session_factory)
    ],
) -> RegistrationService:
    return RegistrationService(uow, session_factory)


def get_audit_service(
    uow: Annotated[UnitOfWork, Depends(get_uow)],
) -> AuditService:
    return AuditService(uow)
