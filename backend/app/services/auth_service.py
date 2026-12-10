"""认证服务：登录、刷新、登录限流与登录审计（依据 03 §3、§5.1、§9.1）。"""

from __future__ import annotations

from datetime import UTC, datetime

from app.core import audit, security
from app.core.config import Settings, get_settings
from app.core.enums import AuditAction, ResourceType, UserStatus
from app.core.errors import ApiError, ErrorCode
from app.core.password import dummy_password_hash, verify_password
from app.core.rate_limit import FixedWindowRateLimiter
from app.db.repositories.protocols import UnitOfWork
from app.schemas.auth import AccessTokenResponse, AuthUser, TokenPair


class AuthService:
    def __init__(
        self,
        uow: UnitOfWork,
        limiter: FixedWindowRateLimiter,
        settings: Settings | None = None,
    ) -> None:
        self._uow = uow
        self._limiter = limiter
        self._settings = settings or get_settings()

    async def login(self, username: str, password: str, ip: str | None) -> TokenPair:
        """用户名密码登录；失败统一 401，停用账号 403，超限 429。"""
        limit_key = f"{username}|{ip or '-'}"
        allowed, retry_after = self._limiter.hit(limit_key)
        if not allowed:
            raise ApiError(
                429,
                ErrorCode.RATE_LIMITED,
                headers={"Retry-After": str(retry_after)},
            )

        user = await self._uow.users.get_by_username(username, include_deleted=True)
        if user is None or user.deleted_at is not None:
            # 等时校验，避免通过响应耗时枚举用户名。
            verify_password(password, dummy_password_hash())
            raise ApiError(401, ErrorCode.AUTH_INVALID_CREDENTIALS)

        if not verify_password(password, user.password_hash):
            raise ApiError(401, ErrorCode.AUTH_INVALID_CREDENTIALS)

        if user.status != UserStatus.ACTIVE:
            raise ApiError(403, ErrorCode.AUTH_ACCOUNT_DISABLED)

        now = datetime.now(UTC)
        user.last_login_at = now
        user.updated_at = now
        await self._uow.users.save(user)
        await audit.record(
            self._uow.audits,
            actor_id=user.id,
            actor_role=user.role,
            action=AuditAction.AUTH_LOGIN,
            resource_type=ResourceType.AUTH,
            summary=f"用户 {user.username} 登录成功",
            detail={"username": user.username},
        )
        await self._uow.commit()
        self._limiter.reset(limit_key)

        access_token, expires_in = security.create_access_token(
            user.id, user.role, self._settings
        )
        refresh_token = security.create_refresh_token(user.id, self._settings)
        return TokenPair(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=expires_in,
            user=AuthUser.model_validate(user),
        )

    async def refresh(self, refresh_token: str) -> AccessTokenResponse:
        """校验 refresh 与账号状态，换发新的 access token（不轮换 refresh）。"""
        claims = security.decode_token(
            refresh_token, security.TOKEN_TYPE_REFRESH, self._settings
        )
        user = await self._uow.users.get(claims.sub, include_deleted=True)
        if user is None or user.deleted_at is not None:
            raise ApiError(401, ErrorCode.AUTH_TOKEN_INVALID)
        if user.status != UserStatus.ACTIVE:
            raise ApiError(403, ErrorCode.AUTH_ACCOUNT_DISABLED)

        access_token, expires_in = security.create_access_token(
            user.id, user.role, self._settings
        )
        return AccessTokenResponse(access_token=access_token, expires_in=expires_in)
