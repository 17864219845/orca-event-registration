"""安全核心：密码强度、JWT 令牌生命周期（依据 03 §3）。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import jwt
from jwt.exceptions import ExpiredSignatureError, InvalidTokenError

from app.core.config import Settings, get_settings
from app.core.enums import UserRole
from app.core.errors import ApiError, ErrorCode
from app.core.password import (
    COMMON_WEAK_PASSWORDS,
    MIN_PASSWORD_LENGTH,
    TOKEN_TYPE_ACCESS,
    TOKEN_TYPE_REFRESH,
    hash_password,
    verify_password,
)

__all__ = [
    "TOKEN_TYPE_ACCESS",
    "TOKEN_TYPE_REFRESH",
    "TokenClaims",
    "create_access_token",
    "create_refresh_token",
    "decode_token",
    "hash_password",
    "validate_password_strength",
    "verify_password",
]

ALGORITHM = "HS256"


@dataclass(frozen=True)
class TokenClaims:
    sub: UUID
    typ: str
    role: UserRole | None
    exp: int


def validate_password_strength(password: str) -> None:
    """创建/重置密码时校验长度与常见弱密码（03 §3）。"""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ApiError(
            422,
            ErrorCode.VALIDATION_ERROR,
            details={
                "fields": [
                    {"field": "password", "message": f"密码长度至少 {MIN_PASSWORD_LENGTH} 位"}
                ]
            },
        )
    if password.lower() in COMMON_WEAK_PASSWORDS:
        raise ApiError(
            422,
            ErrorCode.VALIDATION_ERROR,
            details={"fields": [{"field": "password", "message": "密码过于简单"}]},
        )


def _encode(payload: dict[str, Any], secret: str) -> str:
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


def create_access_token(
    user_id: UUID,
    role: UserRole,
    settings: Settings | None = None,
) -> tuple[str, int]:
    """返回 (token, expires_in 秒)。有效期由配置决定且上限 30 分钟。"""
    settings = settings or get_settings()
    now = datetime.now(UTC)
    expires_delta = timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        "sub": str(user_id),
        "role": role.value,
        "typ": TOKEN_TYPE_ACCESS,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    token = _encode(payload, settings.secret_key)
    return token, int(expires_delta.total_seconds())


def create_refresh_token(user_id: UUID, settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    now = datetime.now(UTC)
    expires_delta = timedelta(days=settings.refresh_token_expire_days)
    payload = {
        "sub": str(user_id),
        "typ": TOKEN_TYPE_REFRESH,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    return _encode(payload, settings.secret_key)


def decode_token(
    token: str,
    expected_type: str,
    settings: Settings | None = None,
) -> TokenClaims:
    """校验签名、typ 与过期时间；过期与无效使用不同错误码（03 §3）。"""
    settings = settings or get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[ALGORITHM],
            options={"require": ["sub", "typ", "exp", "iat"]},
        )
    except ExpiredSignatureError as exc:
        raise ApiError(401, ErrorCode.AUTH_TOKEN_EXPIRED) from exc
    except InvalidTokenError as exc:
        raise ApiError(401, ErrorCode.AUTH_TOKEN_INVALID) from exc

    if payload.get("typ") != expected_type:
        raise ApiError(401, ErrorCode.AUTH_TOKEN_INVALID)

    try:
        subject = UUID(str(payload["sub"]))
    except (KeyError, ValueError, TypeError) as exc:
        raise ApiError(401, ErrorCode.AUTH_TOKEN_INVALID) from exc

    role_value = payload.get("role")
    role: UserRole | None = None
    if role_value is not None:
        try:
            role = UserRole(str(role_value))
        except ValueError as exc:
            raise ApiError(401, ErrorCode.AUTH_TOKEN_INVALID) from exc

    return TokenClaims(sub=subject, typ=expected_type, role=role, exp=int(payload["exp"]))
